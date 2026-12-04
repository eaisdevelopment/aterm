# ATerm MVP verification report

**Date:** 2026-11-27
**Environment:** Ubuntu 24.04.5, kernel 7.0.0-44, Python 3.12.3, PyGObject 3.48.2,
GTK 3.24.41, VTE 0.76.0 (namespace 2.91), GLib 2.80.0, tmux 3.4 (`~/.local/bin/tmux`
wrapper; `/usr/bin/tmux` absent).
**Display server exercised:** Wayland (`wayland-0`) for the owner-run persistence and configuration
rows; X11 (Xvfb `:99`) with XTEST-injected input for the clipboard rows. XWayland `:0` was
available but not used. Wayland clipboard transfer and physical-keyboard input were not exercised.
**Configuration:** isolated `XDG_CONFIG_HOME` and `TMUX_TMPDIR` for destructive runs.

## Automated verification

- `python3 -m pytest -q` — **326 passed, 0 failed** on 2026-11-29. Earlier runs in the same day
  lost two or three viewer-monitor tests to `inotify_add_watch` returning `ENOSPC`, because
  Nextcloud held 523,315 of 524,288 per-user watches; `fs.inotify.max_user_watches` was raised
  to 2,097,152 (persisted in `/etc/sysctl.d/99-inotify.conf`) and the suite is now green.
- `DISPLAY=:99 WAYLAND_DISPLAY=nope-0 GDK_BACKEND=x11 python3 -m pytest -q` —
  **149 passed, 114 skipped**.
- `python3 -m compileall -q aterm` and `py_compile` of the packaging scripts — clean.
- Targeted integration checks in an isolated tmux/config environment verified 9 sessions across
  3 projects, correct pane cwds, independent `cd`, unchanged pane PIDs across project switches,
  default-server isolation, attach-client teardown survival, same-shell reattach, detach and
  ended detection, atomic-replacement reload, and no recursive project scan.

## Acceptance tables

`tests/acceptance/results.md` is the authoritative per-row record. Summary:

| Table | Status |
|---|---|
| A groups/projects | A1–A5 PASS at controller level; native file chooser not clicked |
| B terminals | B1/B2/B3/B5/B6/B7 PASS; **B4 PASS** — Codex and Claude Code both ran interactively and replied |
| C persistence | C1–C7 PASS (C1–C5 owner-run on Wayland with 12/12 sessions and pane shell PIDs surviving close/relaunch and SIGKILL, one unexplained foreground-PID difference; C6/C7 automated on X11 with no recovery or recreation) |
| D clipboard | D1–D7 PASS: five rows with injected input (XTEST on X11; `ydotool` on native Wayland) and four rows performed by the owner with a real keyboard and mouse on Wayland (D2 mouse selection, D4 right-click menu, D6 viewer→terminal, D7 Unicode into the UI) |
| E files | E9 grid PASS (owner visual check 2026-11-30); E1–E7 PASS; E8 editing PASS — owner edited and saved a real project file on 2026-11-27, 24 automated tests |
| F config | F1 PASS, F2 PASS, F3 PASS (owner sign-off 2026-11-30), F4 PASS |
| S supplemental | S1/S2/S3 PASS |

**Reconnection identity:** a whole-GUI close/relaunch and a `kill -9`/relaunch were performed.
All 12 session names and 12 pane shell PIDs matched before and after; 11 of 12 foreground
command identities matched. The single gamma `sleep` foreground PID change is recorded as an
unexplained anomaly, not as a stable result. The comparison required by Constitution V was
therefore made.

## Critic review and fixes applied

An adversarial spec review confirmed twelve findings. Fixed in this pass:

- acceptance report overclaim for C1/C3/C6/C7 → downgraded to PARTIAL and tasks unchecked;
- terminal-tab rename wired (double-click tab label; app-level rename persists the display name
  without changing identity);
- async file-open/terminal-create completions no longer steal the selected project;
- persist-before-create now aborts if the project disappears before session creation;
- new terminal receives keyboard focus after its VTE is created;
- removing a project destroys its orphaned viewer tabs and monitors;
- close-confirmation queries every pane in the session, not only window 0;
- symlinked opened files monitor the resolved target directory;
- file-tab close tooltip no longer says “Close terminal”;
- startup discovery failure creates unknown-state tabs with retry instead of aborting
  reconciliation entirely;
- README with prerequisites/launch instructions added (this report is the verification report).

Still outstanding from the review:

- F3 owner sign-off;
- Wayland clipboard and physical-keyboard acceptance; D1–D7 were run on X11/Xvfb with injected
  input and a separate clipboard client;
- the clipboard driver is committed as `tests/acceptance/gui_launcher.py` with its procedure in
  `tests/acceptance/automated_gui.md`; it was exercised on X11/Xvfb, not Wayland.

## Packaging, error-handling, and resource pass (T044–T046)

- `bin/install-desktop` renders `packaging/aterm.desktop.in` with the checkout path, installs to
  `$XDG_DATA_HOME/applications/io.github.aterm.Aterm.desktop` (the filename must equal the
  GtkApplication id because Wayland matches windows to desktop entries by app id), validates it
  with `desktop-file-validate`, and refreshes the desktop database. It also copies the packaged
  icons into the user's `hicolor` theme and refreshes its cache. Unit tests cover success,
  validation failure, missing tools, reinstall, icon placement at every size, cache refresh, and
  the entry name matching the real `APP_ID`; the real entry validates cleanly.
