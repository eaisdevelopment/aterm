# Research: ATerm MVP technical unknowns

**Feature**: `001-aterm-mvp` | **Date**: 2026-11-27
**Method**: six parallel investigations verified against the installed stack with scratch probes
under `/tmp/aterm-research-*`; no project files were modified by the investigations. Where a
claim could not be verified here it is listed under Open Questions rather than asserted.

## Environment (verified)

| Component | Version / state |
|---|---|
| OS | Ubuntu 24.04.5 LTS, kernel 7.0.0-44-generic |
| Python | 3.12.3 (`/usr/bin/python3`) |
| PyGObject | 3.48.2 (`python3-gi 3.48.2-1`) |
| GTK 3 | 3.24.41 (`gir1.2-gtk-3.0`); **GTK 4.14 typelib also installed** |
| VTE | 0.76.0 exposed as GI namespace `2.91` (`gir1.2-vte-2.91`) |
| GLib / GIO | 2.80.0 |
| tmux | 3.4, but **not the apt package**: `/home/dev/.local/bin/tmux` is a wrapper that sets `LD_LIBRARY_PATH` and execs `tmux.real`; `/usr/bin/tmux` is absent; `libevent_core-2.1.so.7` is only in `~/.local/lib/tmux` |
| Session | **Wayland** (`XDG_SESSION_TYPE=wayland`, `WAYLAND_DISPLAY=wayland-0`), XWayland `DISPLAY=:0` |
| pytest | 9.1.1 (`~/.local`), works with no display |
| Missing | Xvfb/xvfb-run, xdotool/ydotool/wtype, wl-copy/wl-paste/xclip/xsel, weston, dogtail/pyatspi; `python3.12-venv`/ensurepip; PEP 668 blocks pip installs |

**Hazard**: importing `Gtk` before `gi.require_version("Gtk", "3.0")` loads GTK 4.14, after which
requiring `Vte 2.91` fails with "Requiring namespace Gtk version 3.0, but 4.0 is already
loaded". Version pins must run in the first module executed, before any `gi.repository` import.

## Decision summary

| Area | Decision |
|---|---|
| VTE attachment | `Vte.Terminal.spawn_async` with 11 positional args; absolute tmux path; `envv=None`; one long-lived VTE per tab |
| tmux server | `tmux -L aterm`; `-f /dev/null` on the server-starting call; exact `-t =name`; post-create `has-session`; never `kill-server` |
| Clipboard | `key-press-event` on each terminal; gated `copy_clipboard_format(TEXT)`; `paste_clipboard()`; `set_context_menu()` |
| File monitoring | One filtered parent-directory monitor with `WATCH_MOVES`; per-viewer debounce; async re-read; byte comparison |
| GTK structure | `Gtk.Application` + one window; TreeView/TreeStore navigator and lazy file tree; Stack of per-project Notebooks; persistent `+` button; Paned layout; explicit focus |
| Packaging | Flat `aterm/` package at repo root + `bin/aterm` launcher + `.desktop`; system interpreter; no pip/venv |

---

## 1. Embedding a live tmux client in `Vte.Terminal` 2.91

### D1. Use `Vte.Terminal.spawn_async` as the single attach primitive

One asynchronous call creates the PTY and spawns the child; VTE auto-watches it and emits
`child-exited` without an explicit `watch_child()`.

- **Call shape (PyGObject 3.48, VTE 0.76)** — the binding takes **11 positional arguments after
  `self`**; the introspection docstring omits `child_setup_data`, and keyword arguments are
  rejected:

  ```python
  term.spawn_async(
      Vte.PtyFlags.DEFAULT,          # pty_flags
      project_dir,                   # working_directory (verified; see D4)
      argv,                          # argv list, no shell
      None,                          # envv: additive; None inherits
      GLib.SpawnFlags.DEFAULT,       # spawn_flags
      None,                          # child_setup
      None,                          # child_setup_data  <-- undocumented positional
      timeout_ms,                    # timeout
      Gio.Cancellable(),             # cancellable
      on_spawned,                    # callback(terminal, pid, error, user_data)
      None,                          # user_data
  )
  ```

- **Callback** receives `(terminal, pid, error, user_data)`. On exec failure: `pid == -1` and a
  `GLib.Error`; **no** `child-exited` follows. On success `pid > 0`, `error is None`.
- **Alternative** (works, but more wiring): `Vte.Pty.new_sync` → `term.set_pty(pty)` →
  `pty.spawn_async(...)` (10 positional args) → `pty.spawn_finish(result) -> (bool, pid)` →
  `term.watch_child(pid)`.
- **Evidence**: live tmux attach produced pid 54930 with `error=None`; `list-clients` showed
  `/dev/pts/50 132x43 term=xterm-256color session=...`; `feed_child(b'HELLO\n')` reached the
  session stdin.

