# Quickstart: run and validate the ATerm MVP

**Purpose**: prove the feature end-to-end on a real Ubuntu desktop. This is a run/validation
guide, not an implementation guide. Acceptance IDs refer to specification §10 (tables A–F).

## Prerequisites (verified on this machine)

| Component | Verified | Ubuntu package |
|---|---|---|
| Python | 3.12.3 | `python3` |
| PyGObject | 3.48.2 | `python3-gi` |
| GTK 3 | 3.24 | `gir1.2-gtk-3.0` |
| VTE for GTK 3 | 2.91 (VTE 0.76) | `gir1.2-vte-2.91` |
| tmux | 3.4 | `tmux` |

Check them:

```sh
python3 - <<'PY'
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gtk, Vte, GLib
print("GTK", Gtk.get_major_version(), Gtk.get_minor_version(), Gtk.get_micro_version())
print("VTE", Vte.get_major_version(), Vte.get_minor_version(), Vte.get_micro_version())
print("GLib", GLib.MAJOR_VERSION, GLib.MINOR_VERSION, GLib.MICRO_VERSION)
PY
tmux -V
```

## Run

Once the implementation exists (see `plan.md` for the layout). The package is flat at the
repository root and uses the system interpreter — no pip install or venv (PEP 668 blocks them
and `python3.12-venv` is absent):

```sh
# development, from the repository root
python3 -m aterm

# or the desktop launcher, from any cwd
bin/aterm
```

- Configuration lives at `$XDG_CONFIG_HOME/aterm/config.json`
  (default `~/.config/aterm/config.json`). Delete it only when testing first-launch behaviour.
- ATerm uses tmux server `aterm` only. Your default tmux server is never touched (B7). On this
  machine tmux is a user-local wrapper (`~/.local/bin/tmux`), not the apt package.
- The session is Wayland by default (`WAYLAND_DISPLAY=wayland-0`, XWayland `DISPLAY=:0`). Report
  which backend each test actually used.

## Isolated test environment

Destructive checks (C7, F2, F4) must not touch your real configuration or tmux sessions. Give
the app private directories and a private tmux socket directory:

```sh
export XDG_CONFIG_HOME=$(mktemp -d)   # must be absolute; GLib caches it at first use
export TMUX_TMPDIR=$(mktemp -d)
python3 -m aterm
```

Set both **before** starting the process: `GLib.get_user_config_dir()` caches its value, and
tmux places the `aterm` socket under `$TMUX_TMPDIR/tmux-<uid>/`. Clean up afterwards, **with the
same `TMUX_TMPDIR` still set**, using `tmux -L aterm kill-server` (test-only; ATerm itself must
never do this), then remove the temporary directories. Without that variable the command would
address the real `aterm` server.

## Acceptance validation

Run each table from specification §10 against the integrated application. Record the evidence
(command, observed output, screenshot) and the environment.

**Automation limit**: Xvfb, xdotool, ydotool, wtype, wl-copy/wl-paste, xclip/xsel, dogtail and
pyatspi are not installed. Automated pytest coverage is limited to display-free logic; clipboard,
TUI input, and process survival must be exercised manually with real input. Do not report a
headless result as proof of these behaviours.

### A. Groups and projects

| ID | Do | Expect |
|---|---|---|
| A1 | Create two groups; add ≥2 existing directories to each | Correct hierarchy; nothing written inside project dirs |
| A2 | Move a project between groups; rename; reorder | Paths/terminal ids unchanged; navigator reflects changes |
| A3 | Close and reopen ATerm | Group membership, names, paths, order restored |
| A4 | Remove a project with no live terminals | Only ATerm entry removed; files intact |
| A5 | Select a project whose path is unavailable | Visible error; other projects/sessions keep working |

### B. Terminals and isolation

| ID | Do | Expect |
|---|---|---|
| B1 | 3 terminals × 3 projects | 9 sessions on `tmux -L aterm list-sessions` |
| B2 | `pwd` in each new terminal | Project root |
| B3 | Different commands / `cd` in one terminal | Others unaffected |
| B4 | Two Claude Code + one Codex in one project (if installed/authenticated) | All independently interactive; otherwise report as outstanding |
| B5 | Run a TUI; resize the pane | Redraw and dimensions correct |
| B6 | Switch tabs/projects during streaming output | No process stopped/restarted |
| B7 | Keep a default-server tmux session while using ATerm | ATerm never manages or kills it |