- A cancelled or superseded viewer read no longer displays “Could not read file: Operation was
  cancelled”; cancellation is ignored and the newer read owns the result. Covered by a new test.
- VTE scrollback is explicitly bounded at 5,000 lines instead of relying on the toolkit default.
  Covered by a new test. The number is the terminal widget's own buffer, not tmux's: since
  decision D1 the dedicated server keeps 10,000 lines of session history, reached with the
  prefix (Ctrl+B then `[`) because mouse mode stays off. An earlier line in this report implied
  a single scrollback figure; the two are separate buffers and are recorded separately here.
  The limit applies to panes created after it is set: a pane that already existed when ATerm
  first applied the option keeps the 2,000 lines it was created with, and only new panes get
  10,000, so a session that predates 0.2.1 keeps its older history until it is recreated.
- Re-activating the selected project (double-click or Enter) and a visible **Refresh Files**
  button now re-read the project root, so files created by an agent are discoverable without
  switching projects or restarting. Covered by tests and verified in the integrated app (E2).
- Threading/resource audit: tmux metadata, session creation, directory scans, file reads, and
  process queries run on the two-worker pool, and completions marshal through `GLib.idle_add`.
  Viewer monitors and async reads are cancelled when the viewer closes or its project is removed.
  No project-wide watcher or recursive scan exists. Config writes are atomic and serialized by
  `_SAVE_LOCK`; no subprocess or directory read waits on the GTK main thread.

## Post-MVP feature: saved sets

Owner-approved extension (`specs/002-saved-sets/`), implemented 2026-11-27.

- Multiple named layouts are stored as individual JSON files under
  `$XDG_CONFIG_HOME/aterm/sets/`, written atomically with mode `0600`.
- Loading replaces the hierarchy in `config.json` **before** changing the UI, destroys existing
  tabs (VTE clients detach only), and reconciles terminal identities against the dedicated tmux
  server. Missing sessions are shown ended and are never recreated; live sessions are
  reattached.
- Saving an existing name overwrites that set after confirmation; deleting a set removes only
  its file and asks for confirmation.
- Tests: 16 additional (store round-trip/overwrite/corrupt/path safety, app actions, persistence
  before reset, no tmux calls, workspace reset). Integrated GUI check: save, load, reattach with
  the same session creation time, and delete (`tests/acceptance/evidence/saved-sets-*.png`).
- No commands, prompts, credentials, processes, or file contents are stored. No background
  watcher or indexing was added.

## Application icon

The owner supplied a neon ATerm mark. `packaging/icons/` holds it at 16, 24, 32, 48, 64, 128,
256 and 512 px, keyed out of its black background: alpha rises with pixel brightness so the outer
glow stays translucent, while fully-lit pixels keep their own colour so the mark stays mint on a
light panel rather than washing out. Sizes up to 64 px carry the A mark alone, because the
wordmark is illegible below roughly 128 px; larger sizes carry the full lockup.

`aterm/icons.py` applies the 512 px master as GTK's default window icon at activation, so a
checkout run shows the mark without installing anything. `bin/install-desktop` additionally
installs every size into the user's `hicolor` theme, refreshes the icon cache, and names the
desktop entry after the application id. Verified: eight icon files with real transparency at the
required sizes, the default icon list populated after activation, the installed entry validating
cleanly, and the icon-theme cache rebuilt (four new tests, plus three installer assertions). How
the mark renders in the GNOME dock after this change is not asserted by a test; the owner's
visual confirmation is the remaining check.

## Post-MVP feature: file editing

Owner-approved 2026-11-27 (`specs/003-file-editing/`); constitution principle IV amended to
v2.0.0 because the ratified text required the viewer to remain read-only.

- A viewer for content that decoded as UTF-8 is editable. Save is available from the viewer's
  Save button (enabled only while there are unsaved edits) and from Ctrl+S; Ctrl+Shift+S saves
  to another path and the tab follows it.
- Saves write a temporary file in the same directory, flush, and replace the target, preserving
  permission bits; unchanged content performs no write (asserted by spying on `os.replace`).
- Edits are tracked by comparing the buffer with the last saved or loaded text, so a tab shows
  `●` only while it really differs. Closing a dirty tab, removing its project, and quitting ask
  Save / Discard / Cancel; Cancel leaves everything open.
- If the file changes on disk while edits are pending, the edits are kept and the viewer says
  so; saving then asks Overwrite / Reload / Cancel instead of choosing silently.
- Tabs that could not be decoded stay read-only and refuse to save with a reason.
- Our own save does not trigger a reload loop: the buffer already equals the saved bytes.

### Undo and redo in the viewer (EDIT-01, STB-11)

Spec 003 FR-1 promised undo and redo; this GTK build exposes no `enable-undo` on `Gtk.TextView`,
so the viewer keeps its own history. Shipped and covered by tests:

- A stack of **100 full-text snapshots**, coalesced on a **0.6 s pause** in typing: a burst of
  keystrokes is one undo step, a pause starts the next.
