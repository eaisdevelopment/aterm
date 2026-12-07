# ATerm

ATerm is a local Ubuntu desktop application for organising terminal work by project. It runs
independent terminals in existing project directories, keeps them alive in a dedicated tmux
server when the GUI closes, and browses and edits project files with automatic reload.

**Version:** 1.3.1. See the [release notes](docs/releases/v1.3.1.md) and
[changelog](CHANGELOG.md).

[User guide](docs/user-guide.md) · [Support and recovery](docs/troubleshooting.md) ·
[Compatibility contract](docs/stability.md) · [Release checklist](docs/release-checklist.md)

## Requirements

Ubuntu 24.04 (or a comparable desktop) with:

```sh
sudo apt install python3 python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91 tmux
```

`bin/setup --dev` installs the same packages plus test tooling, and **needs `sudo`**: it calls
`apt-get install`, which cannot run unprivileged. If those five packages are already present,
nothing has to be installed and the recipe works as written without running it.

Verified versions: Python 3.12.3, PyGObject 3.48.2, GTK 3.24.41, VTE 0.76.0, GLib 2.80.0,
tmux 3.4.

## Run

There is no build or install step. ATerm uses the system interpreter, because PEP 668 blocks
pip installs and `python3.12-venv` is absent on the target machine.

```sh
# from the repository root
python3 -m aterm

# or from any directory, by path - "bin/aterm" alone is a relative path and
# exits 127 anywhere but the checkout (reported by acodex on DOC-01)
/path/to/aterm/bin/aterm
```

Configuration is written atomically to `$XDG_CONFIG_HOME/aterm/config.json`
(default `~/.config/aterm/config.json`). ATerm uses only the dedicated `tmux -L aterm` server;
your default tmux server is never used or modified.

## Desktop entry

From an extracted source archive, run `./bin/install-desktop`. It points the
desktop entry at that export; keep the export in place. This mode needs no Git
checkout. See the release notes for the optional telemetry service and rollback
to the retained 1.2.0 export.

From a Git checkout, choose an existing local release tag to pin the app menu
to that release. Run `git fetch --tags` in an existing checkout to get new tags.

```sh
bin/install-desktop --tag v1.3.1
```

The installer exports the tagged files under `$XDG_DATA_HOME/aterm/v1.3.1`
(default `~/.local/share/aterm/v1.3.1`). Edits in the development checkout
do not affect this launcher. To switch to a different release, run the command
again with its tag. Use **Quit (sessions keep running)** before starting the
selected release if ATerm is already open.

For a launcher that follows the development checkout, run `bin/install-desktop`.
**Help → About ATerm** shows the release version in a tagged export and the
Git revision description when launched from the checkout. Both install modes
write the desktop entry to `$XDG_DATA_HOME/applications`
(default `~/.local/share/applications`) and refresh the desktop database.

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

The server's environment is frozen when it first starts: it inherits the variables of the
process that created it, and later changes in ATerm's own environment do not reach it. ATerm
no longer exports `PYTHONPATH`, so a project's shell sees the value the caller had - its own
or none - and never the application's modules.

Mouse mode is deliberately off: with it on, tmux takes the drag and Ctrl+C would stop copying a
selection and start interrupting the program. To read output that has scrolled away, use the
prefix: **Ctrl+B then `[`** enters copy-mode, where the arrow keys/PgUp move, `q` returns, and
**Ctrl+B then `]`** pastes tmux's buffer.

Right-click a connected terminal tab and choose **Find in Terminal History…**
to search its tmux scrollback for literal text. Enter or **Next** looks for an
older match. **Previous** looks forward. Choose **Return to Live** when finished.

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

- **Save Layout As…**, **Load Layout ▸**, **Delete Layout…** manage named layouts.
- **Quit (sessions keep running)** — closes the window; tmux sessions and everything in them
  survive, and the next launch reattaches.
- **Quit and Close All Sessions…** confirms which sessions in the current layout it will end.
  It lists each target and its processes. ATerm ends those sessions individually, removes
  the corresponding entries, and quits.

**View ▸ All Terminals** lists the current layout's terminals by group and
project with their status. Select a row and press Enter or click
**Open Terminal** to focus the existing tab. Escape or **Back to Workspace**
returns to the previous view. **Recover Terminals…** appears when the layout
has retained terminal records outside it.

**Help ▸ About ATerm** shows the version, the project link and the licence holder.

## Saved layouts

Use the **File** menu to save, load or delete a named layout. **Save Layout As…** stores
groups, projects, terminal names, identities and order. Choose the layout by name from
**Load Layout** to replace the current hierarchy, or from **Delete Layout…** to remove
its saved file.

