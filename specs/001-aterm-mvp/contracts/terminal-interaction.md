# Contract: terminal interaction (PTY, keyboard, clipboard)

**Applies to**: the VTE widget backing each terminal tab.
**Source**: specification §5.1–§5.3, §6, §10 B5/D1–D7; Constitution II and V; FR-003, FR-013,
FR-016.
**Evidence**: `research.md` §1 and §3; probes in `/tmp/aterm-research-vte-tmux/` and
`/tmp/aterm-research-clipboard/`.

## PTY and attachment

- Each terminal tab owns exactly one `Vte.Terminal` and exactly one real PTY; tabs never share a
  shell or PTY (B1, B3).
- The PTY child is the tmux attach client for that tab's session, spawned from an argument
  array. No shell string, no pipes, no `capture-pane`, no web terminal (Constitution II).
- Keep exactly one long-lived VTE per tab for the whole GUI session. Hide it on tab/project
  switch (`Gtk.Stack` / `Gtk.Notebook`); **do not destroy it**. Destroying sends SIGKILL to the
  attach client (`child-exited` raw status 9); the tmux session survives, but the attachment and
  VTE scrollback are lost.
- Terminal output uses VTE's bounded scrollback: the application sets 5,000 lines rather than
  relying on a toolkit default. tmux keeps its own session history, 10,000 lines since decision
  D1, reachable through copy-mode (Ctrl+B then `[`); the two numbers describe different buffers
  and neither is unbounded. The limit applies to panes created after it is set: a pane that
  already existed when ATerm started applying the option keeps the 2,000 lines it was created
  with, and only new panes get 10,000. No unbounded output copy is kept.
- On a user-initiated tab/project switch — a click in the navigator, Enter on a row, an opened
  file, a new terminal — explicitly focus the active terminal (`GLib.idle_add(term.grab_focus)`);
  GTK does not move focus into the newly shown page. Browsing with the arrow keys or typing a
  case-insensitive project-name prefix changes the selection and shows the project while keyboard
  input stays in the navigator (UI-01). Type-ahead searches visible project rows. When visible
  projects share a name, use the search's Up and Down keys to choose the intended row (BL-A3).

### Spawn call (verified PyGObject 3.48 / VTE 0.76)

The binding takes **11 positional arguments after `self`**. The introspection docstring omits
`child_setup_data`; keyword arguments are rejected.

```python
term.spawn_async(
    Vte.PtyFlags.DEFAULT,        # pty_flags
    project_dir,                 # working_directory (must be verified)
    argv,                        # [absolute_tmux, "-L", "aterm", "attach-session", "-t", "=" + name]
    None,                        # envv — additive; None inherits the GUI environment
    GLib.SpawnFlags.DEFAULT,     # DEFAULT does NOT search PATH
    None,                        # child_setup
    None,                        # child_setup_data — undocumented positional
    timeout_ms,                  # timeout
    Gio.Cancellable(),           # cancellable
    on_spawned,                  # callback(terminal, pid, error, user_data)
    None,                        # user_data
)
```

- Pass the absolute path resolved by `shutil.which("tmux")`; a bare `"tmux"` fails with execve
  ENOENT under `SpawnFlags.DEFAULT`.
- Pass `envv=None`. The environment is additive; VTE injects `TERM=xterm-256color`,
  `COLORTERM=truecolor`, and `VTE_VERSION`. Do not copy or replace the environment.
- **Callback**: `(terminal, pid, error, user_data)`. Exec failure → `pid == -1` and a
  `GLib.Error`, with no `child-exited`. Success → `pid > 0`, `error is None`.
- `child-exited` delivers the **raw wait status**; decode with `os.waitstatus_to_exitcode`. Do
  not use `GLib.spawn_check_wait_status` (raises on nonzero).
- An attach-client exit is ambiguous: external detach and external kill-session both produce 0,
  and a non-zero client exit can follow a live session. Run `discover_sessions`
  (`list-sessions -F '#{session_name}\t#{pane_dead}'`) asynchronously afterward:
  - live and not `pane_dead` → keep the tab, show a truthful **detached** indication with an
    explicit Reattach action; the action spawns a new attach client for the same session (no new
    shell/agent).
  - absent or `pane_dead=1` → move the tab to the ended page.
  - query error/timeout → show **unknown** with a retry action, never a false ended claim.
  Never auto-reattach, never launch a replacement, and never claim a live session ended.
- Guard teardown: disconnect/flag `child-exited` and selection handlers before `destroy()`, and
  never treat the teardown SIGKILL as a session outcome.

### Sizing