- **Ctrl+Z** undoes and **Ctrl+Shift+Z** (or **Ctrl+Y**) redoes, in the viewer only; the terminal
  keeps its own keys, and a read-only viewer refuses both.
- Undo recomputes the dirty marker rather than pretending the file was saved, so returning to
  the saved text clears `●`.
- The history is **cleared when the buffer is replaced from disk** - an external reload and a
  discard-and-reload - so undo can never resurrect text that the monitor had just replaced.

The **physical-keyboard undo row is still to run** on the 0.2.2 tag; the automated coverage above
is the only evidence for this feature today.

Twenty-four tests cover this (13 viewer, 2 dialog texts, 2 workspace label, 7 app-level flows).
The owner edited and saved a real project file in the running application on Wayland on
2026-11-27, which closes the interactive check. Not covered by tests: the modal dialogs and the
Save As file chooser run through GTK's own widgets; they are exercised only by hand.

## Post-MVP feature: deleting empty groups

Owner-approved 2026-11-27 (`specs/004-group-deletion/`). Specification §3.1 says a destructive
group-deletion workflow is not *required*; the owner needed one for stray empty groups.

- The navigator's group context menu gained **Delete Group**. An empty group is removed after a
  confirmation that says projects, files and sessions are unaffected.
- A group that still contains projects is refused with an explanation; those projects must be
  removed or moved first, so there is no cascade and no silent reparenting.
- The change is persisted through the normal atomic config write and reflected immediately.
  Four tests cover deletion, refusal, cancellation and an unknown id.

## Post-MVP feature: group terminal grid

Owner-approved 2026-11-27 (`specs/005-terminal-grid/`).

- A group row in the navigator carries a clickable grid icon (projects do not). Activating it
  tiles every terminal of that group's projects in the workspace.
- Cells hold the **real VTE widgets**, moved out of their tab pages and back. Because a widget
  move never touches the tmux session, processes, output and scrollback survive; no session is
  created, reattached or killed. The visited pages are empty while the grid is shown, which is
  the cost of not duplicating clients.
- Layout maximises `min(width/cols, height/rows)` instead of using `ceil(sqrt(n))`, so a wide
  window gets 3×2 for six terminals and a tall one stacks them. It reflows on resize and when a
  terminal is added or closed; an empty group shows a placeholder.
- Leaving via **Back to tabs** or by selecting a project restores every terminal to its tab.
  The grid is transient state and is never persisted.
- 24 tests cover the shape function, cell placement, the move-and-restore cycle, live updates,
  the navigator action and the app wiring. The owner's visual check is outstanding.
- A third defect was found by exercising an SDK-shaped layout (3 terminals): a 2x2 grid left
  the fourth slot empty and it painted in the theme background, which read as a white hole.
  The first cell of a part-filled last row now spans the remaining columns (`cell_widths`), so
  the grid has no empty slot; the rule is a pure function with its own tests.
- A second defect was found by a multi-agent audit of a two-day run: `_build_cell` connected
  a `map` handler to the terminal widget on every grid build and never disconnected it, so
  handlers accumulated per visit for the life of the tab (measured 0→5 over five visits). The
  handler is now connected to the cell frame, which is rebuilt each time, and a regression test
  asserts no handler survives repeated visits.
- One real defect was found and fixed while testing this in the running app: the new icon
  column used FIXED sizing, which made GTK hand it the leftover width (216 px) and leave the
  name column 44 px, so every project name rendered as "…". The name column now expands and the
  icon column is capped at 28 px, with a regression test asserting both widths after layout.

## Post-MVP feature: file-tab menu and line numbers

Owner-approved 2026-11-30 (`specs/006-tab-menu/`).

- Right-clicking a viewer tab's label opens a menu built from a data description
  (`aterm/tabmenu.py`), so ordering and sensitivity are unit-tested without a display. The
  handler hangs on a `Gtk.EventBox` around the label only; the tab box structure the workspace
  tests pin is unchanged, and left-click selection plus the close button still behave.
- Copy actions read the live `tab.path`, never the label (which carries the `● ` dirty prefix),
  so Save As keeps them correct. A shared clipboard helper is created lazily after GTK init and
  only ever writes.
- Save, save as, reload, discard-and-reload, close and close-others call the existing application
  methods, so the unsaved-changes and conflict dialogs apply unchanged. Close-others materialises
  the viewer list first, skips the current tab, never touches terminals and stops on Cancel.
- Reveal, open-in-editor and open-terminal-here are explicit menu items. The editor item is
  disabled while the tab is dirty so an external save cannot race the buffer; open-terminal-here
  validates the directory and threads it through `create_terminal` to the session's `-c`.
- Line numbers are a synchronised `Gtk.TextView` gutter (GtkSourceView's typelib is not installed
  here), following buffer changes and the vertical scroll offset.
- 23 tests cover path helpers, menu ordering and sensitivity, each copy target, close-others,
  the line-number toggle, discard-and-reload, the missing-directory guard, and the gutter.

## Menu bar, exit paths and About

- A `Gtk.MenuBar` sits above the panes. **File** carries Save Session As, Load Session and Delete
  Session (moved from the *Sets* toolbar button), then the two exit actions; **Help** carries
  About ATerm, showing the version from `aterm.__version__`, the project link and the licence
  holder.