Named layouts store metadata as individual JSON files under
`$XDG_CONFIG_HOME/aterm/sets/`. Loading resets the open tabs (detaching VTE clients only) and
leaves tmux sessions and project files untouched. Terminals whose session has ended are shown as
ended and are **never recreated**; live sessions are reattached to the same process. Saving a
name that already exists overwrites that set after confirmation.

## Recovering your configuration

The activity dashboard uses configuration version 3. Before the first write of
that version, ATerm preserves an existing version 2 file as
`config.json.pre-v3` in the same directory. To return to 0.2.2, quit ATerm,
save a copy of the current `config.json`, restore `config.json.pre-v3` as
`config.json`, then start 0.2.2. The restored file contains the layout and
terminal identities from before the upgrade. This process leaves tmux sessions
running. For a profile upgraded directly from an unversioned file, the
corresponding copy is `config.json.pre-v2`.

ATerm 0.2.0 writes `"version": 2` into `config.json`. **v0.1.0 cannot read that file**: its loader
accepts only a root with `groups`, so it reports "Cannot read configuration" and leaves the file
alone — your data is not lost, but that build cannot start until the file is restored.

The first time a version-less configuration is rewritten, ATerm copies it to **`config.json.pre-v2`**
beside the original, once, and never touches it again. To roll back to v0.1.0:

1. Quit ATerm.
2. Copy `config.json.pre-v2` over `config.json` (same directory as before: `~/.config/aterm/`).
3. Start v0.1.0.

`config.json.bak` is **not** a downgrade route: it is the rolling previous save, so the next save
replaces it. It *is* a recovery route when the current file is damaged, with one caveat: it holds
whatever the configuration looked like **before the most recent successful save**, so any change
you made after that save is not in it. It is best-effort, not a backup schedule.

### Recovering a damaged config.json

When the **Cannot read configuration** dialog offers a validated copy, check
its path, modification time, schema version and record counts. Select the
copy you want and click **Restore Configuration**. ATerm keeps the original
bytes in a separate `config.json.unreadable-…` file beside the configuration.
If either file changes after preview, review the refreshed choices and confirm
again. After a restore, ATerm opens the selected layout and reconnects to its
existing sessions on the same tmux server.

### Recovering by hand

Use manual recovery if ATerm cannot offer guided restore. Check file
permissions if the configuration cannot be read.

1. Quit ATerm. Do not delete anything yet.
2. Keep a copy of the damaged file, so the failure can be inspected later:
   `cp ~/.config/aterm/config.json ~/.config/aterm/config.json.damaged`
3. Restore one of the readable copies listed in the startup dialog. For the rolling backup at the
   default path, use `cp ~/.config/aterm/config.json.bak ~/.config/aterm/config.json`.
4. Start ATerm again. It opens the previous layout; terminals whose sessions are gone show Ended,
   and project directories and files were never touched.

The dialog lists each readable copy with its schema version and record counts.
If the rolling backup is unavailable, a `config.json.pre-vN` copy can restore
the layout from before a schema upgrade. If no copy is readable, keep the
damaged file aside and start from an empty layout.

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

The server (`tmux -L aterm`) is killed by a reboot, a `tmux kill-server`, or the
server's own crash. What happens next is deliberate and worth stating plainly,
because every other terminal app behaves differently:

- **Nothing is relaunched.** ATerm never starts a replacement shell or agent on
  your behalf. On the next launch every configured terminal is checked, finds no
  session, and is shown as **Ended** with "Session ended. It was not recovered."
- **Nothing else is lost.** The project list, the saved layouts and your files
  are untouched; those terminals keep their names, so they are where you left
  them, ready to be replaced by a fresh one.
- **A terminal that ended is not "recovered" by clicking it.** Its tab offers
  Close; the session it described does not exist any more. Open a new terminal in
  the project instead, and the layout you have still describes the shape you had.

If the server is lost *while* ATerm runs, the affected tabs move to Ended with
**"Attachment client exited (exit 1). The session has ended."** — that is what the running window
prints when its attach client dies with the server, not "Session ended. It was not recovered.",
which is what the same terminal shows on the *next* launch, when there is no session to find.
Measured on 2026-12-01 by killing `tmux -L aterm` under a running ATerm on a private `TMUX_TMPDIR`:
discovery then reports no server and no error, and the state check classifies each terminal as
ended. Nothing is relaunched, and the rest of the window keeps working. That classification is
pinned by `tests/unit/test_server_loss.py`, which also keeps it apart from the case where the
server is *unreachable*: discovery reports an error there, and the tab is Unknown with Retry
rather than Ended, because an unreachable server proves nothing about the session.