VTE updates the PTY (and therefore the tmux client) from widget allocation automatically. Do not
connect `char-size-changed` as a grid signal — it reports **character-cell pixel size** (observed
9×18), not rows/columns. Do not call `Pty.set_size` (its argument order is `(rows, columns)`,
reversed from `Terminal.set_size(columns, rows)`, and VTE's allocation wins once mapped). For
diagnostics use `get_column_count()` / `get_row_count()` or `Pty.get_size() -> (ok, rows,
columns)`.

## Clipboard and keyboard contract

Clipboard handlers are connected to each `Vte.Terminal` via `key-press-event`. They MUST NOT be installed
as window-wide accelerators or `Gtk.Application` actions, so `Gtk.Entry`, `Gtk.TextView`, and the
read-only file viewer keep normal clipboard behaviour (D7). The handler runs before VTE's class
default handler: return `True` to consume, `False` to forward.

| Input | Required handling | Verified API |
|---|---|---|
| Mouse drag | VTE-native text selection, including under child mouse reporting | ATerm pointer policy delegates to VTE's native selection handler |
| `Ctrl+C` with a terminal selection | Copy to the **system** clipboard; consume; do not deliver `SIGINT` | `get_has_selection()` then `copy_clipboard_format(Vte.Format.TEXT)` |
| `Ctrl+C` with no terminal selection | Do not consume; let VTE deliver `0x03` | handler returns `False` |
| `Ctrl+V` | Paste system-clipboard text through VTE's native paste; consume so no raw `^V` leaks; no added newline | `paste_clipboard()` |
| Right-click inside the terminal | Show a `Gtk.Menu` with Copy and Paste, installed on the terminal | `set_context_menu(menu)` |
| F10 with VTE focus | Deliver the original event to the focused VTE before GTK applies its menu shortcut | `Gtk.Window.propagate_key_event()` |
| Approved application chord | Claim only a D-05 approved Ctrl+Shift+letter that passed D8. Ctrl+Shift+E and Ctrl+Shift+U stay with the input method. | One `Gio.SimpleAction` binding |
| Ctrl+Shift+P | Open Go to Terminal on the 0.4.0 candidate. Focus moves to its filter. Plain Ctrl+P keeps the existing VTE route. | `app.go-to-terminal` under [spec 008](../../008-terminal-switcher/spec.md) |
| Shift+Page Up or Shift+Page Down | The history route in spec 009 is the single D-05 exception. VTE owns the existing behavior until that route ships. | Focused terminal key handler |
| Any other key | The focused VTE and tmux receive the existing event path. Plain Ctrl+letter, Alt+letter, Alt+digit, Ctrl+Page Up and Ctrl+Page Down, Escape and the remaining function keys stay out of ATerm's global bindings. | Clipboard handler returns `False` for other keys |

### Hard rules

BL-D34 (owner correction, 14 December 2026) reserves ordinary left drag and
right-click for the native selection/menu even under child mouse reporting.
ATerm may adapt pointer-event modifiers to VTE's existing bypass; the user must
not need Shift. A new plain drag replaces rather than extends the old selection.
Explicit Shift, double/triple click and existing wheel handling are preserved.
No selection/copy gesture may send a click/drag or Ctrl+C interrupt to the child.
This overrides the earlier SEC-13 acceptance of Shift-drag as the only route;
it does not enable tmux mouse or add a tmux-buffer clipboard bridge.

1. **Gate every copy on `get_has_selection()`.** Calling `copy_clipboard_format(TEXT)` with no
   selection overwrites the system clipboard with an empty string (verified `KEEP_ME` → `""`).
2. Use `CLIPBOARD` (`Gdk.SELECTION_CLIPBOARD`), not `PRIMARY`. VTE's automatic PRIMARY update is
   optional toolkit behaviour, not the required contract.
3. `paste_clipboard_format` **does not exist** in VTE 0.76. Use `paste_clipboard()` only.
   `copy_clipboard` is deprecated; use `copy_clipboard_format(Vte.Format.TEXT)`.
4. Paste MUST NOT synthesise keypresses, feed `0x16`, run shell commands, or append a newline.
   VTE's paste path handles bracketed paste and preserves the exact copied text.
5. VTE 0.76 shows **no context menu by default**; the application MUST call
   `set_context_menu(menu)`. Do not call `set_context_menu(None)` (PyGObject warnings). The menu's
   Copy/Paste items MUST call the same handlers as the keyboard path; update Copy sensitivity on
   `selection-changed`.
6. Handle only plain Ctrl+C/Ctrl+V; skip Ctrl+Shift+C/V (VTE's own bindings) and Alt/Meta. Use
   `Gdk.keyval_to_lower()` so Caps Lock/Shift do not defeat the comparison. Query
   `get_has_selection()` at key time; do not cache it.
7. On a user-initiated tab/project switch, focus the visible terminal so input goes to it, not a
   hidden one. Keyboard cursor movement in the project tree must not move focus out of the tree
   (UI-01).
8. Clipboard text must support Unicode and multiline content (D5, D6).

### Verification boundary

On Wayland, GTK gates clipboard offers to the focused client; an unattended second process
reading `CLIPBOARD` gets `None`. Cross-process copy/paste worked on XWayland
(`GDK_BACKEND=x11`), but that is a different backend. D1–D7 must be exercised with real
keyboard/mouse input on the integrated application on Ubuntu, and the display server tested must
be reported. `Gtk.test_widget_send_key` does not deliver on Wayland; synthesised button events did
not reach VTE. Headless tests may supplement, never substitute (Constitution V).