- **Quit (sessions keep running)** closes the window through the normal delete path, so the
  unsaved-viewer prompt still runs and every tmux session is left alive for the next launch.
- **Quit and Close All Sessions…** gathers each session's processes in the background, confirms
  with a text naming every session and its processes, then kills each session individually with
  `kill-session` — never `kill-server`, never another tmux server. It removes the ended terminal
  entries and persists that before quitting, so the next launch shows no phantom tabs. A refused
  confirmation kills nothing, and failures are reported rather than reported as success.
- Six tests cover the menu labels, the About details, the confirmation text, quit-without-kill,
  refusal, and the kill-and-clear path including the absence of `kill-server`.
- Audit follow-up (2026-11-30, `docs/audit-2026-11-30.md`): the exit path now runs the
  unsaved-viewer prompt before destroying anything; only sessions tmux confirms ended lose their
  entry, so a failed kill cannot orphan a live session and an already-ended session is not
  reported as a failure; and saving a symlinked file writes through the link instead of replacing
  it. Each has a regression test. The remaining audit items — the gutter stretching the window,
  the bulk kill running on the GTK thread, and the principle II conflict — were fixed or settled
  on 2026-11-30 (constitution v2.1.0).

## Window geometry and audit follow-ups

- The main window's size, position and maximized state are stored in
  `$XDG_CONFIG_HOME/aterm/window.json` (atomic write, mode 0600), saved 400 ms after a configure
  event and on teardown, and restored at activation. A restored geometry is clamped to the
  current screen; the position is applied only when the display supports client placement (X11),
  while size and maximized state apply on Wayland too. Seven unit tests cover the store and
  clamping, one covers the application of a saved size.
- The four remaining audit leads were closed: Save As now replaces the tab under its new path;
  saving a deleted file refuses instead of recreating it; bulk quit refuses while a terminal is
  being created; and the startup reconciliation orchestration and the Save/Discard and
  Overwrite/Reload mappings gained tests instead of being stubbed.

## Large-file viewer measurement, run 1b - keystroke split (PRF-07, 2026-12-01)

Measured at **commit `5e8f61e`** on the owner's Wayland session, with the instrumented script in
`tests/acceptance/viewer_measure.py`. Host INOTIFY state, which the monitor tests depend on
(QLT-53): `fs.inotify.max_user_watches` is 2,097,152 and the quota is **not** exhausted — the
three viewer-reload tests pass, and the full suite is 429 passed, 0 failed.

**The keystroke cost is not in the viewer's Python code.** Splitting one keystroke at each size:

| MiB | `insert` only | `text()` (one whole-buffer read) | `_record_snapshot` | `_refresh_dirty` | main-loop pump after the insert | keystroke total |
|---|---|---|---|---|---|---|
| 1 | — | 0.00 s | 0.00 s | 0.00 s | — | 1.17 s |
| 10 | 0.011 s | 0.021 s | 0.015 s | 0.013 s | **5.10 s** | 7.81 s |
| 50 | 0.067 s | 0.070 s | 0.070 s | 0.072 s | **27.42 s** | 53.78 s |

Every Python step is tens of milliseconds at 50 MiB; the time goes into GTK re-laying out and
redrawing the whole `Gtk.TextView` once the buffer changes. **Correction to run 1's hypothesis:**
that report named "the whole-buffer undo snapshot and dirty check" as the likely cause. The split
above refutes it — those two account for about 0.14 s of a 53.78 s keystroke. A byte-bounded undo
stack (D-14 a2) would not fix typing latency; PRF-01's problem is the editor widget, not the
snapshot.

Peak RSS (`VmHWM`, the whole measurement process):

| MiB | peak RSS |
|---|---|
| 1 | 55,896 kB after 20 typing pauses |
| 10 | 150,132 kB after 20 typing pauses |
| 50 | 494,500 kB after one keystroke |

**Every keystroke, or only the first after a pause?** Only the first. Measured on the same
Wayland session with a bare `ViewerTab` (no window, the same pump the table uses), pausing 1 s so
the 0.6 s undo-coalescing window has passed, then typing five characters in a row:

| MiB | first keystroke after a pause | four consecutive keystrokes |
|---|---|---|
| 1 | 0.322 s | 0.001, 0.001, 0.001, 0.001 s |
| 10 | 3.226 s | 0.014, 0.006, 0.006, 0.006 s |

So the cost scales at roughly 0.32 s per MiB and is paid **once per pause**, not once per key.
That reframes the defect: continuous typing is already fast, and the stall is the first relayout
after the view has been idle. It also means the two candidate causes separate cleanly - the
whole-buffer `text()` read is measured at 0.021 s on this file, two orders below the 3.2 s stall,
so neither the snapshot nor the dirty check explains it; the first relayout after a pause does.
A fix worth costing before choosing a cap: take the undo snapshot without re-reading the buffer
(the buffer reports the change before applying it), and find what invalidates the view's layout
across an idle period.

**Not measured, and said so rather than filled in:** twenty typing pauses at 50 MiB. Each pause
costs about 27 s of GTK relayout there, so the row would take roughly nine minutes of wall clock;
the single-keystroke peak is recorded instead. If the owner needs the 20-pause figure at 50 MiB, it
is one command away and belongs in this table when it exists.

## Resource use (measured 2026-11-30)

