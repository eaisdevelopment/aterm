# ATerm

![ATerm logo](packaging/icons/aterm-128.png)

**Your projects, terminals and files in one workspace.**

ATerm is a local Ubuntu desktop application for people who work in several project
folders at once. Group projects, keep a separate set of terminals for each one,
and browse and edit files beside the running work. Close the window and return
to the same terminal sessions while their tmux server remains running.

**Current release: [1.5.1](https://github.com/eaisdevelopment/aterm/releases/tag/v1.5.1).**
[User guide](docs/user-guide.md) · [Demo walkthrough](docs/demo/README.md) ·
[Support and recovery](docs/troubleshooting.md) · [Release notes](docs/releases/v1.5.1.md)

## What you can do

- **Keep work organised.** Group projects by client, product or task. Open terminals
  in the selected project's directory; find them with **Go to Terminal…** or
  **All Terminals**. Use a group grid to see several live terminals together.
- **Leave processes running.** **Quit (sessions keep running)** closes the GUI
  without ending its tmux sessions. Reopen on the same socket to reconnect.
- **Save different workspaces.** Named layouts switch the visible hierarchy.
  Terminals omitted from a layout stay running and can be recovered explicitly.
- **Work with project files.** Browse folders, edit UTF-8 text, find text, wrap
  lines and save with conflict handling. Copy paths or open a file's directory
  in a terminal or file manager.
- **Update when convenient.** A background startup check offers **Install update /
  Later**. Installation offers a separate **Restart now / Later** choice.

ATerm is a workspace around your existing shell and tools. It is not a sandbox,
a process supervisor that restarts jobs after reboot, or a provider account and
balance dashboard. See [scope and limitations](#known-limitations).

## Supervisor and resources

ATerm 1.4.0 adds the requested right sidebar:
**Supervisor**, an ordinary persistent terminal, above **Resources & Events**.
It distinguishes host memory pressure, ATerm, tmux and process workloads, with
project attribution and explicit unknown/stale states. Click **Start Supervisor**
to open its shell. See the [sidebar guide](docs/user-guide.md#supervisor-and-resources).
Provider balances and automatic resource-warning input remain deferred.

## Requirements

Ubuntu 24.04 with a graphical desktop, on X11 or native Wayland. Install the
system dependencies:

```sh
sudo apt install python3 python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91 tmux
```

ATerm uses the distribution Python, GTK 3 and VTE. No pip environment, account
or provider sign-in is needed. Other distributions may work but are not covered
by the Ubuntu release checks.

## Install and start

Download `aterm-1.5.1.tar.gz` and `SHA256SUMS` from the
[release](https://github.com/eaisdevelopment/aterm/releases/tag/v1.5.1). In the
download directory:

```sh
sha256sum --check --ignore-missing SHA256SUMS
tar -xzf aterm-1.5.1.tar.gz
cd aterm-1.5.1
./bin/install-desktop
```

Open **ATerm** from the desktop menu. Keep the extracted directory: the launcher
points to it. If an older window is open, first choose **File → Quit (sessions
keep running)**, then reopen. Confirm the version in **Help → About ATerm**.

From a Git checkout, fetch the release tags and pin the desktop launcher:

```sh
git fetch --tags
./bin/install-desktop --tag v1.5.1
```

This creates a separate export under `$XDG_DATA_HOME/aterm/v1.5.1`, normally
`~/.local/share/aterm/v1.5.1`. Later edits in the checkout do not change that
pinned installation. See [updates and rollback](docs/user-guide.md#update-aterm).

For a system installation, download `aterm_1.5.1_all.deb` and `SHA256SUMS` from
the same release, verify the checksum, then run
`sudo apt install ./aterm_1.5.1_all.deb`. A per-user desktop entry takes
precedence over the system entry; check **Help → About ATerm** after reopening.

## Try a five-minute workflow

1. **Add Group**, then **Add Project** and choose an existing folder.
2. Select the project and click **+ in …**. Check the project name on the button.
3. Run your usual shell command. Add a second project and switch between them.
4. Open a text file in **Files**. Edit and save it with **Ctrl+S**.
5. Choose **Quit (sessions keep running)**, reopen ATerm and reconnect.

You can demonstrate your normal ATerm workspace. The [optional demo kit](docs/demo/README.md)
provides two disposable projects if you prefer sample data, plus a timed
walkthrough and questions to expect from colleagues. It is not needed to update
or use the application.

## Run from source

No Python package installation is required. From the checkout:

```sh
/usr/bin/python3 -m aterm
```

From another directory, use the launcher's full path:

```sh
/path/to/aterm/bin/aterm
```

A bare `bin/aterm` is relative to your current directory. It does not identify a
checkout elsewhere. For a desktop entry that follows a development checkout,
run `./bin/install-desktop` there without a tag.

## Desktop entry

The installer writes `io.github.aterm.Aterm.desktop` under
`$XDG_DATA_HOME/applications`, normally `~/.local/share/applications`, and
installs the packaged icon sizes in your user icon theme. The filename matches
the GTK application ID for native Wayland. The window and About dialog load
the packaged artwork; restart the GUI after changing that artwork.

## Editing files

The [file workflow](docs/user-guide.md#browse-and-edit-files) includes **Save**,
**Save As…**, undo/redo, line numbers, find, go-to-line and line wrapping.
Unsaved edits require a Save / Discard / Cancel decision when leaving a file.
External changes do not silently replace an edited buffer. Some files are
read-only because of encoding, size, permissions or hard-link safety.

## File tab menu

Right-click a file tab for copy-path actions, **File Info…**, save/reload,
**Reveal in File Manager**, **Open in External Editor** or **Open Terminal Here**.
The external editor action is unavailable while that viewer has unsaved edits.
Paths follow the tab after **Save As…**. Closing file tabs does not close terminals.

## Grid view of a group

Click a group's grid icon to tile its live terminals. **Back to tabs** or
selecting a project returns to the normal workspace. Tiling changes the view;
it does not start replacement processes.

## Terminal keys and tmux

| Action | Shortcut or control |
| --- | --- |
| Find a terminal in the current layout | Ctrl+Shift+P |
| Copy selected terminal text | Ctrl+C |
| Interrupt the foreground program, with no selection | Ctrl+C |
| Paste into the terminal | Ctrl+V |
| Browse terminal history | Shift+Page Up / Shift+Page Down |
| Enter tmux copy mode | Ctrl+B, then `[` |
| Leave tmux copy mode | `q` |
| Save the current text file | Ctrl+S |
| Find text / go to line in the viewer | Ctrl+F / Ctrl+G |

Ctrl+B is the dedicated tmux server's prefix. A full-screen program that enables
mouse reporting receives ordinary wheel events on its live screen. See the
[user guide](docs/user-guide.md) for focus and clipboard behaviour.

## Groups

Groups organise projects. Select a project, not a group heading, before opening
a terminal. The Projects heading selects alphabetical or manual order; manual
mode enables within-group moves and drag ordering. Group grid view is a
separate way to see that group's existing terminals.

## Window geometry

Window size and maximised state are remembered. Position restoration depends on
the display server: X11 supports it; Wayland leaves placement to the compositor.

## Menu bar

**File** covers projects, groups, layouts and quit choices. **View** covers
terminal navigation, recovery, grids and existing activity/mark views.
**Help** contains **Check for Updates…** and **About ATerm**. The
[user guide](docs/user-guide.md) explains the individual workflows.

## Saved layouts

A layout saves the visible groups, projects and terminal associations. Loading
one changes what is visible; it does not stop omitted live sessions. Use
**View → Recover Terminals** to bring an owned session into the current layout.
Deleting a layout removes its snapshot, not its project directories.

**File → Save Session As…** exports workspace metadata to a file you choose.
**File → Load Session…** loads such a file after confirmation and any unsaved-file
decisions. The chooser starts in Home and remembers your chosen folder for this
window. Saves show their full location and ask before replacing a readable
session file. These files contain project/terminal identities and open-file
references; they do not contain file contents, terminal output or running
process memory. Loading reconnects surviving sessions; it never restarts ended
ones. Omitted owned terminals remain available in **Recover Terminals**.

ATerm also keeps the latest thirty distinct automatic workspace backups beside
the profile, in its `recovery` folder. On startup, **Restore Latest** recovers the
last completed backup, while **Start Fresh** opens an empty workspace and keeps
tracking changes. If the saved configuration differs from its last backup,
**Keep Saved Workspace** preserves the current configuration. Running sessions
continue in each case.

## Recovering your configuration

ATerm stores its profile under `$XDG_CONFIG_HOME/aterm`, normally
`~/.config/aterm`. Configuration writes replace files atomically. Automatic
backups and the recovery dialog help with a damaged profile. Before an upgrade,
copy the whole profile, including saved layouts and workspace state.

### Recovering a damaged config.json

Review the backup's date, schema and contents in **Restore Configuration**.
The unreadable original is preserved before restoration. See
[guided recovery](docs/troubleshooting.md#recover-a-damaged-configuration).

### Recovering by hand

Use the [recovery procedure](docs/troubleshooting.md#protect-a-profile-before-upgrading)
and [compatibility table](docs/stability.md#upgrade-and-rollback) to select a
backup for the intended release. Keep the current bytes before replacing them.
A backup of a profile is not a backup of a running process.

## If the tmux server is lost

Terminal processes survive GUI closure while their server and panes stay alive.
They do not survive a host reboot, server exit or an explicit session close.
An ended session is shown as **Ended**; ATerm does not pretend it restarted the
same process. If tmux cannot be reached, **Unknown** and **Retry** preserve that
uncertainty. A different `TMUX_TMPDIR` can also expose a different server;
[check the socket environment](docs/troubleshooting.md#a-terminal-disappeared-or-cannot-reconnect).

## Security model

- The application and terminals run with your permissions. ATerm is not a sandbox.
- ATerm addresses its dedicated `tmux -L aterm` server, leaving the default server
  and your usual tmux configuration alone. Explicit session closures use exact
  session names; closing the GUI does not kill the server.
- Browsing and removing projects do not delete project directories. Editing
  writes files only through the viewer's explicit save workflow.
- Startup update checks contact the public GitHub release API. Only an explicit
  install downloads verified code and switches the per-user launcher. No project,
  terminal or credential data are sent. `ATERM_DISABLE_UPDATE_CHECK=1` disables
  automatic checks. [Update details](docs/product/startup-updates.md).
- The optional local Supervisor telemetry service is installed separately. It
  supplies bounded read-only metadata through a private Unix socket; normal
  ATerm use does not depend on it. [Service documentation](docs/telemetry-extraction.md).

## Adding a git worktree as a project

Add an existing worktree directory as an ordinary project. ATerm does not create,
merge or remove Git worktrees. Choose distinct project names when directory names
coincide. Removing the project from ATerm does not remove its directory.

## Tests

The [1.5.1 release evidence](https://github.com/eaisdevelopment/aterm/releases/tag/v1.5.1)
includes full X11/native Wayland suites, launch/schema compatibility, seven
invariant mutations, native clipboard regressions and installed-package
upgrade/rollback receipts. The composite records 178 mechanically supported
rows and 18 explicitly unperformed human/authenticated-agent rows. Publication
uses the attached owner decision; automation is not a physical usability study.

Developers use the system interpreter and pytest. Substantial local runs must use
[bounded test execution](scripts/ops/test-guard.md), private configuration, tmux,
D-Bus and displays. Use the isolated demo kit for a presentation; do not run
release or destructive tests in an operator's terminal session.

## Layout

`aterm/` contains the application; `bin/` has launchers and the desktop installer;
`packaging/` holds identity assets and service templates. `docs/` holds user and
product documentation, `specs/` the detailed contracts, and `tests/` the unit and
acceptance evidence. See [repository guidance](AGENTS.md) for development.

## Acceptance

Automated display checks, native input injection, manual observations and known
gaps are recorded separately in each release's acceptance assets. Read the
[release checklist](docs/release-checklist.md) and attached report before treating
a test result as evidence for a particular workflow. The
[demo brief](docs/demo/brief.md) lists the claims appropriate for a presentation.

## Known limitations

- Ubuntu 24.04 is the verified desktop target. No Windows or macOS release is provided.
- Session continuity requires the same live tmux server and socket; it is not reboot recovery.
- ATerm is not a full IDE, remote fleet manager or automatic agent orchestrator.
- Provider accounts, quotas/balances, billing and related dashboards are deferred.
- Cross-project file copies refuse collisions, symbolic links and special files;
  they do not merge directories or overwrite destinations. Copy-path actions
  remain separate from file-content copying and the terminal clipboard.
- Binary or invalid UTF-8 files and some unsafe save targets are read-only.
- Wayland compositors control window placement. Clipboard behaviour depends on
  the real focused desktop; release evidence names the tested input mechanism.

## Licence

ATerm is **source-available, not open source**. Personal, non-commercial use is
permitted under [the licence](LICENSE). Organisational or commercial use and
redistribution require separate written permission from Essential AI Solutions LTD.
