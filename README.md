# ATerm

ATerm is a local Ubuntu desktop application for organising terminal work by project. It runs
independent terminals in existing project directories, keeps them alive in a dedicated tmux
server when the GUI closes, and browses and edits project files with automatic reload.

**Version:** 0.2.0 — see [`CHANGELOG.md`](CHANGELOG.md) and [`docs/releases/v0.2.0.md`](docs/releases/v0.2.0.md).

**Status:** all required feature areas are implemented and 0.2.0 closes both independent
audits' safety and ergonomics findings (see `docs/plan-2026-11-30.md`). The GUI and clipboard
acceptance rows were recorded before those changes and are pinned to their date, not to this
tree; physical Wayland clipboard input remains outstanding. See
`tests/acceptance/results.md` and `docs/verification-report.md`.

## Requirements

Ubuntu 24.04 (or a comparable desktop) with:

```sh
sudo apt install python3 python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91 tmux
```

Verified versions: Python 3.12.3, PyGObject 3.48.2, GTK 3.24.41, VTE 0.76.0, GLib 2.80.0,
tmux 3.4.

## Run

There is no build or install step. ATerm uses the system interpreter, because PEP 668 blocks
pip installs and `python3.12-venv` is absent on the target machine.

```sh
# from the repository root
python3 -m aterm

# or from any directory
bin/aterm
```

Configuration is written atomically to `$XDG_CONFIG_HOME/aterm/config.json`
(default `~/.config/aterm/config.json`). ATerm uses only the dedicated `tmux -L aterm` server;
your default tmux server is never used or modified.

## Desktop entry

```sh
bin/install-desktop
```

Renders `packaging/aterm.desktop.in` with this checkout's path, installs it under
`$XDG_DATA_HOME/applications` (default `~/.local/share/applications`), validates it with
`desktop-file-validate`, and refreshes the desktop database.

The entry is installed as `io.github.aterm.Aterm.desktop` — Wayland resolves a window to a
desktop entry by application id, so the filename must be the app id, not `aterm`. The same run
copies the packaged icons from `packaging/icons/` into the user's `hicolor` theme (16–512 px) and
refreshes its cache, so the dock, taskbar and window switcher show the ATerm mark. The running
window applies the 512 px master itself, which covers checkout-only runs where nothing is
installed.

## Editing files

A text viewer is editable: type, then press **Ctrl+S** or the **Save** button. Saves are
atomic, preserve the file's permission bits, and do not write when nothing changed. An edited
tab shows `●` in its label; closing it, removing its project, or quitting asks Save / Discard /
Cancel. If the file changes on disk while you have unsaved edits, the viewer keeps your edits
and saving then asks whether to overwrite, reload from disk, or cancel. Files that did not
decode as UTF-8 stay read-only. **Ctrl+Shift+S** saves to another path and the tab follows it.
**Ctrl+Z** undoes and **Ctrl+Shift+Z** (or **Ctrl+Y**) redoes; the undo history keeps the last
100 pauses in typing, and undo can move the buffer back to, but never past, the text last saved.
A file that is read-only, or that has more than one hard link (where an atomic replace would
detach the other name), is refused with an explanation instead of being overwritten; Save As is
the way out.

This capability is an owner-approved extension (`specs/003-file-editing/`) and amended
constitution principle IV to v2.0.0.

## File tab menu

Right-click a file tab's name for actions on that file:

- **Copy** — file name, project-relative path, absolute path, directory path, or a `file://`
  URI; plus **Copy All Text** for the whole buffer including unsaved edits.
- **Save**, **Save As…**, **Reload from Disk**, and **Discard Changes and Reload** (confirmed
  first) — the same code paths as Ctrl+S and the conflict dialog.