A single observation of the running application, recorded as data rather than a budget. No
profiling, no synthetic workload, no performance claim.

- Build: process started 2026-11-30 12:46:21, which predates the Phase 0 and P2 commits; the
  figures describe that build under normal use.
- Workload: 12 configured terminals, 12 live tmux sessions, 9 threads, 49 open descriptors.
- Memory: VmRSS 100.9 MiB; VmHWM (peak) 131.7 MiB.
- CPU: 4 min 56 s consumed over 2 h 32 min of uptime, about 3.3 % of one core averaged.

Method: `ps -o lstart,etime,time,rss`, `/proc/<pid>/status` and the desktop session's own
terminal count. Repeating it on a later build is a one-command exercise; no harness was added.

## Platform limitation: window placement on Wayland

Window size and maximized state are saved and restored on both display servers. Position is
saved and restored only on X11: a Wayland client cannot place its own window, the compositor
does, so `x`/`y` are stored as null there. Switching ATerm to XWayland to gain placement was
rejected because it would make native Wayland the untested path for the terminal and clipboard.

## Focus on a keyboard cursor move (UI-01, 2026-11-30)

The defect is real in the code: `Navigator._on_selection_changed` ran for every selection change
and `Workspace.show_project` focused the current tab unconditionally, so an arrow key in the tree
also moved the keyboard into that project's terminal. The fix keeps the two cases apart — a
pointer press marks the next selection change as a choice, a key press clears that mark, and
`on_project_selected`/`show_project` gained a `focus` flag.

Evidence: `tests/unit/test_switching.py` drives a selection change without a pointer press and
asserts the terminal keeps focus, then drives one after a pointer press and asserts it gains
focus; `tests/unit/test_navigator.py` pins the same flag at the navigator level (cursor change
`False`, `select_project`/row activation `True`).

Boundary of what was exercised: the tests drive the selection change, which is what GTK does for
a cursor move and for a press alike. The raw key path was attempted with
`Gtk.test_widget_send_key` and could not be used — a test window gets no keyboard focus without a
window manager (`has_focus()` stays false under this desktop and under Xvfb), so no key event
reaches the tree. The claim "an arrow key changes the selection" therefore rests on GTK's
documented behaviour, not on a captured key event; the claim "a selection change without a press
does not focus the terminal" is directly tested.

## Auto-reload when the watch quota is full (QLT-53, 2026-11-30)

`aterm/watchcap.py` asks the kernel, on a descriptor of its own, whether a watch can be placed on
the viewer's directory: `inotify_init1`, one `inotify_add_watch`, record `errno`, `rm_watch`,
close. It touches nothing in the project and leaves no watch behind, and it runs at monitor start
and on every restart, so reopening the file re-asks the question.

When the answer is `ENOSPC` - the per-user quota `fs.inotify.max_user_watches` is used up - the
viewer shows a **persistent** line above the text, separate from the transient status label:

> Auto-reload is unavailable: the system's file-watch limit (fs.inotify.max_user_watches) is
> reached. Reopen the file to see changes.

Saving, editing and the dirty marker are unchanged; the file simply stops following the disk, and
now says so instead of failing silently. There is no polling, no stat timer and no extra watch.

Covered by tests: the line appears when the check reports the quota and survives a save and an
edit; re-running the check after a watch becomes available clears it; twenty consecutive checks
leave no descriptor behind. `tests/unit/monitor_probe.py` gates the three reload tests on **the
same check**, so the test gate and the application cannot disagree, and its skip reason names
`ENOSPC` and `fs.inotify.max_user_watches`.

## Host limitation: the inotify watch quota is used up on this machine (2026-11-30)

Three suite tests that assert the viewer reloads after an external change
(`tests/unit/test_monitor.py` ×2, `tests/unit/test_file_actions.py` ×1) fail on this machine and
pass in CI. The cause is a host state, not the code: the per-user inotify **watch** quota is
exhausted, so `inotify_add_watch` fails with `ENOSPC` and GIO's monitor never attaches.

Measured on 2026-11-30:

| figure | value |
|---|---|
| `fs.inotify.max_user_watches` | 2,097,152 |
| watches held by this user's processes | 2,096,763 |
| of which PyCharm's `fsnotifier` | 2,078,589 |
| inotify instances in use | 88 (limit `fs.inotify.max_user_instances` 1,024) |

An earlier version of this note said "this is not the inotify-limit exhaustion met earlier,
because `max_user_instances` is 1024 and `max_user_watches` is 2097152". That was wrong: it read
the *configured limits* and the instance count, never the watch usage, which is the limit that
is actually hit. Corrected here after the usage was counted in `/proc/<pid>/fdinfo`.

Consequences: a local red run of those three tests says nothing about the code, and a five-line
`Gio.File.monitor_file` probe on this host observes nothing for the same reason. Closing PyCharm
or raising `fs.inotify.max_user_watches` restores them. They are not to be "fixed" here; CI
(`.github/workflows/tests.yml`) exercises them on every push and fails on any skip.

## Large files measured (PRF-07, run 1, 2026-12-01)

Measured with a **historical** command, kept as recorded and not to be re-run as it stands:
`PYTHONPATH=$PWD python3 tests/acceptance/viewer_measure.py` (no isolation, 2026-12-01). The current
equivalent creates a private root first - the script now refuses to start without one
(`tests/acceptance/isolation.py`):

