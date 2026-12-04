# Feature Specification: ATerm MVP

**Feature Branch**: `001-aterm-mvp`
**Created**: 2026-11-27
**Status**: Derived specification — planning input
**Authoritative source**: `docs/specification/ATerm_MVP_Specification.md`

> This file restates the source specification in Spec Kit form for planning and task
> generation. It does not replace that document. Where the two differ, the authoritative
> source prevails, and this file must be corrected rather than the plan.

## Overview

ATerm is a lightweight local desktop application for organising terminal-based work across
projects. A project is an existing directory. The user runs independent terminal sessions in
each project, switches among projects and tabs without interrupting those sessions, and inspects
ordinary text files in read-only tabs. ATerm is not an IDE, an agent orchestrator, or a task
manager: CLI agents are ordinary interactive programs running in the terminals.

The [agent activity dashboard](../015-agent-activity-dashboard/spec.md) adds
opt-in terminal text recency and operator Enter timing to the approved scope.

Stack: Python 3, GTK 3 via PyGObject, VTE for GTK 3, a dedicated tmux server (`aterm`), a local
JSON configuration file, and GIO file monitoring.

## User Scenarios & Testing

### User Story 1 — Work in independent terminals per project (Priority: P1)

A user adds two project directories, creates several terminal tabs in each, runs different
commands in them, and switches among tabs and projects while commands keep producing output.
Every tab is an independent session rooted in its project directory, and no process is stopped
or restarted by switching.

**Why this priority**: This is the core product. Without it there is nothing to organise.

**Independent test**: Create three terminals in each of three projects; verify nine independent
tmux sessions on the `aterm` server, correct initial working directories, and independence when
one terminal changes directory or runs a long command.

**Acceptance scenarios**:
1. **Given** a selected project with an available directory, **when** the user activates the
   new-terminal action, **then** a terminal tab opens whose shell starts in that directory.
2. **Given** terminals in several projects, **when** the user switches tabs and projects,
   **then** each terminal's process and interactive state continue unchanged.
3. **Given** two terminals in one project, **when** one runs an interactive TUI and the other a
   shell command, **then** both remain independently interactive, including after a resize.

### User Story 2 — Keep sessions alive across GUI exit and restart (Priority: P1)

A user starts long-running commands or leaves an agent waiting for input, closes ATerm (or
kills its process), waits, and reopens it. The same sessions and foreground processes are still
running and are reattached; nothing is relaunched.

**Why this priority**: Persistence is the defining promise and the hardest correctness property.

**Independent test**: Compare tmux session names and foreground process identities before and
after closing or killing the GUI, then confirm a process waiting for input accepts input after
restart.

**Acceptance scenarios**:
1. **Given** live sessions, **when** the GUI closes normally, crashes, or is killed, **then**
   the `aterm` server and all sessions remain running.
2. **Given** persisted terminal associations, **when** ATerm starts, **then** it discovers live
   sessions, matches them to identities, and attaches without launching replacement shells.
3. **Given** a session that ended or a missing tmux server, **when** ATerm starts, **then** the
   session is shown as ended/unavailable or its stale association is removed, never as
   recovered, and groups and projects remain intact.

### User Story 3 — Organise projects into groups (Priority: P2)

A user creates named groups, adds existing directories as projects, renames and reorders them,
and moves projects between groups. The hierarchy persists across restarts; no files move, no
identity changes, and no terminal restarts.

**Independent test**: Create groups and projects, reorder and move them, restart, and verify the
hierarchy while confirming no files or ATerm files were created inside project directories.

**Acceptance scenarios**:
1. **Given** existing directories, **when** the user adds them under groups, **then** the
   navigator shows the hierarchy and nothing is written into the project directories.
2. **Given** a project with live terminals, **when** it is moved between groups or renamed,
   **then** its path, identity, and terminals are unchanged.
3. **Given** a project with no live terminals, **when** it is removed, **then** only its ATerm
   entry disappears and its directory and files remain intact.

### User Story 4 — Inspect project files without an IDE (Priority: P2)

A user expands directories on demand, opens text files in read-only tabs, and sees an open file
update automatically when a terminal process changes it, including atomic replacement.

**Independent test**: Create and modify files from a terminal, re-expand their directory, and
verify discoverability and automatic viewer reload without restarting ATerm.