- **Reveal in File Manager**, **Open in External Editor** (disabled while the tab has unsaved
  edits, so the two copies cannot race), **Open Terminal Here** (a new terminal whose shell
  starts in the file's directory).
- **File Info…** — both paths, size, modification time, permissions, whether the tab is
  editable and whether the path is a symlink.
- **Show Line Numbers** — a gutter that follows the buffer and the scroll offset.
- **Close Tab**, **Close Other File Tabs** (never touches terminals; stops on Cancel).

Paths are always taken from the tab's live path, so they stay correct after Save As.

## Grid view of a group

Each group row in the navigator carries a small grid icon. Clicking it tiles every terminal of
that group's projects across the workspace — 4 terminals become 2×2, 6 become 3×2 — choosing the
split that keeps cells largest for the current window, and reflowing on resize or when a terminal
is opened or closed. The cells hold the live terminals, so processes, output and scrollback are
untouched: nothing is created, reattached or killed. **Back to tabs**, or selecting any project,
restores the normal tab view (`specs/005-terminal-grid/`).

## Terminal keys and tmux

Each terminal is a tmux session on a private server that ATerm owns; the app applies its own
options there (`escape-time 10` so Escape reaches the program immediately, `status off`, and
`history-limit 10000`). **Ctrl+B is the tmux prefix.** Pressing it is eaten by tmux, so a program
inside the terminal never sees that keystroke — the app does not currently offer a way to change
it.

Mouse mode is deliberately off: with it on, tmux takes the drag and Ctrl+C would stop copying a
selection and start interrupting the program. To read output that has scrolled away, use the
prefix: **Ctrl+B then `[`** enters copy-mode, where the arrow keys/PgUp move, `q` returns, and
**Ctrl+B then `]`** pastes tmux's buffer. Wheel scrolling is not wired to the session history yet.

## Groups

Right-click a group for **Rename Group**, **Delete Group**, **Add Project Here** and reordering.
**Delete Group** removes only an empty group: a group that still holds projects is refused, so
the action can never take a project or a session with it (`specs/004-group-deletion/`).

## Window geometry

ATerm remembers the main window's size, position and maximized state in
`$XDG_CONFIG_HOME/aterm/window.json`, written atomically a moment after you stop resizing or
dragging. A restored geometry is clamped to the current screen so a window from a larger monitor
cannot open off-screen. Wayland compositors place windows themselves, so there the position is
remembered but only applied on X11; size and maximized state work everywhere.

## Menu bar

**File** holds the session actions and the two ways out:

- **Save Layout As…**, **Load Layout ▸**, **Delete Layout…** — the named layouts, formerly the
  *Sets* toolbar button.
- **Quit (sessions keep running)** — closes the window; tmux sessions and everything in them
  survive, and the next launch reattaches.
- **Quit and Close All Sessions…** — ends every ATerm session, removes those terminal entries,
  and quits. It confirms first, naming each session and the processes it would end, and it kills
  sessions one by one — never the tmux server.

**Help ▸ About ATerm** shows the version, the project link and the licence holder.

## Saved layouts

The **Sets** button in the navigator toolbar saves and restores named layouts:

- **Save Current Layout…** stores the current groups, projects, terminal names, identities and order.
- **Load: name** replaces the current hierarchy with that layout.
- **Delete Layout** removes only the saved file.

Sets are metadata only, stored as individual JSON files under
`$XDG_CONFIG_HOME/aterm/sets/`. Loading resets the open tabs (detaching VTE clients only) and
leaves tmux sessions and project files untouched. Terminals whose session has ended are shown as
ended and are **never recreated**; live sessions are reattached to the same process. Saving a
name that already exists overwrites that set after confirmation.

## Recovering your configuration

ATerm 0.2.0 writes `"version": 2` into `config.json`. **v0.1.0 cannot read that file**: its loader
accepts only a root with `groups`, so it reports "Cannot read configuration" and leaves the file
alone — your data is not lost, but that build cannot start until the file is restored.

The first time a version-less configuration is rewritten, ATerm copies it to **`config.json.pre-v2`**
beside the original, once, and never touches it again. To roll back to v0.1.0:

1. Quit ATerm.
2. Copy `config.json.pre-v2` over `config.json` (same directory as before: `~/.config/aterm/`).
3. Start v0.1.0.

`config.json.bak` is **not** a downgrade route: it is the rolling previous save, so the next save
replaces it.

If your profile was already rewritten by 0.2.0 before this copy existed, no `config.json.pre-v2`
will appear; make one by removing the root `"version"` key from a copy of `config.json`:

```sh
python3 - <<'EOF'
import json, pathlib
p = pathlib.Path.home() / ".config/aterm/config.json"
data = json.loads(p.read_text())
data.pop("version", None)
(p.parent / "config.json.pre-v2").write_text(json.dumps(data))
EOF
```

Both routes are covered by tests (`tests/unit/test_config.py`), including that the result passes
v0.1.0's strict loader.

## If the tmux server is lost

The dedicated server (`tmux -L aterm`) holds every session. If it dies — a reboot, `tmux
kill-server`, an out-of-memory kill — the shells and the agents running in them are gone with it.
There is nothing to kill, and nothing to restore.

What ATerm does on the next start: it finds no server, so every configured terminal is shown as
**Ended**, with "Session ended. It was not recovered." It does not create a replacement session and
does not run the command the old one was running; a shell that comes back is a *new* shell, and
claiming otherwise would be a lie about your agent's state. The terminal entries stay in the
configuration until you close them, so nothing disappears from the layout on its own.

What you can do: close the ended tabs, then open fresh terminals in the projects that need them.
Project files, the layout and the configuration are untouched by a server loss.

## Security model

Everything here runs as **you**, on your machine, with your privileges — the model is "the same
user's processes", not "a sandbox".

- **The tmux server is a local Unix socket** in `TMUX_TMPDIR` (by default under `/tmp`). Any process
  running as your user can list and attach to its sessions, and can send keys to them. Session
  names are identity, not a permission: they stop ATerm from targeting the wrong session, and they
  are not a boundary against another program of yours.
- **Sessions inherit your environment.** A terminal started by ATerm runs with the environment ATerm
  had, so it sees the same variables — including anything you exported for one purpose and forgot.
- **ATerm never executes project content.** It starts tmux and your shell; folder names, file names
  and file contents are never passed to a shell or expanded as tmux formats (`#` is escaped at the
  argv boundary for exactly that reason).
- **Project files are written only by an explicit save** from an open viewer, atomically, with the
  permission bits preserved. Nothing else in a project is written by ATerm.
- **No network, no daemon, no database.** ATerm opens no sockets other than the local tmux one and
  starts no service. Clipboard and desktop integration go through the session's own services.
- **A layout is metadata.** Loading one never starts, stops or restarts a session; a live terminal a
  layout omits keeps running and is named in the dialog before the load happens.

## Adding a git worktree as a project

A `git worktree` is an ordinary directory, so ATerm does not need to know about git: add it as a
project like any other directory, and its terminals open there.

```sh
git worktree add ../aterm-fix-branch fix/branch
```

then **Add Project**, choose `../aterm-fix-branch`, and open terminals in it. Two cautions, both
learned the hard way in this repository:

- **Two agents, two worktrees, one repository.** Work in a worktree rather than the shared checkout
  when something else may be editing it; worktrees of the same repository share the object store,
  so branches stay consistent while working files do not collide.
- **A worktree can vanish.** If it is removed with `git worktree remove` while ATerm has terminals
  open there, those shells keep running in a deleted directory; ATerm will show the project as
  missing on the next start. Close the terminals first.

This recipe is **pending owner review**; it is listed here as the plan requires rather than presented
as approved guidance.

## Tests

```sh
python3 -m pytest -q
```

Current result on this machine, on the live display: **464 passed, 0 skipped**. The viewer-monitor
tests once failed with `inotify_add_watch` returning `ENOSPC` when another application had used up
the per-user watch quota; if they fail again, check the quota (`fs.inotify.max_user_watches` against
the usage in `/proc/*/fdinfo`) before assuming a code fault.

With no display at all (`DISPLAY=` unset) the run does not complete here: it segfaults in
`tests/unit/test_creation_live.py` and takes the session with it (reported, not yet fixed). CI does
not exercise that path — it runs the suite under Xvfb, which is why its no-skip rule is about a
broken display rather than about a missing one.

Destructive manual testing should use private directories **and its own session bus**:

```sh
export XDG_CONFIG_HOME=$(mktemp -d)
export TMUX_TMPDIR=$(mktemp -d)
dbus-run-session -- bin/aterm
# cleanup, with the same TMUX_TMPDIR still set:
tmux -L aterm kill-server
```

`dbus-run-session` is not decoration. ATerm is a `GtkApplication` with the fixed id
`io.github.aterm.Aterm`, so a run without a bus of its own either registers on your desktop's bus
and is taken for a second instance of the app you already have open — your existing window comes
forward and the isolated run never starts — or, with no reachable bus at all, waits on
`GApplication` activation and never opens a window. A private bus gives the run its own instance.

## Layout

```text
aterm/          Python package (model, config, tmux, terminal, navigator, workspace, files, viewer, app)
bin/aterm       launcher for the system interpreter
packaging/      desktop-entry template
tests/unit/     display-free and GTK unit tests
tests/acceptance/  manual acceptance checklist and recorded results
specs/001-aterm-mvp/  specification, plan, research, data model, contracts, tasks
docs/           authoritative specification and verification report
```

## Acceptance

`tests/acceptance/results.md` records what was verified and what was not. Clipboard rows D1–D7
and persistence rows C6/C7 passed on X11/Xvfb with XTEST-injected input; the real TUI resize (B5)
passed, and both Codex and Claude Code ran interactively in a terminal. F3 usability and
physical Wayland clipboard input remain outstanding. The unit suite and
component/integration checks do not substitute for those.

## Known limitations

- Terminal-tab rename is available by double-clicking the tab label; the session identity never
  changes.
- File viewers reject NUL-containing or invalid UTF-8 files; arbitrary binary detection is a
  heuristic.
- A symlinked opened file monitors the resolved target's directory.
- Real clipboard transfer to another application requires a focused desktop session and remains
  a manual acceptance step.
- On Wayland the window **position** is not restored (compositors place windows); size and
  maximized state are. Position works on X11.

## Licence

ATerm is **source-available, not open source**. It is free to use for personal, non-commercial
purposes; all other rights belong to Essential AI Solutions LTD. Commercial use, use within an
organisation, and redistribution in any form (including publishing a fork or a packaged build)
require a separate written licence.

Read [`LICENSE`](LICENSE) for the exact terms. It is a custom licence, so GitHub will show it as
"Other" rather than naming a standard licence.