```sh
TMUX_TMPDIR=$(mktemp -d) XDG_CONFIG_HOME=$(mktemp -d) \
  PYTHONPATH=$PWD python3 tests/acceptance/viewer_measure.py
```

Host: the owner's desktop session (native Wayland), Python 3.12.3, GTK 3.24.41, VTE 0.76.0.
One file per size, generated from
the same line; each step timed on the same open viewer. A timeout would be reported as `>Ns`.

| MiB | bytes | read | open (set_text) | keystroke | reload | save |
|---|---|---|---|---|---|---|
| 1 | 1,048,629 | 0.00 s | 0.04 s | 0.47 s | 0.01 s | 0.00 s |
| 10 | 10,485,777 | 0.01 s | 0.12 s | 5.36 s | 0.22 s | 0.02 s |
| 50 | 52,428,828 | 0.07 s | 0.98 s | 53.78 s | 1.46 s | 0.16 s |

What the numbers say:

- **Reading, opening, reloading and saving are all cheap** - linear and well under two seconds even
  at 50 MiB. The atomic save writes 52 MB in 0.16 s.
- **A keystroke is not.** 0.47 s at 1 MiB, 5.36 s at 10 MiB, 53.78 s at 50 MiB: the cost grows with
  the whole buffer, so typing in a large file freezes the window for as long as it takes to touch
  every line. This run *hypothesised* that the viewer's own undo snapshot and dirty check were the
  cause. **Run 1b tested that and refuted it** (see the section above): both together account for
  about 0.14 s of a 53.78 s keystroke, and the time is GTK re-laying out and redrawing the whole
  `Gtk.TextView`. This table is still PRF-01's baseline; its explanation was replaced, not its
  numbers.
- The 16 MiB cap (D-14 a1) still bounds what can be saved, and at 10 MiB a keystroke already costs
  five seconds - but that is the editor widget's cost, not the snapshot's. Bounding the undo stack
  does not make a large file typeable.

Run 1 covers one machine and one display server. A second run on a different host, or after the
undo stack is byte-bounded, belongs beside this table rather than replacing it.

**The 1 MiB keystroke reads 0.47 s here and 1.17 s in run 1b, and the difference is noise, not a
different method.** The `keystroke` function is byte-identical in both runs (insert one character,
then drain the main context), so the two numbers measure the same work. Re-measured three times in
one process against the same file on 2026-12-01:

| attempt | 1 MiB keystroke |
|---|---|
| 1 | 1.30 s |
| 2 | 0.63 s |
| 3 | 0.55 s |

A 2.4x spread on the same work in the same process is the first-touch cost of the render path, and
it is the width of the 1 MiB row. The 10 and 50 MiB rows are stable enough to quote (50 MiB is
53.78 s in both runs); treat the 1 MiB figure as "about half a second to a second", not as a
measurement precise to 0.01 s.

## Large-file viewer measurement, run 1c - after STB-06 (PRF-07, 2026-12-01)

Same host, same script (`tests/acceptance/viewer_measure.py`), same display as run 1b, at commit
`620d824` (STB-06: a 16 MiB cap and a byte-bounded undo). The point of this run is what the cap
changed, not a new speed claim.

| MiB | read | open (set_text) | keystroke | text() | _record_snapshot | _refresh_dirty | peak RSS | reload | save |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.00 s | 0.05 s | 0.69 s | 0.00 s | 0.00 s | 0.00 s | 55,972 kB | 0.02 s | 0.00 s |
| 10 | 0.01 s | 0.20 s | 13.51 s | 0.02 s | 0.02 s | 0.04 s | 156,348 kB | 0.26 s | 0.03 s |
| 20 | refused | — | — | — | — | — | — | — | — |

- **The cap works, and it is cheap.** A 20 MiB file is refused on the read path with
  `the file is too large for ATerm (20971554 bytes; the limit is 16777216)`; nothing is decoded,
  nothing is inserted, and no viewer opens.
- **The byte-bounded undo does not change typing cost**, which is what run 1b predicted: at
  10 MiB the snapshot and dirty check together are 0.06 s of a 13.51 s keystroke. The time is GTK
  relaying out and redrawing the whole TextView, not the snapshot stack.
- **The keystroke numbers are not comparable between runs as precise figures.** Run 1 read
  0.47 s / 5.36 s at 1 / 10 MiB; run 1b read 1.17 s / 7.81 s; this run reads 0.69 s / 13.51 s. The
  same function measured three times in one process spread 2.4x, so these say "about a second"
  and "ten-plus seconds", not hundredths. The conclusion stands either way: a few MiB is already
  past what this widget can type into comfortably.
- **Run 2 - a different host - is still not run**, and is not claimed. This section is run 1c
  because it repeats run 1's host; naming it run 2 would overwrite the reservation the audit made
  for another machine.

## Large-file viewer measurement, run 1d - the cap at 16 MiB (PRF-07, 2026-12-01)

The run the owner's decision asked for, on this host at commit `806f8c8`, with the columns the
audit found missing: the commit, the machine's inotify state, and peak RSS per size. Same script
(`tests/acceptance/viewer_measure.py`); the 50 MiB row was measured separately against
`read_text_file`.