**Acceptance scenarios**:
1. **Given** a project, **when** the user expands a directory, **then** its entries are read at
   that moment, with no recursive scan or index.
2. **Given** an open file, **when** its contents change on disk, **then** the viewer reloads
   automatically, preserving scroll position where practical and not re-rendering unchanged
   content.
3. **Given** a file saved to a temporary path and renamed over the open path, **when** the
   replacement occurs, **then** the viewer shows the replacement and continues to observe later
   changes.
4. **Given** a deleted, binary, inaccessible, or symlink-cyclic path, **when** the user opens or
   navigates it, **then** an error or unsupported indication appears without affecting
   terminals.

### User Story 5 — Use the desktop clipboard in the terminal (Priority: P1)

A user selects terminal output, copies it with Ctrl+C, pastes with Ctrl+V, and uses a
right-click menu, all against the real system clipboard and without breaking terminal
semantics.

**Why this priority**: The specification treats clipboard behaviour as a mandatory acceptance
requirement, not an enhancement.

**Independent test**: Run the integrated application on an Ubuntu desktop and exercise
selection, conditional Ctrl+C, Ctrl+V, the context menu, multiline/Unicode paste, and
Ctrl+C/Ctrl+V in ordinary GTK fields with real input devices.

**Acceptance scenarios**:
1. **Given** terminal text is selected, **when** the user presses Ctrl+C, **then** the selection
   is copied and the foreground process is not interrupted.
2. **Given** no terminal selection, **when** the user presses Ctrl+C, **then** the ordinary
   interrupt is forwarded to the foreground program.
3. **Given** clipboard text, **when** the user presses Ctrl+V inside the terminal, **then**
   VTE-native paste inserts it without synthesising keypresses and without an added newline.
4. **Given** the pointer inside the terminal, **when** the user right-clicks, **then** a usable
   Copy/Paste menu acts on the system clipboard.
5. **Given** a non-terminal GTK field or the text viewer, **when** the user uses Ctrl+C/Ctrl+V,
   **then** normal widget clipboard behaviour is unaffected.

### User Story 6 — Switch projects without losing workspace state (Priority: P2)

A user switches from project A to project B and back. Project A's terminal and file tabs are
still there, and the file tree always describes the same project as the workspace.

**Independent test**: Open terminals and files in two projects, switch repeatedly, and verify
tab retention and tree/workspace alignment.

**Acceptance scenarios**:
1. **Given** a project with open terminal and file tabs, **when** the user switches away and
   back during the running GUI session, **then** the tabs are restored without closing sessions.
2. **Given** any state, **when** a project is selected, **then** the file tree and workspace
   refer to that same project.

### Edge Cases

- Project directory unavailable at selection or terminal creation: clear error, metadata kept,
  unrelated sessions untouched.
- Configuration missing (first launch): empty project list.
- Configuration malformed or unreadable: reported and preserved, never silently replaced.
  The startup dialog offers an explicit restore of a readable backup that passes
  normal validation. Preview shows the path, modification time, schema and record
  counts. Restore preserves the original bytes under a separate name, rechecks
  both files, atomically installs the selected copy and runs normal startup
  reconciliation. Cancellation keeps the active file in place. If preservation
  is unavailable, guided restore stays disabled.
- tmux server absent or a session externally ended: shown as unavailable; no false recovery.
- Very large unrelated subtrees: not scanned because their directories were never expanded.
- Symbolic-link cycle: traversal terminates.
- File replaced atomically: monitor re-established by path.
- GUI killed between association write and session creation: no orphaned or falsely live
  session.

## Requirements

### Functional Requirements

- **FR-001**: Organise projects into named, ordered groups; persist the hierarchy.
- **FR-002**: Associate each project with a stable identity, display name, and absolute path to
  an existing local directory; never require an ATerm file inside it.
- **FR-003**: Create one independent tmux session per terminal tab on the dedicated `aterm`
  server, with the project root as initial working directory and the user's ordinary shell,
  PATH, and shell startup configuration.
- **FR-004**: Keep sessions alive across tab switches, project switches, GUI close, GUI crash,
  and forced kill; only attachment clients may be detached.
- **FR-005**: On startup, reconcile persisted terminal associations with live sessions and
  attach to existing sessions; never launch a replacement shell or agent; never present an
  ended session as recovered.