### D2. Pass tmux as an argument array with an absolute executable path

`GLib.SpawnFlags.DEFAULT` does **not** search `PATH`: `argv[0]="tmux"` fails with execve ENOENT.
Resolve once with `shutil.which("tmux")` and pass the absolute path. `SEARCH_PATH` depends on the
effective child `PATH` and is fragile. `argv` is passed verbatim — metacharacters, `$(...)`,
quotes and newlines arrived as separate arguments and were never executed.

### D3. Pass `envv=None`; do not copy or replace the environment

`envv` is **additive** over the inherited environment. VTE injects `TERM=xterm-256color`,
`COLORTERM=truecolor`, `VTE_VERSION=7600`, overriding even a hostile parent `TERM`. Do not set
`TERM` unless a different terminfo entry is deliberately required.

### D4. Verify the project directory in the application

Neither VTE nor tmux validates it: `working_directory=/nonexistent` and
`tmux new-session -c /nonexistent` both silently fall back to `$HOME` and report success.
`new-session` returns rc 0 for an invalid `-c`. Verification is therefore mandatory
(§5.1 step 1, FR-015).

### D5. Keep exactly one long-lived `Vte.Terminal` per tab; hide, never destroy

Hidden pages in `Gtk.Stack`/`Gtk.Notebook` remain parented, keep their PTY and attachment
client, and still deliver `child-exited`. Destroying the widget sends **SIGKILL** to the child
(raw status 9) — which must not be interpreted as the session ending; the tmux session survives.

### D6. Derive health from the spawn callback and `child-exited`, then query tmux

`child-exited` delivers the **raw waitpid status** (`exit(3) → 768`, `SIGKILL → 9`); decode with
`os.waitstatus_to_exitcode`. Do **not** use `GLib.spawn_check_wait_status` (it raises on nonzero).

Exit status alone is ambiguous: external `detach-client` and external `kill-session` both
produced exit 0. After any attach-client exit, run pane_dead-aware discovery
(`list-sessions -F '#{session_name}\t#{pane_dead}'`) asynchronously: live and not dead → detached;
absent or dead → ended; query failure → unknown with retry.

### D7. Let VTE size the PTY; do not push sizes

VTE's own allocation handling updates the PTY and the tmux client (mapped 1000×700 → pty
110×38 and tmux 110×38; resize to 700×400 → 77×22). `char-size-changed` reports **character-cell
pixel size** (observed 9×18), not rows/columns — the docs say it should be called
`cell-size-changed`. `Terminal.set_size(columns, rows)` is ignored once the widget is mapped
(container allocation wins). `Pty.get_size()` returns `(ok, rows, columns)` while
`Pty.set_size()` takes `(rows, columns)` — reversed; avoid it.

### D8. Run tmux metadata subprocesses off the GTK main thread

`new-session`, `has-session`, `kill-session`, `list-sessions` are short but can block on server
startup or a wedged socket. Use `Gio.Subprocess`/`Gio.SubprocessLauncher` or a small worker and
marshal results with `GLib.idle_add`. The interactive attach is already async via `spawn_async`.

### D9. Guard widget teardown

Disconnect or flag `child-exited`/selection handlers before `destroy()`, and never treat the
teardown SIGKILL as a session outcome.

### D10. Pin the binding shape

The `spawn_async` positional signature is PyGObject-version-specific. Pin the tested versions in
the launch/dependency check, or assert the callable's argument count at startup so an upgrade
fails loudly instead of shifting arguments.

### Pitfalls

- Undocumented `child_setup_data` positional; docstring-based calls produce misleading
  `TypeError`s.
- `GLib.SpawnFlags.DEFAULT` does not search `PATH`.
- VTE injects `TERM`; overriding it can mismatch the emulator.
- Silent cwd fallback to `$HOME` in both VTE and tmux.
- Raw wait status; exit 0 is ambiguous.
- `destroy()` SIGKILLs the client; the session survives.
- Hidden terminals keep their last PTY size until shown again.

---

## 2. Dedicated tmux 3.4 server

### D1. Always address `tmux -L aterm`

`-L` selects an independent socket (`$TMUX_TMPDIR/tmux-<uid>/aterm`, default
`/tmp/tmux-<uid>/aterm`) and cannot reach the user's default server. `-S` would win over `-L` if
present, so never pass both. Use the same environment for management subprocesses and the attach
client so the socket path is stable. Never run bare `tmux`.

### D2. Start the server with `-f /dev/null`