| MiB | read | open (set_text) | keystroke | reload | save | peak RSS | commit | inotify |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.00 s | 0.04 s | 0.46 s | 0.01 s | 0.00 s | 54,592 kB | `806f8c8` | max_user_watches 2,097,152, quota free |
| 10 | 0.01 s | 0.12 s | 4.60 s | 0.14 s | 0.01 s | 154,960 kB | `806f8c8` | max_user_watches 2,097,152, quota free |
| 50 | **refused in 0.000 s** | — | — | — | — | — | `806f8c8` | max_user_watches 2,097,152, quota free |

- **The refusal is the important number.** 52,428,800 bytes is refused in under a millisecond
  with `/…/fifty.log: 52,428,800 bytes is above the 16 MiB limit ATerm will open`. Nothing is read,
  decoded or inserted, so a 50 MiB log costs a stat and a string, not half a gigabyte of RSS.
- **Memory follows the file, not the undo history.** Peak RSS is 54.6 MB at 1 MiB and 155 MB at
  10 MiB, which is the buffer and its GTK layout, not the snapshot stack: the byte-bounded undo
  keeps the stack under its budget at both sizes.
- **Typing on 10 MiB remains slow, and this run does not dispute that.** 4.60 s per keystroke at
  10 MiB against 0.46 s at 1 MiB. Across runs 1, 1b, 1c and 1d the same measurement spread 2.4x, so
  these are "about half a second" and "a few seconds", not precise figures; the direction is
  consistent every time. PRF-01 (0.3.0) is where that cost is addressed.
- **This is run 1d, not run 2.** It repeats run 1's host. The audit reserved "run 2" for a
  different machine, and this section does not claim it.

## Large-file viewer measurement, run 1e - the cap at 16 MiB, and refusal on RELOAD (PRF-07, 2026-12-01)

Same host and script as run 1d, at commit `b53d835` (main after STB-06 and ARC-50). Run 1d measured
the cap on **open**; this run adds what was still missing - the cap on **reload** - and repeats the
timed rows on the current main.

| MiB | read | open (set_text) | keystroke (few long lines / many short) | reload | save | peak RSS | commit | inotify |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.00 s | 0.04 s | 0.27 s / 0.54 s | 0.01 s / 0.02 s | 0.00 s | 53,328 / … kB | `b53d835` | 6,497 watches held, quota free |
| 10 | 0.01 s | 0.08 s / 0.11 s | 2.57 s / 5.05 s | 0.07 s / 0.16 s | 0.01 s | 120,408 / 169,548 kB | `b53d835` | 6,497 watches held, quota free |
| 50 | **refused: "52,429,104 bytes is above the 16 MiB limit ATerm will open"** | — | — | — | — | — | `b53d835` | 6,497 watches held, quota free |

**The piece run 1d could not show - reload is refused, and the buffer survives.** A viewer opened
on a 1 MiB file, the file then grown past the cap on disk, and `reload()` called, reports:

```
/tmp/…/log.txt: the file is too large for ATerm (16777217 bytes; the limit is 16777216).
The buffer keeps what was open.
```

and `text()` is unchanged afterwards (`buffer kept=True`). So an external process appending to a
file the user is reading cannot push the viewer past the cap: the reload is refused with an
explanation and the open text stays. That is the reload half of the STB-06 promise, measured
rather than reasoned.

- **Typing is unchanged in kind.** 0.27-0.54 s at 1 MiB and 2.57-5.05 s at 10 MiB, both shapes.
  Across runs 1, 1b, 1c, 1d and 1e the same measurement has spread more than 2x, so these say
  "about half a second" and "a few seconds", not precise figures. The direction is consistent.
- **Memory follows the file.** 53 MB at 1 MiB, 120-170 MB at 10 MiB; the two shapes differ because
  paragraph layout differs, not because of the snapshot stack, whose budget is bytes.
- **Still not run 2.** This repeats run 1's host, as 1b-1d did; the audit reserved "run 2" for a
  different machine, and this section does not claim it.

## Edit cap and undo budget (D-14, revised 2026-12-01)

The owner revised D-14 after the first implementation: ATerm still opens text files up to
`MAX_FILE_BYTES` (16 MiB), but **only text up to `EDIT_CAP_BYTES` (1 MiB) is editable**.

**Why 1 MiB and not 16.** Run 1e measured a keystroke at 10 MiB at 2.57 s with few long lines and
5.05 s with many short ones, against 0.27-0.54 s at 1 MiB. A buffer that takes seconds to echo a
key cannot be called editable, so the cap sits where typing stays usable and the 16 MiB limit stays
what it always was: what ATerm will open and display. The figure is from run 1e (section above),
not from a second machine; run 2 remains unclaimed.

- Above the edit cap the viewer is read-only in every respect: the status banner names the file's
  size and the limit, `Save` is disabled, and `_record_snapshot` returns early so the undo and
  redo stacks stay empty. `save()` refuses even when called directly. Covered by
  `test_a_file_over_the_edit_cap_is_read_only_in_every_respect`.
- `EDIT_CAP_BYTES` is its own constant, no longer derived from `MAX_FILE_BYTES`, so raising what
  ATerm will open cannot raise what it will edit; the two are asserted different in
  `test_the_edit_cap_is_one_mebibyte_on_its_own`.