- **FR-006**: Persist terminal identity and project association before creating the session;
  write configuration on change using atomic replacement; refuse session creation when the
  association cannot be stored.
- **FR-007**: Preserve an invalid configuration file and report it; treat a missing file as an
  empty project list; do not erase groups or projects when the tmux server is missing.
- **FR-008**: Provide display names and explicit close actions for terminal tabs; renaming must
  not change session identity; closing requires confirmation and ends only that session.
- **FR-009**: Present one primary window with a project navigator, file tree, and tabbed
  workspace; file tree and workspace always refer to the same project; switching projects hides
  rather than closes its workspace during the session.
- **FR-010**: Browse project directories on demand with no recursive scan or index; re-read a
  directory when navigated or re-expanded.
- **FR-011**: Open text files read-only; never write to project files; indicate unsupported
  binary or unreadable files.
- **FR-012**: Monitor only files open in a viewer, for every open viewer, and reload them
  automatically on change, including atomic replacement, with monitor cleanup on close.
- **FR-013**: Implement the terminal clipboard contract (conditional Ctrl+C, VTE-native Ctrl+V,
  right-click menu in the terminal, system clipboard, Unicode and multiline). Apply the D-05(2)
  keyboard policy only with VTE focus. Deliver F10 to the focused VTE and keep the GTK menu route
  available elsewhere.
- **FR-014**: Make all tmux operations address the dedicated server and target sessions exactly;
  never use the default server, never `kill-server` as shutdown, never destroy sessions on last
  detach.
- **FR-015**: Report actionable errors for unavailable directories, missing dependencies,
  session creation/attachment failures, configuration write failures, and unreadable files;
  isolate failures so unrelated sessions keep running.
- **FR-016**: Keep long-running filesystem and subprocess work off the GTK main thread; use
  bounded scrollback and release viewer resources and monitors on close.
- **FR-017**: Implement no capability outside the source specification's §1.1 and no item from
  its §1.2; obtain approval before any new product decision.

### Key Entities

- **Group**: ordered, named collection of projects; no filesystem meaning.
- **Project**: stable identity, display name, absolute directory path; owns an ordered list of
  terminals; moving/renaming changes metadata only.
- **Terminal**: stable identity, display name, owning project, derived tmux session name,
  current session state (live, attached, detached, ended, unknown/stale).
- **Configuration**: one JSON document holding groups, projects, display order, terminal
  identities/names/associations; no credentials, prompts, process memory, or source copies.
- **Open Viewer**: project, file path, monitor handle, read-only content buffer; ephemeral, not
  persisted across restarts.

## Success Criteria

- **SC-001**: Nine independent sessions across three projects can run concurrently, each rooted
  in its project directory, with no cross-interruption (source §10 B1–B3).
- **SC-002**: After GUI close, crash, or kill, reconnection attaches to the same sessions with
  the same foreground process identities; a waiting program accepts input (source §10 C1–C3).
- **SC-003**: A tmux server loss leaves groups and projects intact and never produces a false
  recovery claim (source §10 C7).
- **SC-004**: Clipboard and keyboard acceptance use real input in the integrated Ubuntu app.
  Report D1–D7 on the tested backend and D8 separately on X11 and native Wayland.
- **SC-005**: Open files reload automatically after normal saves and atomic replacement, and
  closed viewers leave no monitor active (source §10 E3–E5).
- **SC-006**: No project scan, index, or project-wide watcher is created for an unexpanded
  large tree (source §10 E7).
- **SC-007**: A malformed configuration is reported and preserved, and a missing dependency is
  reported rather than failing silently (source §10 F2, F4).
- **SC-008**: The verification report states environment, tests run, results, and tests not run,
  distinguishing verified from assumed behaviour.

## Out of Scope

Agent integrations, launch templates, provider APIs, subscription/model management, status
inference, orchestration, prompt dispatch, task queues, SSH/remote execution, Git integration or
worktrees, indexing, semantic search, LSP, autocomplete, code editing, image previews, database
server, custom daemon, cloud service, reboot or tmux-server recovery, Windows/macOS builds, and
portability frameworks (source §1.2).

## Assumptions

- The user runs an Ubuntu desktop session with tmux, Python 3, PyGObject, GTK 3, and VTE
  installed; ATerm runs as the normal user.
- The user's shell environment already provides any CLI agent; ATerm does not install or
  configure agents.
- All documentation and specifications are in English.