A user `~/.tmux.conf` is loaded by the `-L aterm` server. A config with `destroy-unattached on`
destroyed the first detached session **during `new-session`** and then the server, while
`new-session` still returned 0. Corrective `set-option` after startup is too late. `-f /dev/null`
yields compiled defaults (destroy-unattached off, remain-on-exit off, exit-empty on, status on,
default-shell from `SHELL`/passwd) without modifying the user's configuration or default server.
Later clients do not re-read config, but pass the flag consistently.

**Trade-off (owner decision)**: the user's tmux keybindings/status settings do not apply inside
ATerm terminals. This is the only reliable way to guarantee session survival against a hostile
config; it is recorded as an open product decision.

### D3. Never `kill-server`; force or verify survival, and check ended state

- Never enable `destroy-unattached`; never use `kill-server` as shutdown.
- After startup, defensively ensure `destroy-unattached off` and `remain-on-exit off` **if an
  `aterm` server already exists** (a server ATerm starts with `-f /dev/null` already has the
  defaults).
- If `remain-on-exit` is observed on, a dead session still lists with `has-session rc 0` but
  `pane_dead=1`; check `pane_dead` before calling a listed session live.
- `exit-empty` is on: when the last session ends, the server exits. A missing server is a valid
  state, not an error.

### D4. Create with `new-session -d -s NAME -c DIR`

```sh
tmux -L aterm -f /dev/null new-session -d -s <name> -c <absolute-project-dir>
```

Pass no command, no `default-shell` override, no `-e PATH`. tmux starts the user's shell as a
**login shell** (`ps` argv0 `-bash`, `shopt -q login_shell` status 0), so `~/.profile` and normal
startup files apply. `default-shell` resolves from `SHELL` then passwd; an invalid `SHELL` falls
back to `/bin/bash`.

### D5. Validate the directory and post-check creation

- Validate that the project path is an existing, accessible directory before persisting and
  creating (§5.1, FR-015).
- `new-session` can return **0 even when it failed** (invalid `-c`, missing `-S` parent, `-L`
  name containing `/`). After creation, confirm with `has-session -t =<name>`.
- Persist the identity/association and confirm the atomic write **before** `new-session` (§8,
  FR-006).

### D6. Inherit the GUI environment unchanged

The server's global environment is captured from the first client and is not refreshed by later
clients. A new pane's `PATH` is taken from the client that runs `new-session` (tmux source), so
the GUI's environment at creation time is authoritative; the login shell then applies the user's
startup files. `update-environment` covers only `DISPLAY`, `KRB5CCNAME`, `SSH_ASKPASS`,
`SSH_AUTH_SOCK`, `SSH_AGENT_PID`, `SSH_CONNECTION`, `WINDOWID`, `XAUTHORITY` — not `PATH`,
`XDG_RUNTIME_DIR`, `DBUS_SESSION_BUS_ADDRESS`, `LANG`, or `HOME`.

The VTE attach client needs a capable `TERM`; VTE injects `xterm-256color`, which worked
(`tmux list-clients` showed `term=xterm-256color`). `TERM` unset or `dumb` fails with
"open terminal failed: terminal does not support clear".

### D7. Exact targeting and safe names

- Session commands (`has-session`, `attach-session`, `kill-session`, `list-panes`) accept
  `-t =NAME`.
- Pane-target commands (`send-keys`, `capture-pane`, `show-options -t`) reject a bare `=NAME`;
  use `=NAME:0`.
- Without `=`, a unique prefix can match a **different, longer** session name (observed
  `has-session -t ambig_on` matched `ambig_one`), which is unsafe for destructive operations.
- Generate names only from `[A-Za-z0-9_-]`. tmux silently rewrites `:` and `.` to `_`, which can
  collide two identities; `=` is stored literally; names are case-sensitive.
- Use a deterministic `aterm_<terminal-id>` form.

### D8. Startup discovery

```sh
tmux -L aterm list-sessions -F '#{session_name}'
```

- rc 0 → live server; one newline-terminated name per session.
- rc 1 → no server, regardless of whether the socket file is absent
  (`error connecting ... (No such file or directory)`) or stale (`no server running on ...`).
- Any persisted name missing from the live set is ended/unavailable; never present it as
  recovered and never recreate it.
- The socket **file** is not authoritative: it survives normal server exit, `kill-server`, and
  SIGKILL. Detect liveness by command exit status/listing, not file existence.

### D9. Inspect options only on the dedicated server

Use `show-options -s` (server), `-g` (global session), `-gw` (global window), and `-A -t
=NAME:0` for effective inherited values. `show-options` requires a live server and does not start
one.

### D10. Resolve the installed tmux correctly

On this machine tmux is a wrapper requiring its own directory on `PATH` and setting
`LD_LIBRARY_PATH`; `tmux.real` fails without it and `/usr/bin/tmux` does not exist. Resolve with
`shutil.which("tmux")`, run `tmux -V` with a timeout as a dependency check, and report an
actionable error if either fails. If a `.desktop` launch has a minimal `PATH`, fall back to
common locations (`~/.local/bin`, `/usr/local/bin`, `/usr/bin`, `/snap/bin`) before reporting
F4.

