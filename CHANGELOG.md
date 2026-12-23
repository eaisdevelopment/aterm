# Changelog

All notable changes to ATerm are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/spec/v2.0.0.html).

## [1.5.2] - 2026-12-23

- Enable native program mouse scrolling on ATerm's dedicated tmux server at
  creation and startup repair. Full-screen programs that respect tmux's mouse
  setting retain their wheel route in every project, including after a reboot.
  Keep ordinary drag selection, conditional Ctrl+C, Ctrl+V and right-click
  Copy/Paste on the protected native VTE path; no synthetic arrows or clipboard
  bridge are introduced.
- Verify fresh-server, existing-server repair and server-recreation defaults,
  and exercise clipboard behavior with tmux mouse both enabled and disabled.
- Open the terminal Copy/Paste menu without leaving VTE's right-button state
  latched. Later pointer motion cannot open a tmux menu that consumes Ctrl+C.
  Ordinary child-requested hover reporting remains available.
- [Version-pinned installation and rollback instructions](https://github.com/eaisdevelopment/aterm/blob/v1.5.2/docs/releases/v1.5.2.md).

## [1.5.1] - 2026-12-14

- Keep ordinary terminal drag selection and right-click Copy/Paste available
  when child programs enable mouse reporting, including modes left behind after
  a child crash and restored during reconnect. No user-held Shift or shell reset
  is required; native clipboard semantics and program wheel/history routing stay
  unchanged. Selection alone does not overwrite the regular clipboard.

## [Unreleased]

## [1.5.0]

### Added

- Add **Management → tmux & Sessions…** with dedicated-server identity,
  uptime, CPU/RSS, ownership, clients and pane history metadata. Open an owned
  terminal, detach only this app's client, or use the existing confirmed close
  and recovery flows. Unknown sessions remain inspect-only.
- Add explicitly confirmed **Stop Server** and **Restart Empty Server** actions
  for the complete known scope, including retained terminals and Supervisor.
  Recheck server/session/pane identities before acting and refuse unknown or
  changed scopes. Restart creates an empty server, never restores programs.
- Add future-terminal history settings and explicit allowlisted diagnostics
  export. Existing pane histories keep their original capacity; exports exclude
  terminal contents, commands, environment, clipboard and credentials.
- Create folders and empty files from the Files context menu. Copy files or
  folder trees between projects without overwriting/merging destinations or
  following links. Work runs off the GTK thread with explicit bounds.
- Add ascending/reverse Process, CPU and RAM column sorting, per-terminal
  status-colored tab circles and readable project/terminal event labels.
- Add explicit alphabetical/manual project display and durable manual ordering,
  including within-group drag handles and boundary-aware menu actions.
- Automatically back up accepted workspace metadata changes and offer startup
  recovery or a fresh workspace while retaining ownership of running terminals.
- Add **Save Session As…** and **Load Session…** using chosen disk paths, native
  choosers, atomic private files and existing dirty-buffer/ownership guards.
- Add adjustable interface text size and the approved blue-heading/teal-field
  readability design. Preserve terminal fonts/ANSI colors and file-content fonts.
- Prepare pinned Debian review packages without creating a release tag.
  Public Debian distribution remains a separate exact-candidate decision.

### Fixed

- Keep focused History and diagnostics controls usable during management
  inventory refreshes, while retaining session/server action verification.
- Cap the right sidebar at 15% of the ATerm window. Wrap its controls and show
  complete process details vertically with Process/CPU/RAM sort controls when
  columns cannot fit, preserving the terminal workspace and keyboard focus.
- Preserve workspace backups when the configuration directory is a symbolic link.
- Remove privately staged copies after a publication failure even when copied
  directories were read-only, preserving source bytes and permissions.
- Take the Debian launcher from the pinned source, and build usable identical
  packages independently of ordinary or restrictive caller umasks.

### Compatibility

- The owner directed publication with explicitly recorded unperformed human
  comprehension/readability and authenticated-agent acceptance cases. Attached
  acceptance and publication-decision files retain those results as not run.

- Exclusive recovery, rollback-copy and diagnostic publication requires Linux
  no-replace rename support from the filesystem. Unsupported operations refuse
  while preserving existing names; there is no overwrite fallback.
- Configuration schema 5 adds project-order mode. The first successful rewrite
  of schema 4 preserves its exact original bytes as `config.json.pre-v5`.
  Older releases cannot read schema 5; restore the preserved schema-4 copy
  before running an older release. Session files and recovery points contain
  metadata only, not terminal processes or output, and cannot recover a lost
  tmux server or restore programs terminated by an advanced server action.

## [1.4.0]

### Added

- Add the requested right sidebar: a persistent **Supervisor** terminal above
  **Resources & Events**, with resizable sections and a reversible View toggle.
- Show host CPU/load, available RAM and swap; distinguish ATerm, tmux server,
  pane history and process workloads. Show current verified project/terminal
  attribution, independent project resource indicators, and explicit unknown,
  partial and stale readings.
- Keep bounded pane-event observations and process baselines. Sampling is
  read-only and runs off the GTK thread; it never types resource warnings.
- Persist Supervisor ownership before creation, reconnect it across normal GUI
  restarts, and prevent duplicate recovery into a project tab. Keep the existing
  schema 4 and current-layout Close All Sessions scope.

Provider balances, automatic resource-warning prompts and in-place project
folder changes remain deferred.

## [1.3.2]

### Improved

- Clean the logo's exterior fringe and regenerate desktop icons from transparent
  lossless masters. Keep About compact and sharp on high-resolution displays.
- Clarify the project introduction, installation/update/recovery guides and
  desktop/About descriptions. Add an optional internal-demo brief, presenter
  notes, feedback template and disposable examples. Normal app use requires
  no demo launcher or separate workspace.

## [1.3.1]

### Added

- Check for newer stable releases after startup and offer **Install update** or
  **Later** without interrupting terminal focus. An offline check stays quiet;
  **Help → Check for Updates…** provides explicit feedback and retry.
- Verify the official source/checksum assets and tagged revision before a
  per-user side-by-side installation. Keep older exports and running sessions.
- Offer **Restart now** separately after installation, preserving the existing
  unsaved-file choices, workspace snapshot and live tmux panes.

## [1.3.0]

- Keep the native Wayland window ID aligned with the installed ATerm desktop
  entry when launched through either the Python module or source launcher.

### Added

- Optional local application telemetry for Supervisor consumers: app/service
  health, observed pane/session events, attributable CPU and memory, freshness
  and restart-gap reporting through an authorized read-only Unix socket.
- Independent telemetry installer and systemd user service with bounded
  memory/tasks, safe interrupted-operation recovery and preserved user state.

### Internal

- Keep provider account, quota/balance and billing monitoring deferred.
- Export release source with permissions accepted by the telemetry installer.
- Run heavy local tests through a verified bounded service outside the invoking
  pane, and collect narrowly scoped PID/unit incident evidence without terminal
  contents, command lines or environment data.

## [1.2.0]

### Added

- Open **View → All Terminals** to inspect the current layout's terminals by
  group and project, see their states and jump to an existing tab.
- Use **Find in Terminal History…** from a connected terminal tab's menu to
  search literal text, move between matches and return to live output.
- Use viewer find next and previous, go-to-line and the line/column readout
  on the open file buffer. Enable **Wrap Lines** from the file-tab menu.
- Restore a validated configuration copy from the startup error dialog after
  reviewing its path, timestamp, schema and record counts. The damaged file's
  bytes are preserved separately before replacement.

### Fixed

- Search project names when typing in the Projects pane and keep keyboard
  focus in the navigator until the operator opens a project.

### Internal

- Add an Ubuntu 24.04 Debian package pilot built from a pinned release tag
  and full commit. Package distribution requires a separate decision.


## [1.1.0]

### Added

- Reopen file tabs in their original projects after a normal quit, with the
  file and terminal tab order restored.
- Drag tabs within a project to reorder them. Right-click a terminal tab to
  rename that terminal.
- Right-click a file or folder in the Files pane to copy its name,
  project-relative path, absolute path, directory path, or file URI.

### Changed

- Display projects alphabetically within each group in the Projects pane.
- Give terminal tab names more room and show the full name on hover when
  the label is shortened.

### Fixed

- Reap verified processes that survive closing their terminal session and
  report uncertain survivors.
- Reap disposable acceptance processes after success, failure, cancellation,
  and timeout.

## [1.0.0]

### Added

- From a Git checkout, use `bin/install-desktop --tag v1.0.0` to pin the desktop
  launcher. **Help → About ATerm** shows the version or checkout revision.
- Document the supported Ubuntu setup, schema 4 configuration, terminal input
  behavior and same-socket upgrade and rollback procedure.
  [User guide](https://github.com/eaisdevelopment/aterm/blob/v1.0.0/docs/user-guide.md),
  [compatibility contract](https://github.com/eaisdevelopment/aterm/blob/v1.0.0/docs/stability.md),
  [recovery guide](https://github.com/eaisdevelopment/aterm/blob/v1.0.0/docs/troubleshooting.md).

### Changed

- Restore Files pane expansion, selection and scroll position when returning
  to a project or refreshing its files.
- Draw line numbers for visible rows in the viewer and update growing logs
  by appending a verified new tail when the existing contents match.
- Split terminal lifecycle, layout, viewer and monitoring work into
  controllers, with regression tests for interrupted operations.

## [0.4.0]

### Added

- Open **View → Go to Terminal…** or press Ctrl+Shift+P to search terminals
  across projects. Results show the terminal state and distinguish repeated
  names by path and ID. Escape restores keyboard focus.
  [Spec 008](specs/008-terminal-switcher/spec.md)
- Open **View → Recover Terminals** to show an owned session hidden by a
  layout, or explicitly adopt an unverified session into a project.
  [Spec 010](specs/010-terminal-ownership/spec.md)
- Mark terminals for follow-up from their tab menus. Open the marked list
  or jump to the next mark from the View menu. Marks persist until cleared.
  [Spec 007](specs/007-marked-terminals/spec.md)
- Offer **Add Project** in the empty workspace and identify validated
  configuration backups when startup encounters an invalid file (UX-51).

### Changed

- Upgrade the active configuration to schema 4 for ownership outside the
  current layout and persistent marks. Upgrading a schema-3 profile preserves
  its original bytes in `config.json.pre-v4`.
  [Upgrade and rollback](docs/releases/v0.4.0.md#upgrade-and-rollback)
- Improve keyboard operation of menus and dialogs. Give controls contextual
  screen-reader names and announce terminal status, reconnection and save
  errors (UX-14, UX-16).

### Fixed

- Preserve the cursor on viewer reload and bound the refresh delay during
  continuous writes. Detect a file that changes after it is read, and restore
  editing when a failed viewer can read the file again (STB-13).

### Internal

- Run CI on native Wayland under Weston and exercise clipboard shortcuts with a
  live VTE terminal. Verify the exact tagged source and its checksum before
  staging the release (QLT-07, REL-05).

## [0.3.0]

### Added

- Enable **Monitor activity** from a terminal tab’s menu to include it in
  **View → Activity Dashboard**. See quiet time, recent text changes, and the
  time since your last Enter across projects. Select a row to open its terminal
  ([spec 015](specs/015-agent-activity-dashboard/spec.md)).
- Hover over a project's activity dot to see which monitored terminal supplies
  its status. The dot and group grid button share the same sidebar column.
- Enable **Slave driver** from a monitored terminal tab's menu to submit a
  check-in prompt after 10 minutes without new text. It sends once per quiet
  period, works in background tabs, and is off by default.
- Show terminal attachment state in tabs, project and group rows, and grid tiles
  (UX-12).
- Use Shift+Page Up, Shift+Page Down, or the mouse wheel to browse tmux history.
  Programs that request mouse input receive wheel events in the live pane (FEAT-03).

### Changed

- The configuration uses schema version 3 for the per-terminal preferences.
  ATerm keeps a one-time `config.json.pre-v3` copy of an existing version 2
  configuration before upgrading it. A versionless configuration gets
  a `config.json.pre-v2` copy (ARC-01).
- Fill large folders in batches. The Files pane shows the first 2,000 entries
  with a **Show All** row for the remainder (PRF-02).
- Keep keyboard focus on the same grid terminal while the window reflows.
  The focused cell has an accent border and a **Focused** label (PRF-03).
- Coalesce the viewer's undo snapshots and gutter updates while typing (PRF-01).

### Fixed

- Show file write access and hard-link count in File Info. Warn when an open
  file is read-only and point to Save As (STB-12).
- Explain when saving would change the file's owner, when the destination
  directory is unwritable, and when the device is full (STB-12).
- Keep F10 in the focused terminal. F10 opens the menu elsewhere in ATerm (FEAT-01).
- Reject duplicate project paths and identify projects with the same name by
  group and path (UX-13).
- Preserve the activity timer while browsing tmux history and recognise the
  first real output after returning to the live pane (FEAT-03, REL-03).

### Internal

- Centralise state rollback and tmux session decisions in the state store and
  session service (ARC-02, ARC-04).
- Replace configuration and saved layouts at their named paths. Saving a file
  explicitly opened through a link uses the link's target (ARC-05).

## [0.2.2] — 2026-12-02

### Changed

- On desktops with a compatible systemd user manager, start the dedicated tmux server in
  its own scope so sessions survive when the launcher scope stops (STB-15, #58).

- Open and reload text files up to **16 MiB**. Files over **1 MiB** open read-only with a
  size warning and Save disabled. An oversized reload keeps the buffer already on screen
  (D-14, STB-06).
- Keep undo and redo within a shared **16 MiB** history budget. Reload clears both stacks
  so Undo cannot bring back text from before an external change (STB-06, STB-11).

### Fixed

- Complete short reads before displaying a file. Reading stays within the 16 MiB limit plus
  one byte, including when a file grows while being opened (STB-06, #56).
- Keep terminal operations responsive during file I/O, and use one process-list snapshot
  for bulk quit (STB-06).
- Prevent overlapping terminal and layout operations from committing stale results.
  Reconciliation leaves in-flight creates alone, and closing an ended tab rechecks its
  tmux session (ARC-50, STB-17).
- Keep keyboard focus on the visible target during project navigation (STB-02).
- Keep all tiles visible when the terminal grid has a short last row, fit renamed
  terminal labels, and keep the Projects and Files panes balanced on Wayland (#60).
- Report discovery failures without blocking startup, and show how to install tmux
  when it is unavailable (STB-04).
- Allow **Save As** when an edited file has been deleted, explain that option on
  a conflict, and keep readable layouts available when another layout is unreadable
  (STB-09).
- Warn when the host cannot watch a file for automatic reload (QLT-53).

### Security

- Check the pane's starting directory after creation, and keep ATerm's Python module
  search path out of new shells (SEC-11, SEC-12).
- Verify that OSC 52 clipboard writes are ignored on the tested VTE configuration. Document
  Shift-drag selection when a program has enabled mouse reporting (SEC-13).

### Documentation and verification

- Document private test servers, config recovery, worktree setup, and the behavior after
  tmux server loss (DOC-01).
- Isolate tests and acceptance helpers from the user's tmux socket and configuration.
  Add lifecycle invariant tests and a mutation-sensitivity check (QLT-03, #54, #57).
- Measure editable, read-only, and refused files with both long and short lines (PRF-07).

## [0.2.1] — 2026-11-30

### Added

- **`config.json.pre-v2`**: the first rewrite of a version-less configuration keeps one copy of the
  file, so a rollback to v0.1.0 has something to restore. Written once, never rotated by later
  saves or by `config.json.bak`. Documented in the README under "Recovering your configuration"
  (ARC-51).

### Fixed

- **The test suite no longer shares state with the machine.** `tests/unit/conftest.py` provides a
  throwaway configuration directory and a private tmux server, and six tests now exercise the
  lifetime promises against a real tmux instead of a mock (QLT-01, QLT-02).
- **A server ATerm starts carries ATerm's options from its first pane.** They were applied during
  reconciliation, and only when a server already existed, so the first terminal of a session ran
  on tmux defaults (STB-08).
- **A creation timeout keeps the terminal record.** An exact `has-session` decides, so a session
  that exists is attached instead of being deleted, and an unreachable server leaves an Unknown
  tab with Retry (STB-07).
- **The grid `+` names its target** and refuses to launch from a grid, where no project is the
  target (STB-05).
- **One vocabulary: a saved snapshot is a Layout**, in the menu, the dialogs, the empty submenu and
  the README (UX-50).
- **The layout load dialog names what it hides**, terminal by terminal with their processes, and
  offers "Save Current Layout and Load" first when one of them is in no saved layout (STB-10).
- **Bulk close lists real targets**, refuses a set that changed while the dialog was open, keeps
  killing the rest when one session times out, and holds admission while its dialog is open
  (STB-14).
- **A click on a project hands its terminal the keyboard, and browsing does not.** Focus is
  deferred past the tree's own button handler, checked against what is on screen, and dropped if
  the cursor moves again before it runs, so a click followed by an arrow key can no longer give
  the keyboard to a project the user has already left (C-01).
- **The disabled grid `+` says why it is disabled** in a tooltip that is reachable with the
  keyboard, instead of leaving the control inert and unexplained (C-04).

## [0.2.0] — 2026-11-30

### Security

- **A project directory name could run a command.** `tmux new-session -c` expands `#` formats, so
  a folder named `#(touch …)` executed it, and an ordinary `C#Sharp` started the shell somewhere
  else. `#` is now escaped at the argv boundary; a real `C#Sharp` directory is tested to still
  resolve to itself.

### Changed

- **The dedicated tmux server now carries ATerm's own options** (decision D1): `escape-time 10`
  so an agent receives Escape when it is pressed instead of 500 ms later, `status off` because the
  app draws its own tabs, and `history-limit 10000`. `escape-time` and `status` apply to the whole
  server and reach sessions that already exist at the next launch; `history-limit` does not work
  that way, because tmux applies it only to panes created after it is set. A pane that already
  existed keeps the default 2,000 lines for as long as it lives, so a terminal opened before the
  upgrade reaches 10,000 only after it is recreated, while every terminal opened from 0.2.0
  onwards starts there. `mouse` stays off on purpose: with mouse mode on
  tmux takes the drag, VTE never forms a selection, and Ctrl+C would interrupt the agent instead of
  copying; tmux's `set-clipboard external` cannot cover for that because this VTE build does not
  honour OSC 52. A tmux-buffer-to-clipboard bridge is the prerequisite and is recorded as such.

### Added

- **Undo and redo in the file viewer** (spec 003 FR-1, which had no implementation because this
  GTK build exposes no `enable-undo`): Ctrl+Z, Ctrl+Shift+Z and Ctrl+Y, a bounded stack of 100
  text snapshots coalesced per pause in typing. Undo moves the buffer and recomputes the dirty
  marker, so returning to the saved text clears it without pretending the file was saved.

### Fixed

- **Saving refuses a read-only file and a hard-linked file.** An atomic replace silently
  overwrote a read-only file and broke a hard link, leaving the other name pointing at the old
  inode; both now say why and point at Save As.
- **Opening a file over a group grid no longer blanks the terminals.** The grid holds the live
  VTE widgets; showing a project switched the stack to its notebook without putting them back, so
  every terminal looked dead. Showing a project now restores them first, while adding a terminal
  during a grid still adds a cell.
- **An ended terminal no longer offers a dead "Reattach" button.** The workspace calls `show_all()`
  on every page it adds, and that re-showed a button that had been hidden, advertising a recovery
  the app does not perform.
- **A tmux timeout at startup no longer leaves projects silently empty.** Every configured terminal
  now gets an *unverified* tab with a Retry, instead of no tab and no way back short of a restart.
- **Loading a layout says how many running terminals it will hide**, and **Quit and Close All
  Sessions gained a sentence describing its scope** — the terminals in the current layout, not
  every session on the server. The sentence was true of the list but not of the dialog: its
  headline still said "This ends every ATerm tmux session" until 0.2.1 (STB-14) replaced it, and
  only then did the dialog name each project and terminal with its own processes.
- **Renaming a terminal no longer moves the user's place.** Every metadata save rebuilt the
  navigator, collapsed groups other than the selected one's, re-sent the selection — which re-rooted
  the file tree and left a group grid — so the most common naming action reset the layout around
  it. Expanded groups are now restored after a rebuild, and a rebuild re-sends the selection only
  when it actually changed.
- **A lifecycle action after a failed configuration write now reaches disk.** When a write failed,
  the state was replaced by a copy while the tabs kept the old project and terminal objects, so a
  rename retried from the tab changed the label and reported success while the file on disk kept
  the old name, and a close left the terminal in the configuration for the next start. Rename,
  close, creation completion and attach failure now resolve the terminal by its stable ID against
  the current state before acting.
- **Non-regular files are refused before they are read.** Opening a FIFO blocked a read worker in
  `open()` for ever — and two of them starve every tmux command that shares the pool — while a
  symlink such as `x -> /dev/zero` could consume memory without end. The reader now opens with
  `O_NONBLOCK` and `fstat`s the descriptor, so only regular files are read.
- **Browsing the project tree no longer hands the keyboard to an agent.** Every selection change
  used to focus the project's terminal, so one arrow key in the navigator put the following keys
  into the shell — and `Down, Enter` at a permission prompt picks an answer. Focus now moves only
  for a switch the user made: a click, Enter on a row, an opened file or a new terminal.
- **Loading a saved set asks about unsaved edits.** Replacing the hierarchy used to destroy every
  tab without a prompt, so an open file with unsaved changes vanished and the edit was lost; the
  load path now runs the same Save / Discard / Cancel guard as quit and close, covering viewers in
  background projects too, and cancelling (or a save that fails) leaves the buffers and the stored
  layout untouched.
- **The previous configuration is copied to `config.json.bak` before each save.** The copy is
  best-effort: if it cannot be written the save still goes ahead, and nothing reports the missing
  backup. It protects the common case of a bad write, not every case, and the newer
  `config.json.pre-v2` (see Added) is the copy a rollback to v0.1.0 relies on.
- **A maximized window remembers its normal size**, so restoring and unmaximizing no longer
  leaves a window the size of the display.
- **A failed discard-and-reload no longer arms a silent discard.** The pending flag is cleared on
  every failed read, so the next external change cannot replace unsaved edits unnoticed.
- **Save As moves the tab to its new file.** The tab was still keyed by its old path, so clicking
  the original file returned a tab that now edited the new one; the tab is replaced under its new
  path instead.
- **Saving a deleted file refuses instead of recreating it.** Ctrl+S on a file removed from under
  the viewer used to resurrect it silently; it now reports that the file is gone and points at
  Save As.
- **Bulk quit refuses while a terminal is being created**, so an in-flight `new-session` can no
  longer outlive the cleared metadata and leave an unrecorded session.
- **Line numbers no longer stretch the window to the file's height.** Enabling them on a
  2000-line file grew a 900×600 window to 32767 px, because the gutter's natural height was the
  whole buffer; it now lives in a scroller that clips it to the space the layout allows.
- **Bulk quit no longer blocks the GTK main thread.** The tmux kills run on the worker, like
  every other subprocess in the app.
- **Bulk quit no longer discards unsaved edits.** The exit path now runs the same
  Save / Discard / Cancel prompt as the ordinary quit before it destroys anything; cancelling
  kills no session and keeps every entry.
- **A session that refuses to die keeps its entry.** Only sessions tmux confirms gone are removed
  from the configuration, so a failed kill can no longer orphan a live session. A session that was
  already ended is treated as success instead of reported as a failure.
- **Saving a symlinked file writes through the link.** The save resolves the symlink first;
  `os.replace` onto the link path was turning a symlink into a regular file.

### Changed

- **Documented resource use and the Wayland placement limitation.** A single measured observation
  (12 terminals: 100.9 MiB RSS, 131.7 MiB peak, ~3.3 % of a core) is recorded without inventing a
  budget, and the report and README state that Wayland restores window size but not position.
- **Terminal creation no longer writes state from a worker.** The identity and association are
  persisted on the GTK thread before the session is attempted, keeping persist-before-create
  intact while the worker is limited to tmux calls; a failed session removes the entry on the
  GTK thread.
- **Constitution V (v2.2.0)** now accepts synthetic input delivered on the display path the
  application actually runs on (XTEST on X11, uinput/ydotool on Wayland), provided the record
  names the mechanism, does not describe it as physical, and leaves unexercised rows open.

### Added

- **`bin/setup`** installs the system dependencies (`--dev` for the test tools, `--acceptance` for
  Xvfb/xdotool/xclip and `wl-clipboard`, `--list` to print them), then reports the versions found.
  The README documents it; `wl-clipboard` is included because the physical clipboard evidence
  cannot be captured with `xclip` alone.
- **Labelled panels with an even split.** The left column now shows **PROJECTS** above **FILES**,
  and the two panes share the available height equally on first layout (336/336 in the default
  window, previously 220/452) while still being draggable and keeping a usable minimum.
- **Window geometry is remembered.** Size, position and maximized state are stored in
  `window.json` beside the configuration and restored on the next launch, clamped to the current
  screen. The position is applied only where the display allows it (X11); size works on Wayland
  too.
- **File-tab context menu** (`specs/006-tab-menu/`). Right-clicking a file tab offers copy actions
  for the name, project-relative, absolute and directory paths and a `file://` URI, plus copy-all
  text, save, save as, reload, discard-and-reload, reveal in the file manager, open in an external
  editor, open a terminal in the file's directory, file information, close, and close-others.
  Save, reload and close reuse the existing code paths, including the unsaved-changes and
  conflict dialogs.
- **Line numbers** in the viewer, toggled from the same menu. GtkSourceView is not available on
  this system, so the gutter is a synchronised second text view that shares the font and the
  vertical scroll offset.
- **Menu bar.** File holds the saved-session actions (moved from the *Sets* toolbar button) and
  two exit paths: quit with sessions left running, or quit after ending every ATerm session —
  confirmed first, naming each session and its processes, killing sessions individually and never
  the tmux server. Help shows About with the version, project link and licence holder. GtkSourceView is not available on
  this system, so the gutter is a synchronised second text view that shares the font and the
  vertical scroll offset.

## [0.1.0] — 2026-11-30

First public release. Everything below was verified on Ubuntu 24.04 with GTK 3.24, VTE 0.76 and
tmux 3.4; see `docs/verification-report.md` for what is proven, what is assumed, and what is
still outstanding.

### Added

- **Projects, groups and terminals.** A single window listing groups and their projects
  (existing local directories), each project with independent terminal tabs.
- **Sessions that outlive the GUI.** Terminals run in a dedicated `tmux -L aterm` server. The GUI
  attaches to sessions and never owns them: closing the window, a crash or `SIGKILL` leaves the
  sessions and their processes running, and the next launch reattaches to the same processes
  rather than starting new shells. Sessions are named from stable terminal ids, and identity is
  written to the config before the session is created.
- **Durable configuration.** `~/.config/aterm/config.json`, written atomically on change (never
  on exit), validated on load, and preserved untouched when unreadable or invalid.
- **File tree.** Lazy, on-demand listing per directory; directories expand on a single click and
  are re-read on every expansion; **Refresh Files** and re-activating the selected project pick
  up files created by an agent without restarting.
- **Text viewer.** Opens a file in a read-only-or-editable tab with a GIO monitor that reloads it
  when something else changes the file, coalesces duplicate notifications, and preserves scroll
  position.
- **Editing and saving** (`specs/003-file-editing/`). The viewer edits and saves in place:
  Ctrl+S saves, Ctrl+Shift+S saves elsewhere, saves are atomic and keep the file's permission
  bits, unchanged content is not written, files that did not decode as UTF-8 refuse to save,
  and a file changing under pending edits prompts Overwrite / Reload / Cancel instead of
  choosing silently. Dirty tabs show `●` and ask before closing.
- **Saved sets** (`specs/002-saved-sets/`). Named layouts of groups, projects, terminal names and
  identities can be saved, loaded and deleted. Loading replaces the metadata, reattaches live
  sessions, and shows missing ones as ended — it never recreates a session.
- **Terminal grid** (`specs/005-terminal-grid/`). A clickable icon on a group row tiles every
  terminal of that group in the workspace, choosing the split that keeps cells largest
  (4 → 2×2, 6 → 3×2), reflowing on resize and on terminal open/close, and stretching a short
  last row rather than leaving a hole. Cells are the live terminals, moved — not duplicated —
  so processes and scrollback survive.
- **Desktop integration.** `bin/install-desktop` installs `io.github.aterm.Aterm.desktop` (named
  after the app id, which is how Wayland matches windows to entries) plus the icon set in
  `packaging/icons/` at 16–512 px, and refreshes the desktop database and icon cache.

### Documentation

- `docs/specification/ATerm_MVP_Specification.md` — the ratified specification.
- `specs/001-aterm-mvp/` … `specs/005-terminal-grid/` — decisions, plans and task lists per
  feature.
- `docs/verification-report.md` — verified versus assumed, per acceptance table.
- `tests/acceptance/results.md` — the per-row acceptance record.

### Known limitations

- Clipboard evidence is complete but mixed in mechanism: some rows used injected input (XTEST,
  `ydotool`) and four were performed by the owner with a real keyboard and mouse. Each row in
  `tests/acceptance/results.md` names its mechanism; nothing is labelled physical unless it was.
- F3 usability was signed off by the owner on 2026-11-30, and E9 (the group grid) passed the
  owner's visual check the same day.
- A terminal reopened in the grid after leaving it was once reported blank in a Wayland session;
  it has not been reproduced, and the repaint nudge added for it is a mitigation, not a
  confirmed fix. See E9 in `tests/acceptance/results.md`.
- The project is licensed for personal, non-commercial use only; all other rights
  belong to Essential AI Solutions LTD. See `LICENSE`.

[0.1.0]: https://github.com/eaisdevelopment/aterm/releases/tag/v0.1.0