### C. Persistence and destructive actions

| ID | Do | Expect |
|---|---|---|
| C1 | Long-lived commands in 3 terminals; close the window; reopen | Same sessions and foreground PIDs; output continued |
| C2 | Kill only the GUI process; reopen | Server and sessions live; associations restored |
| C3 | Leave a program waiting for input; restart ATerm | Same process receives input; nothing relaunched |
| C4 | Close a tab; cancel confirmation | Session/processes untouched |
| C5 | Close again; confirm | Only that session ends |
| C6 | End a session externally; reopen | Shown ended/unavailable, never "recovered" |
| C7 | In isolation, terminate the `aterm` server; reopen | Metadata intact; no false recovery, no silent recreation |

For C1–C3, capture and compare session names and foreground process identities; a new shell
opening the same directory is not a pass.

### D. Clipboard and keyboard (real input only)

| ID | Do | Expect |
|---|---|---|
| D1 | Copy text externally; Ctrl+V in a terminal | Pasted, no added newline |
| D2 | Select output; Ctrl+C; paste externally | Correct text; foreground process not interrupted |
| D3 | Clear selection; Ctrl+C at a process handling it | Normal interrupt |
| D4 | Right-click inside the terminal | Working Copy/Paste menu on the system clipboard |
| D5 | Paste multiline/Unicode into a safe text-input program | Correct content, normal bracketed-paste semantics |
| D6 | Copy viewer→terminal and terminal→terminal | Clipboard transfer works across components/tabs |
| D7 | Ctrl+C/Ctrl+V in ordinary GTK fields | Normal behaviour, unaffected |
| D8 | Exercise the D-05 keys with a focused VTE and an ordinary GTK field on X11 and native Wayland | Claimed chords invoke only their approved action. Program keys reach the existing VTE and tmux routes. F10 reaches VTE with terminal focus and opens the menu with navigator focus. Report each program and the input mechanism. |

Do not use an unsafe multiline shell command as the paste target.

### E. Files and updates

| ID | Do | Expect |
|---|---|---|
| E1 | Expand dirs; open several files; switch tabs | Correct read-only content |
| E2 | Create a file from a terminal; re-expand its directory | New file appears without restart |
| E3 | Modify an open file from a terminal | Viewer updates automatically |
| E4 | Atomic replace of an open file | Viewer updates and keeps observing later changes |
| E5 | Close a viewer, then change the file | No monitor/viewer work remains |
| E6 | Open an inaccessible/deleted/binary file | Handled without affecting terminals |
| E7 | Add a project with a huge nested tree; expand nothing | No recursive scan/index/watcher |

### F. Configuration and usability

| ID | Do | Expect |
|---|---|---|
| F1 | Kill ATerm shortly after creating a session; restart | Live session remains associated with its project |
| F2 | Reopen with malformed config (isolated) | Visible failure; original file not overwritten |
| F3 | Work with several projects/terminals while browsing | Responsive; no blocking index work |
| F4 | Start with a missing dependency (isolated) | Actionable missing-dependency report |
| F4b | Launch from the desktop entry under `dbus-run-session` with tmux absent from `PATH` (isolated `XDG_CONFIG_HOME` and `TMUX_TMPDIR`) | One dialog naming tmux and its install command; the app does not open a terminal-less window as if all were well (STB-04) |

### Supplemental (approved behaviours beyond §10)

These verify the owner-approved choices and are not additions to the specification's A–F gates.

| # | Do | Expect |
|---|---|---|
| S1 | Press `Ctrl-b d` inside a terminal | Tab shows detached with a Reattach action; session stays alive; Reattach returns to the same foreground process |
| S2 | End a session externally; reopen ATerm | An ended tab is shown; closing it removes the association; no replacement shell is launched |
| S3 | In an isolated HOME whose `~/.tmux.conf` sets `destroy-unattached on`, create a terminal and detach | The session survives; `-f /dev/null` prevents config-driven destruction |

## Verification report

Produce an English report that states:

1. Environment: Ubuntu version, Python/GTK/VTE/tmux versions, **display server tested**
   (X11 or Wayland).
2. Each acceptance ID with result and the evidence observed.
3. Tests not performed, and why.
4. Verified behaviour vs assumptions — never claim an untested environment.
5. For C1–C3, the session names and foreground process identities compared.
6. Measured resource use if actually measured; no invented numeric budgets.

Report unverified external-agent cases (B4) explicitly rather than claiming compatibility.