### Failure taxonomy

| Observation | Meaning | Handling |
|---|---|---|
| absent/stale socket, rc 1 | No server / no sessions | Empty live set; keep metadata |
| `can't find session: NAME` | Ended externally | Ended/unavailable; remove stale association or show ended |
| `duplicate session: NAME` | Collision/race | Do not attach blindly; report/reconcile |
| `new-session` rc 0 but `has-session` rc 1 | Creation failed silently | Report; no live terminal recorded |
| `no sessions` from attach | Server absent | Unavailable; never launch a replacement |
| `open terminal failed: not a terminal` / `terminal does not support clear` | Bad attach client/TERM | Report; fix TERM |

---

## 3. Clipboard and keyboard

### D1. Handle keys with `key-press-event` on each `Vte.Terminal`

Connecting to the terminal instance (not a window/app accelerator) scopes the behaviour to the
focused terminal, so `Gtk.Entry` and the text viewer keep normal clipboard behaviour (D7). The
handler runs before VTE's class default handler: returning `True` consumes, `False` forwards.

### D2. Conditional Ctrl+C

```python
if terminal.get_has_selection():
    terminal.copy_clipboard_format(Vte.Format.TEXT)
    return True          # consume; do not deliver SIGINT
return False             # let VTE forward 0x03
```

- `copy_clipboard_format(Vte.Format.TEXT)` is the non-deprecated text-copy call and writes
  `Gdk.SELECTION_CLIPBOARD`.
- **Critical**: calling it with **no selection overwrites the system clipboard with an empty
  string** (observed `KEEP_ME` → `""`). Gate every copy on `get_has_selection()`.
- With no selection, returning `False` forwarded `0x03`; a cooked child was killed by signal 2.

### D3. Ctrl+V through VTE's native paste

```python
terminal.paste_clipboard()
return True
```

- `paste_clipboard()` reads `GDK_SELECTION_CLIPBOARD`, applies bracketed-paste mode, and does not
  append a newline. Observed clipboard `PASTED` → child bytes `50 41 53 54 45 44` only, with no
  `0x16` and no `0x0a`.
- `paste_clipboard_format` **does not exist** in VTE 0.76 — do not plan around it.
- Do not read the clipboard in application code (`Gtk.Clipboard.wait_for_text()` blocks), do not
  synthesise keypresses, and do not issue shell commands.

### D4. Context menu via `set_context_menu()`

VTE 0.76 shows **no** context menu unless the application installs one. Build one `Gtk.Menu` per
terminal with Copy and Paste items that call the same handlers as the keyboard path, and install
it with `terminal.set_context_menu(menu)`. Update Copy sensitivity from `selection-changed`.
Do not call `set_context_menu(None)` (PyGObject warnings); set it once.

### D5. Use CLIPBOARD, not PRIMARY

The required contract is the system clipboard. `copy_clipboard_format` and `paste_clipboard`
operate on `CLIPBOARD`; VTE separately auto-copies selections to `PRIMARY`, which is optional
toolkit behaviour. Setting `PRIMARY` from another client can clear VTE's selection — do not
touch it between selecting and copying.

### D6. Modifier discipline