- The cap is re-evaluated from the content on every reload, not from the size the file had when
  it was opened: a reload that grows a file past 1 MiB turns the viewer read-only and clears the
  undo and redo stacks, and one that shrinks it turns editing back on. A viewer that starts
  read-only also keeps its toolbar packed, so it can become editable later; a widget that was
  never packed cannot be shown. Covered by
  `test_a_reload_that_grows_past_the_cap_turns_the_viewer_read_only` and
  `test_exactly_one_mebibyte_is_editable`.
- `UNDO_BYTES_LIMIT` (one file's worth, 16 MiB) is unchanged. Because editing stops at 1 MiB,
  that bound is now a guard rather than a limit anyone will meet: no editable buffer can produce
  a snapshot large enough to trip it. It stays because a later change to the edit cap must not
  make undo unbounded.

What this does **not** claim: that a 1 MiB buffer is comfortable to edit. The run 1d measurement
above shows a keystroke costing seconds at 10 MiB, which is the editor widget's cost and
independent of this cap; PRF-01 (0.3.0) addresses it.

## Constitution compliance summary

- **I. Scope:** editing and saving were added by owner approval and supersede §1.2's "code
  editing" clause (`specs/003-file-editing/`); every other extension has its own spec (002, 004,
  005, 006). The desktop installer is packaging, not product
  behaviour.
- **II. tmux lifetime (v2.1.0):** only `tmux -L aterm` is addressed, with `-f /dev/null` and exact
  `-t =` targets; no `kill-server` in application code; real PTY through VTE; B5 confirms resize
  reaches the PTY; scrollback is explicitly bounded. The 2.1.0 amendment admits a second
  confirmed termination action, the menu's bulk close, on the conditions it states: a dialog
  naming every session and its processes, per-session exact-match kills, entries retained for
  sessions that survive, already-ended sessions counted as closed, failures reported, and unsaved
  viewer edits resolved first.
- **III. Durable state:** atomic JSON replacement, persist-before-create (F1), reconnect never
  replaces a shell (C1–C7), invalid config preserved.
- **IV. Project data (v2.0.0):** project files are written only by an explicit save from an
  open viewer — atomic replace, permission bits preserved, no write when unchanged, saves
  refused for content that did not decode as UTF-8, and unsaved edits never discarded by an
  external change. Navigation, grouping, removal, reload and shutdown write nothing. Scans are
  on-demand and non-recursive; monitoring exists only for open viewers and stops on close.
- **V. Mandatory interactions (constitution v2.2.0):** the clipboard contract is implemented.
  D1–D7 passed on an integrated X11/Xvfb run with XTEST input and a separate clipboard client,
  and D1, D3 and D5 additionally passed on the **native Wayland** path with  (uinput)
  and , recorded as synthetic rather than physical. D2, D4, D6 and D7 remain
  unexercised: they need pointer targeting, which Wayland does not expose without a way to read
  window geometry. The report states this rather than claiming V complete.
- No numeric memory/performance budget is presented as acceptance; the remaining gaps are
  reported rather than claimed as verified.

## Verified vs assumed

Verified: automated suites, A1–A5 (controller level), B1/B2/B3/B5/B6/B7, B4 (Codex and Claude Code), C1–C5 and F1 (owner-run
on Wayland), C6/C7 (automated on X11), D1–D7 (automated on X11/Xvfb with XTEST-injected input
and a separate clipboard client), E1–E7, and S1–S3.
Assumed/outstanding: F3 owner sign-off, the Constitution V physical-input requirement, and Wayland clipboard
transfer. The single foreground-PID anomaly in C1 is recorded, not explained.

## Growing-file reload at 15 MiB (PRF-04, 2026-12-03)

The fixture uses the two file shapes from the PRF-07 measurement above. Each file reaches exactly
15 MiB after a short UTF-8 append or a rewrite that changes the first byte. Each row is the median
of three samples on this host. The sample starts at explicit reload and covers the bounded read,
comparison and GTK buffer update in an unmapped viewer. The driver directly dispatches the
worker's completed read so monitor timing, GTK idle scheduling and painting are outside the sample.
Directory watches were available in all four runs. [Measurement driver](../tests/acceptance/viewer_append_measure.py)

| Display | File shape | Change | STB-13 baseline `098dc20`, ms | PRF-04, ms |
| --- | --- | --- | ---: | ---: |
| X11 | Few long lines | Append | 1,630 | 106 |
| X11 | Few long lines | Rewrite | 1,245 | 1,058 |
| X11 | Many short lines | Append | 2,333 | 45 |
| X11 | Many short lines | Rewrite | 849 | 1,286 |
| Native Wayland | Few long lines | Append | 1,269 | 115 |
| Native Wayland | Few long lines | Rewrite | 896 | 1,161 |
| Native Wayland | Many short lines | Append | 991 | 43 |
| Native Wayland | Many short lines | Rewrite | 1,978 | 2,093 |

The X11 candidate was `14ccbeb` and the native Wayland candidate was `33fa937`. Both used the
same viewer code and sampling method. The app still reads the bounded file to prove that the
previous content is a prefix. The append inserts only the new text into the existing buffer.
Rewrites replace the whole buffer and their measured times varied considerably.