The creation path asks a different question and answers it differently: if `new-session` times
out and the exact `has-session` probe cannot reach the server either, the terminal is kept as
Unknown with Retry (STB-07), not shown as ended. An uncertain creation is not evidence that a
session died.

## Security model

ATerm runs everything as you, in your session:

- **One tmux server, yours.** Every call addresses `tmux -L aterm` with
  `-f /dev/null`. ATerm never reads your `~/.tmux.conf`, never addresses your
  default tmux server, and never runs `kill-server`.
- **It only kills what it created.** Sessions are named from stable internal IDs
  and addressed exactly (`-t =name`), so a kill cannot reach a session whose name
  merely starts with the same characters. A session on the dedicated server that
  ATerm has no record of is treated as someone else's: it is not attached,
  renamed, or killed.
- **Shells run as you, with your environment.** A terminal is a normal login of
  your shell in a project directory. Whatever an agent does inside it — including
  running commands — happens with your privileges; ATerm is not a sandbox and does
  not claim to be one.
- **Project content is trusted input.** File names, file contents and terminal
  output are displayed, not executed. The one place a name could have become a
  command was tmux's format expansion in `-c`; it is escaped, and a folder named
  `#(…)` is tested to open as an ordinary directory.
- **Updates are explicit.** Startup checks GitHub for a newer stable ATerm
  release in the background; offline startup stays usable. A banner offers
  **Install update** or **Later**, and Help has **Check for Updates…**. Downloads
  are verified before a per-user launcher switch; restart is a separate choice
  and keeps terminal sessions running. No project, terminal or credential data
  is sent. Set `ATERM_DISABLE_UPDATE_CHECK=1` to disable automatic checks.
  See [startup updates](docs/product/startup-updates.md). The optional local
  telemetry service has its own separate installation and read-only Unix API.

## Adding a git worktree as a project

*(Pending the owner's approval; the recipe below is the proposal.)*

A worktree is an ordinary directory, so a project can point at it:

```sh
git -C ~/code/myapp worktree add ~/code/myapp-feature-a feature-a
```

Add `~/code/myapp-feature-a` as a project in the usual way. Two things to decide
deliberately, which is why this is a proposal rather than a documented feature:

- **Duplicates by path are allowed today.** Adding two projects that point at the
  same directory (a checkout and its worktree, or the same path twice) is not
  refused, and both appear in the navigator with the same display name. The plan
  item that fixes this is UX-13 (refuse a duplicate path and disambiguate
  same-name projects); until it lands, add the worktree under a name you can tell
  apart, or avoid both at once.
- **Removing the project never touches the directory**, so a worktree is not
  deleted by removing its project; `git worktree remove` remains your command.

## Tests

```sh
python3 -m pytest -q
```

Current result on this host: **453 passed, 0 failed**. The viewer-monitor tests can fail with
`inotify_add_watch` returning `ENOSPC` when another process has filled the per-user watch quota;
count the usage in `/proc/<pid>/fdinfo` before calling it a code failure, and raise
`fs.inotify.max_user_watches` (2,097,152 here) or close the process holding the watches.

There is deliberately no quoted headless count. An earlier line here claimed "149 passed,
114 skipped"; acodex could not reproduce it — the run died with exit 133 inside
`test_creation_live.py` — so the number was withdrawn rather than repeated. Use the CI job, which
runs the suite under Xvfb, as the reference for a display-less run.

Destructive manual testing should use private directories, and should run under
`dbus-run-session`. ATerm registers a `GtkApplication`, which needs a session bus to activate;
without one the process can stall before it builds a window, so "it did not start" is not a
finding about ATerm:

```sh
export XDG_CONFIG_HOME=$(mktemp -d)
export TMUX_TMPDIR=$(mktemp -d)
# run from the repository root, or give the launcher's absolute path
dbus-run-session -- bin/aterm
# cleanup, with the same TMUX_TMPDIR still set:
tmux -L aterm kill-server
```

Run once as written, that recipe writes about 3 KB to stderr — all of it from the session bus and
the services it activates (`dbus-daemon`, the portal, the a11y registry), none of it from ATerm. If
you want a quiet log, add the variables CI uses: `env NO_AT_BRIDGE=1 GTK_A11Y=none
GSETTINGS_BACKEND=memory`. A non-empty log is therefore not evidence that ATerm misbehaved; the
application's own rule is that it prints nothing.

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