Handle only plain Ctrl+C/Ctrl+V; skip Ctrl+Shift+C/V (VTE's own bindings) and Alt/Meta
combinations. Use `Gdk.keyval_to_lower()` so Caps Lock/Shift do not defeat the comparison.
Query `get_has_selection()` at key time; do not cache it.

### D7. Acceptance is manual on the Wayland desktop

On Wayland, GTK gates clipboard offers to the focused client; an unattended second process
reading `CLIPBOARD` gets `None`. Cross-process copy/paste **did** work on XWayland
(`GDK_BACKEND=x11`), but that is a different backend and must be reported as such. Real mouse
selection, right-click, hardware keycodes and input methods must be exercised manually.
`Gtk.test_widget_send_key` does not deliver on Wayland; synthesized button events did not reach
VTE.

### Pitfalls

- `paste_clipboard_format` absent; `copy_clipboard` deprecated.
- Empty-string clipboard destruction on ungated copy.
- No default context menu in VTE 0.76.
- Wayland focus gating for external clipboard reads.
- Window-level accelerators break entry/viewer behaviour.

---

## 4. GIO open-file monitoring

### D1. One filtered parent-directory monitor with `WATCH_MOVES`

```python
monitor = Gio.File.new_for_path(parent_dir).monitor_directory(
    Gio.FileMonitorFlags.WATCH_MOVES, None)
```

- The parent-directory inode is stable across temp-file-plus-rename replacement, so the monitor
  survives the save that replaces the file.
- `strace` showed that `monitor_file()` on this GLib 2.80 Linux backend **secretly watches the
  parent directory** anyway; that is an undocumented implementation detail, not a portable
  guarantee. `monitor_file()` also emits `DELETED` for the temp path, which can be mistaken for
  the open file being deleted.
- `WATCH_MOVES` collapses a same-directory replacement into one `RENAMED(tmp → target)` and a
  cross-directory replacement into `MOVED_IN(target)`.
- This replaces the earlier dual file+directory design: one monitor is sufficient, avoids
  duplicate events/reloads, and needs no recreation after each save.

### D2. Filter to the exact open path

Accept an event only when `file.get_path() == open_path`, or when `other_file is not None` and
`other_file.get_path() == open_path` (for `RENAMED`/`MOVED`). Ignore temp files and siblings.
A directory monitor reports every child; without filtering it becomes directory-level watching,
which §7.3 and Constitution IV forbid.

### D3. Treat path loss as viewer state

- `DELETED`/`MOVED_OUT` with `file == open_path`, or `RENAMED` with `file == open_path` and
  `other_file != open_path`, marks the viewer deleted/unavailable while keeping its content and
  tab.
- A later `CREATED`/`CHANGED`/`MOVED_IN` whose `other_file == open_path` clears the state and
  reloads.
- Never follow a rename of the open file; the viewer stays bound to the path the user opened.

### D4. Per-viewer debounce, not the rate-limit property

Remove the pending `GLib.timeout` and add a new short timeout (tens of ms; implementation
choice) per relevant event, then perform exactly one reload. Measured: three appends 10 ms
apart gave 4 reads with idle-only coalescing vs 2 with a 50 ms reset-per-event debounce. The
`rate-limit` property defaults to 800 ms but did **not** merge writes 10 ms apart.

### D5. Async re-read by path, byte comparison, scroll preservation

Use `Gio.File.new_for_path(open_path).load_contents_async()`; compare the returned **bytes** with
the last displayed bytes. If equal, do nothing. If different, capture the `ScrolledWindow`
vertical adjustment, replace the read-only buffer, then restore the adjustment. Measured:
naive `set_text` moved scroll 1234.0 → 10.0; restoring it returned 1234.0. `etag`/mtime are not
content identity (an identical-byte replacement changes the inode and etag).

### D6. Lifecycle: create on the GTK main thread, cancel and disconnect on close

Store the monitor, handler id, pending debounce source id and a `Gio.Cancellable` for the
in-flight read. On close: remove the pending source, disconnect the handler, `monitor.cancel()`,
cancel the read, drop references. `cancel()` is permanent and there is no "cancelled" signal;
re-establish a **new** monitor if the parent directory itself is replaced or `is_cancelled()` is
true. Cancel the read so a completion cannot touch a destroyed widget.

### D7. Threading

Create the monitor on the GTK main thread; `changed` is delivered in the thread-default
`GLib.MainContext` of the creating thread. Under `Gtk.main()` on Wayland all events arrived on
the GTK main thread. Start the async read there; the completion also runs there. If a monitor is
ever created off-thread, marshal UI updates with `GLib.idle_add`.

### D8. Error handling

Validate the target as a regular readable file before opening; monitor creation does **not**
fail for a nonexistent parent or a directory. Map `Gio.File.load_contents()` errors:
`G_IO_ERROR_NOT_FOUND` (1) → deleted, `G_IO_ERROR_IS_DIRECTORY` (3) → unsupported,
`G_IO_ERROR_PERMISSION_DENIED` (14) → permission error. Decode strictly as UTF-8; invalid bytes
→ unsupported/binary indication, never rendered as text. `ATTRIBUTE_CHANGED` (e.g. after
`chmod`) is a natural retry trigger. Never close the tab or touch terminals on error.

### Observed event sequences (GLib 2.80, Wayland, inotify)

In-place append to an open file:

```text
FILE changed, FILE changes-done-hint, DIR changed, DIR changes-done-hint
```

Atomic replacement with `monitor_directory(parent, WATCH_MOVES)`:

```text
CREATED(tmp), CHANGED(tmp), CHANGES_DONE_HINT(tmp), RENAMED(tmp -> target)
```

With an exact-path filter the visible sequence is `CREATED(target), CHANGES_DONE_HINT(target)`;
a replacement whose destination is the open path is matched via `other_file`.

### Pitfalls

- `monitor_file()` temp-path `DELETED`; do not treat it as deletion of the open file.
- Unfiltered directory monitor reloads on unrelated files.
- `cancel()` is permanent; recreate, do not restart.
- No `cancelled` signal; use `is_cancelled()`.
- Monitor creation does not validate paths.
- Bound-method handlers create viewer↔monitor cycles; disconnect on close.
- Removing an already-fired source raises; clear the id inside the callback.
- Parent-directory replacement invalidates the monitor; re-establish it.
- Symlinked paths: `realpath` normalisation is unverified (Open Question).

---

## 5. GTK 3.24 UI structure

### D1. One `Gtk.Application`, stable valid id, `HANDLES_COMMAND_LINE`

Build the single `Gtk.ApplicationWindow` in `activate` (guard against rebuilding) and present it
on later activations. Ignore argv in the command-line handler and call `activate()`. Do not use
`NON_UNIQUE` or a lock file. The id must be a valid D-Bus name (no component starting with a
digit). A window is what keeps `GtkApplication` alive; a windowless app returns immediately.

### D2. No persistence, reconstruction, or tmux work in shutdown handlers

`Gtk.Application::shutdown`, `delete-event`, `destroy`, `atexit` are skipped on SIGKILL, so they
cannot be the source of truth. Persist every mutation immediately; at startup load config and
discover/match real tmux sessions. Closing the window must not kill sessions.

### D3. Navigator: `Gtk.TreeView` + `Gtk.TreeStore`

Columns `(kind, stable id, display name)`, `SelectionMode.SINGLE`, and a `TreeSelection`
`select_function` returning `False` for `kind="group"` so only projects can be selected. Group
rows remain expandable; toggle them from `row-activated`. Key all lookups by stable id, never by
name or path.

### D4. File tree: lazy `TreeView`/`TreeStore`

One text column; root entries of the selected project loaded on demand. Give every directory row
a placeholder child so its expander exists; on `row-expanded`, clear and re-read that row's
children **every time** (including re-expansion). Read directories off the GTK main thread, show
a loading child, and replace it with entries or an error child. Do not follow directory symlinks
(show them non-expandable); never recurse or monitor the project tree. Drop stale async results
using a project id + generation token.

### D5. Workspace: `Gtk.Stack` with one `Gtk.Notebook` per project

Key stack pages by stable project id; project switching is `set_visible_child_name(project_id)`.
Never reparent a notebook or remove its pages on a switch. Set the visible child after the
window is shown and on every selection change. Use a blank placeholder page when nothing is
selected. Hidden pages keep their tabs and VTE clients alive.

### D6. Tabs: `Gtk.Notebook`, custom labels, remove only on close

Custom tab label = `Gtk.Box` with an ellipsized `Gtk.Label` and a flat close `Gtk.Button`.
Switch with `set_current_page`; call `remove_page` only for an actual confirmed/ file close.
For pages created at runtime, call `page.show_all()` (and show label widgets) before
`set_current_page`, or the switch silently stays on the old page. In `switch-page`, use the
**page argument** — `get_current_page()` still returns the previous page inside the handler.
Do not enable tab reordering.

### D7. The `+` action is a persistent `Gtk.Button`

`Gtk.Notebook.set_action_widget` is invisible with zero pages (mapped 1×1 at y=-1), so it cannot
serve as the always-visible new-terminal action. Put a small toolbar button above the workspace
(or each notebook), sensitive only when a project is selected.

### D8. Layout with `Gtk.Paned`

Outer horizontal `Paned`: left column `pack1(resize=False, shrink=False)`, workspace
`pack2(resize=True, shrink=True)`. Left column is a vertical `Paned`: navigator
`pack1(False, False)` above the file pane `pack2(True, True)`. Wrap trees in
`Gtk.ScrolledWindow`. `set_position` applies/clamps at the next allocation. Do not persist pane
geometry (not required).

### D9. Move focus explicitly

GTK does not focus the newly shown page (focus stayed on the `Gtk.Notebook`). After every tab
switch, project switch, tab creation/close, and dialog dismissal, call
`GLib.idle_add(term.grab_focus)` or `text_view.grab_focus()` for the active page. In
`switch-page`, use the page argument. Do not install Ctrl+C/Ctrl+V as application accelerators.

### D10. Dialogs

`Gtk.MessageDialog(transient_for=window, modal=True, destroy_with_parent=True, ...)` with
explicit custom buttons for terminal-close confirmation and errors; default response
`CANCEL`; `run()` then `destroy()`. `modal` defaults to **False** in GTK 3.24.41. Rename uses
`Gtk.Dialog` + `Gtk.Entry`, selects all, rejects empty, and changes only the display name.
Show an inline error page for an unavailable project directory and modal dialogs for action
failures. Marshal worker errors with `GLib.idle_add`. File-tab and app close need no
confirmation.

### D11. Selection coupling by stable id

One `current_project_id` in a workspace controller. Navigator rows carry the stable id; a
selection resolves the same `Project` record for the file tree root and the workspace stack
page. Block `selection-changed` while rebuilding/moving rows, then reselect by id. If the
directory is unavailable, keep the project selected, keep its workspace and VTE clients alive,
show the file-pane error, and retry later. Rename/move changes only metadata/model rows.

### D12. Reconnection presentation

Create tabs/VTE only for persisted terminals whose session is discovered live. Present a
persisted terminal whose session is absent as an **ended/unavailable** tab (a wrapper
`Gtk.Stack` with terminal and ended pages) or remove the stale association — never launch a
replacement shell. When the attach client exits, query pane_dead-aware discovery; if live
(manual detach), show a detached state with reattach; if absent or dead, move the tab to the
ended page; a failed query shows unknown with retry. Closing an ended
tab removes its association.

Eager vs lazy attach at startup is a resource/implementation choice; §5.6 says "when needed".
Recommended: create workspace tabs from persisted metadata, and attach the VTE when the project
is first selected (lazy), unless measured startup cost makes eager preferable.

### Pitfalls

- `Gtk.Stack` pre-show `set_visible_child_name` can be overwritten at map time.
- Notebook pages added after show need explicit `show_all()`.
- `switch-page` page argument vs `get_current_page()`.
- `remove_page` destroys the VTE; never use it for switching.
- Notebook action widget unusable as `+`.
- Focus is not moved automatically.
- TreeIters are invalidated by model mutations; use ids/paths.
- `TreeStore.clear()` unselects; reselect by id.
- `Gtk.ListBox` has no `append()` and no hierarchy.
- `MessageDialog.modal` defaults to False.
- GTK4-only classes are absent.
- Never do persistence/kill in shutdown handlers.
- Hidden VTE pages keep `visible=True`; use `mapped`/`get_visible_child_name()`.
- Close-button callbacks must use the captured page, not the current page.

---

## 6. Ubuntu runtime, packaging, and verification

### D1. Flat `aterm/` package at the repository root; system interpreter; no pip/venv

`python3 -m aterm` works from the repository root with no installation. Use the system
interpreter: it is the only one where PyGObject, GTK 3 and VTE 2.91 typelibs are visible. PEP 668
blocks pip installs and `python3.12-venv`/ensurepip is absent, so a wheel/editable/venv design
would fail here. A `src/` layout would require `PYTHONPATH` or installation; keep it flat.

### D2. `bin/aterm` launcher and `aterm.desktop`

`bin/aterm` resolves its own location with `readlink -f` (a plain `dirname "$0"` breaks through
symlinks), sets `PYTHONPATH` to the repo root, and execs `/usr/bin/python3 -m aterm`.

`aterm.desktop` uses the absolute launcher path, `Terminal=false`,
`Icon=utilities-terminal`, `Categories=Utility;TerminalEmulator;`, and no field codes. Never put
shell syntax or environment assignments in `Exec`; `desktop-file-validate` does **not** reject
them. Validate and run `update-desktop-database`.

### D3. Startup dependency check before building the window

Order: import `gi`; `gi.require_version("Gtk", "3.0")`; `gi.require_version("Vte", "2.91")`;
import `Gtk`, `Vte`; `shutil.which("tmux")` then `tmux -V` with a timeout; `Gtk.init_check()`.
On failure print a concise stderr message naming the dependency and the apt package or PATH fix,
then exit 1. Do not attempt a GTK dialog before GTK and a display are known good. Checking only
that tmux exists is insufficient — the wrapper can exist and still fail to load.

### D4. Config path and atomic write

`os.path.join(GLib.get_user_config_dir(), "aterm", "config.json")`; reject a non-absolute result
and fall back to `~/.config`. `GLib.get_user_config_dir()` caches its value and GLib 2.80
returns a relative `XDG_CONFIG_HOME` verbatim, so guard with `os.path.isabs`. Write with
`tempfile.mkstemp(dir=<config dir>)`, UTF-8 JSON, flush + `os.fsync`, `os.replace`, then fsync
the directory; resulting mode 0600. A temp file in `/tmp` can be on another filesystem and
`os.replace` then fails with EXDEV. A missing file = empty state; malformed/unreadable JSON is
reported and the original bytes are never rewritten. Confirm the write before `new-session`.

### D5. tmux resolution and environment

Resolve once with `shutil.which("tmux")`, verify with `tmux -V`, pass the absolute path to
`spawn_async` with `envv=None`. Do not sanitise `PATH`. Start the server with `-L aterm -f
/dev/null`. On this machine the wrapper needs its directory on `PATH` and sets its own
`LD_LIBRARY_PATH`; do not invoke `tmux.real` directly.

### D6. Two-tier verification

- **pytest, no display**: config atomicity/validation and preservation, model invariants,
  session-name derivation, tmux argv construction and `=` targeting, dependency-check failure
  modes, UTF-8 decoding, monitor wiring with fake paths.
- **Manual, real desktop**: clipboard D1–D7 with real keyboard/mouse, TUI resize B5, GUI
  kill/restart/reconnect C1–C3 and F1, plus resource measurement. Isolate destructive runs with
  `XDG_CONFIG_HOME` and `TMUX_TMPDIR` set **before** process start.
- Do not claim headless evidence for clipboard, TUI input, or process survival. Xvfb and input
  automation are not installed here; installing Xvfb could give a smoke test but would not
  reproduce Wayland clipboard semantics.

### D7. Reporting obligations

State Ubuntu/kernel, Python/gi/GTK/VTE/GLib/tmux versions (including the user-local wrapper),
the display server actually exercised (native Wayland by default; XWayland only when
`GDK_BACKEND=x11` is forced), tests run and not run with reasons, measured resource use with the
measurement command, and verified vs assumed behaviour. Never present a numeric budget as an
acceptance threshold. Baselines measured here are **not** ATerm usage: plain Python ≈ 9.6 MB
RSS, GTK3+VTE import ≈ 33.6 MB, dependency checker ≈ 40 MB.

---

## Open questions

### Product decisions approved by the owner (2026-11-27)

1. **tmux configuration isolation** — approved: start the dedicated server with `-f /dev/null`.
   The user's tmux keybindings/status settings do not apply inside ATerm terminals; survival is
   guaranteed against a hostile `~/.tmux.conf`.
2. **User-initiated detach (`Ctrl-b d`)** — approved: when the attach client exits 0 and
   pane_dead-aware discovery confirms the session is alive, show a truthful **detached** state with an
   explicit reattach action. Do not auto-reattach; do not show a live session as ended.
3. **Ended-session presentation** — approved: keep an **ended/unavailable tab**; closing it
   removes the association. Never present it as recovered.

### Implementation choices recorded (not new product features)

- Startup selection: no project selected initially, blank workspace placeholder; no persisted
  last-selected project.
- Navigator reordering: explicit Move Up/Down model actions rather than drag-and-drop.
- Project removal: no additional confirmation (the spec mandates confirmation only for terminal
  tab close); a project with live terminals must have them closed first.
- Copy menu: Copy item disabled when there is no selection (never a clipboard-clearing no-op).
- Startup attachment: lazy — create tabs from persisted metadata, attach the VTE when the
  project is first selected; eager attachment is permitted but not chosen.
- Pane sizes/window geometry: not persisted.

### Unverified here (must be proven on the integrated app)

- Wayland-native external clipboard transfer and the right-click popup with real input (D1–D7).
- A real full-screen TUI redraw on resize (B5) and repeated integrated tab/project switching (B6).
- GUI close/crash/kill reconnect with foreground process identity comparison (C1–C3), and F1.
- B7 with a real unrelated session on the default server (requires a disposable user/VM).
- A real `.desktop` launch with a stripped environment.
- Symlinked files/directories: which path the monitor watches and whether full-path comparison
  needs `realpath` normalisation.
- Large files, very large directories, many viewers, and GVfs/remote filesystems.
- X11 native (not XWayland) behaviour.
- A genuinely missing PyGObject (F4) needs a container or an installed venv.

## Sources

- Specification: `docs/specification/ATerm_MVP_Specification.md` §1.1, §2, §3, §4, §5.1–§5.6,
  §6, §7.1–§7.3, §8, §9, §10 A–F, §11.
- Constitution: `.specify/memory/constitution.md` I–V.
- Local probes: `/tmp/aterm-research-vte-tmux/`, `/tmp/aterm-research-tmux/`,
  `/tmp/aterm-research-clipboard/`, `/tmp/aterm-research-gio-watch/`,
  `/tmp/aterm-research-gtk3-ui/`, `/tmp/aterm-research-runtime/` (scripts and logs).
- VTE 0.76 docs: `spawn_async`, `copy_clipboard`, `paste_clipboard`, `set_context_menu`,
  `char-size-changed`, `child-exited`.
- GIO docs: `FileMonitor`, `FileMonitorFlags` (`WATCH_MOVES`), `FileMonitorEvent`,
  `File.monitor_directory`, `File.load_contents_async`.
- tmux 3.4 source: `spawn.c` (PATH-from-client, cwd fallback), `environ.c`, `cmd-new-session.c`.
- GTK 3 docs: `Application`, `ApplicationWindow`, `Notebook`, `Stack`, `TreeView`, `TreeStore`,
  `TreeSelection`, `Paned`, `Dialog`, `MessageDialog`.
- GLib/GIO `get_user_config_dir`, `SpawnFlags`; PEP 668; XDG Base Directory and Desktop Entry
  specifications.
