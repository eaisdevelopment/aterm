# Tasks: ATerm MVP

**Input**: Design documents from `specs/001-aterm-mvp/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`
**Tests**: Unit tests are included because `plan.md` specifies pytest coverage for display-free
logic. The specification's §10 acceptance tables A–F are mandatory and must be run manually on
the integrated application with real input; they are not optional tests.
**Organization**: Tasks are grouped by user story so each story is an independently testable
increment.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: `US1`–`US6` from `spec.md`
- Every task names an exact file path.
- Constrained data fields are cited as `data-model.md` → `Entity.field`; the canonical constraint
  lives there and in `contracts/config.schema.json`, not in this list.

## Path Conventions

Flat package at the repository root (`aterm/`), system interpreter, `bin/aterm` launcher,
`tests/unit/`, `tests/acceptance/`. No `src/`, no pyproject/venv (PEP 668; see `plan.md`).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Create the runnable package shell and test/acceptance scaffolding.

- [x] T001 Create the flat package and entry point in `aterm/__init__.py` and `aterm/__main__.py`: `gi.require_version("Gtk","3.0")` and `gi.require_version("Vte","2.91")` before any `gi.repository` import, then hand off to `aterm.app.main()`. (GTK 4.14 is also installed; importing Gtk first would load it.)
- [x] T002 [P] Create the desktop launch path in `bin/aterm` (resolve itself with `readlink -f`, set `PYTHONPATH` to the repo root, `exec /usr/bin/python3 -m aterm "$@"`) and `packaging/aterm.desktop.in` with `Terminal=false`, `Icon=utilities-terminal`, `Categories=Utility;TerminalEmulator;`, and an `@REPO@/bin/aterm` Exec placeholder.
- [x] T003 [P] Create `tests/unit/test_smoke.py`, `tests/acceptance/README.md`, and `tests/acceptance/results.md`; confirm `python3 -m pytest -q` runs with no display.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core model, configuration, tmux wrapper, dependency checks, dialogs, and the window
shell. **No user story starts until this phase is complete.**

- [x] T004 Implement the persisted data structures in `aterm/model.py`: `Group`, `Project`, `Terminal`, `AppState`, with stable identities and ordered children per `data-model.md` → `Group.id`, `Group.name`, `Project.id`, `Project.name`, `Project.path`, `Terminal.id`, `Terminal.name`, `Terminal.session_name`. Keep runtime liveness out of these persisted structures.
- [x] T005 Implement configuration in `aterm/config.py`: XDG path with an absolute-path guard, load/validate, missing-file = empty state, invalid/unreadable file reported and preserved, atomic write (`mkstemp` in the same directory, flush, `fsync`, `os.replace`), identity allocation, and deterministic session-name derivation per `data-model.md` → `Group.projects`, `Project.terminals`, `Terminal.session_name` and the "Configuration invariants" section. Depends on T004.
- [x] T006 [P] Implement the tmux wrapper in `aterm/tmux.py`: resolve `shutil.which("tmux")` with common-path fallback, verify `tmux -V` under a timeout, and build argv arrays for create (`-L aterm -f /dev/null new-session -d -s S -c D`), probe (`has-session -t =S`), discovery (`list-sessions -F #{session_name}`), attach, and kill (`kill-session -t =S`) per `contracts/tmux-operations.md`; run metadata calls asynchronously off the GTK thread.
- [x] T007 [P] Implement startup checks in `aterm/deps.py`: `gi` import, Gtk 3.0 / Vte 2.91 version pins, `Gtk.init_check()`, and tmux presence/`-V`, each with an actionable stderr message and exit 1 per `research.md` §6 D3.
- [x] T008 [P] Implement reusable modal helpers in `aterm/dialogs.py`: terminal-close confirmation (names the session and its processes, default Cancel), error dialog, and rename dialog (`Gtk.Entry`, select-all, reject empty), using `modal=True`, `destroy_with_parent=True`.
- [x] T009 Build the application shell in `aterm/app.py`: a `Gtk.Application` with a stable valid id and `HANDLES_COMMAND_LINE`, one `Gtk.ApplicationWindow`, an outer horizontal `Gtk.Paned` and a left vertical `Gtk.Paned`, with placeholder navigator/file/workspace widgets. No terminal state persistence or tmux kill in `shutdown`/`destroy`. Depends on T004, T005, T007.
- [x] T010 [P] Add display-free unit tests in `tests/unit/test_model.py` and `tests/unit/test_config.py`: identity stability, session-name derivation and charset, ordering, missing/invalid config preservation, atomic-replace behaviour (inode change/no temp leftovers).
- [x] T011 [P] Add display-free unit tests in `tests/unit/test_tmux.py` and `tests/unit/test_deps.py`: argv construction and `=` targeting, absent-server rc 1 handling, dependency-check failure messages. Depends on T006, T007.

**Checkpoint**: Foundation ready — user stories can begin.

---

## Phase 3: User Story 1 — Independent terminals per project (Priority: P1) 🎯 MVP

**Goal**: Add projects, create multiple terminal tabs per project, and switch tabs/projects without
interrupting any process.

**Independent Test**: Create three terminals in each of three projects; verify nine independent
sessions on `tmux -L aterm list-sessions`, each with the correct project root as cwd, and that
`cd`/long-running commands in one terminal do not affect the others.

- [x] T012 [P] [US1] Implement `aterm/navigator.py` with a `Gtk.TreeView`/`Gtk.TreeStore` (kind, stable id, display name), single selection, and a `select_function` that rejects group rows, keyed by `data-model.md` → `Group.id` and `Project.id`.
- [x] T013 [P] [US1] Implement `aterm/workspace.py`: a `Gtk.Stack` page per project containing a `Gtk.Notebook`; custom tab labels with an ellipsized label and a close button; show/hide pages without destroying them; key pages by stable project id; label text from `data-model.md` → `Terminal.name`.
- [x] T014 [P] [US1] Implement `aterm/terminal.py`: one `Vte.Terminal` per tab, `spawn_async` with the verified 11 positional arguments, absolute tmux path, `envv=None`, `child-exited` decoding with `os.waitstatus_to_exitcode`, explicit `grab_focus`, and teardown handler guards per `contracts/terminal-interaction.md`; identify the tab by `data-model.md` → `Terminal.id`.
- [x] T015 [US1] Implement the add-project flow in `aterm/navigator.py`/`aterm/app.py`: `Gtk.FileChooserNative` in `SELECT_FOLDER`, reject non-directories, persist a `Project` with display name and absolute path per `data-model.md` → `Project.path` and `Project.name`, and place it in the default/first group. Depends on T012.
- [x] T016 [US1] Implement terminal creation orchestration in `aterm/app.py`: verify the directory, allocate/persist the identity and association, create the session, post-check with `has-session`, then create the tab and attach — in that order per `data-model.md` §4.1 and `contracts/tmux-operations.md`; use `data-model.md` → `Terminal.session_name` and `Project.terminals`.
- [x] T017 [US1] Add the persistent `+` terminal button in `aterm/app.py` above the workspace (not `Gtk.Notebook.set_action_widget`), sensitive only when a project is selected, wired to T016; in `aterm/workspace.py`, switch tabs/projects by hiding pages and explicitly focusing the active terminal. Depends on T013, T016.
- [x] T018 [US1] Implement actionable failure handling for creation/attachment in `aterm/app.py`/`aterm/dialogs.py`: no live terminal is shown or recorded on failure, unrelated sessions keep running, and the error names the failed operation.
- [x] T019 [P] [US1] Add unit tests in `tests/unit/test_create_flow.py`: create-order (persist before session), argv shape, duplicate-session rejection, and session-name uniqueness/charset.
- [x] T020 [US1] Run acceptance B1, B2, B3, B5, B6, and B7 from `quickstart.md` on the integrated app (B4 only if the real Claude Code/Codex installs are authenticated; otherwise record it as outstanding; run B7 with an isolated `TMUX_TMPDIR` or explicit permission); record evidence, environment, and display server in `tests/acceptance/results.md`. — B1–B7 PASS, including interactive Codex and Claude Code runs (tests/acceptance/results.md)

**Checkpoint**: US1 fully functional — this is the MVP.

---

## Phase 4: User Story 2 — Sessions survive GUI exit and restart (Priority: P1)

**Goal**: Closing, crashing, or killing the GUI leaves sessions running; restart attaches to the
same processes; a detached or ended session is shown truthfully.

**Independent Test**: Compare session names and foreground process identities before and after a
normal close, a crash, and a forced kill; confirm a waiting program accepts input after restart
and that an ended session is never called "recovered".

- [x] T021 [P] [US2] Implement startup reconciliation in `aterm/app.py`/`aterm/tmux.py`: one `list-sessions -F '#{session_name}\t#{pane_dead}'` off the GTK thread, match persisted terminals by `data-model.md` → `Terminal.session_name`, create a tab for every persisted terminal (live sessions attach; absent or `pane_dead=1` shows an ended tab), and treat rc 1 as no server without erasing metadata.
- [x] T022 [US2] Enforce persist-before-create with a confirmed atomic write in `aterm/app.py`/`aterm/config.py`; if the write fails, abort before `new-session`. Verify on restart that a session created just before a kill remains associated.
- [x] T023 [US2] Implement detached/ended presentation in `aterm/terminal.py`/`aterm/workspace.py`: on any `child-exited`, query pane_dead-aware discovery; live → **detached** with a Reattach action (new client, same session); absent or `pane_dead=1` → **ended tab**; query error → **unknown** with retry. Never auto-reattach or launch a replacement shell. Uses `contracts/terminal-interaction.md` and `contracts/tmux-operations.md`.
- [x] T024 [US2] Audit and harden GUI-exit paths in `aterm/app.py`: no tmux kill or state persistence in `shutdown`, `delete-event`, `destroy`, or `atexit`; disconnect handlers before widget destruction; only attachment clients may end.
- [x] T025 [P] [US2] Add unit tests in `tests/unit/test_reconnect.py`: live/absent/dead-pane matching, rc 1 handling, exit-state disambiguated by pane_dead-aware discovery, unknown-on-query-error, ended-tab and detached-state transitions.
- [x] T026 [US2] Run acceptance C1–C7 and F1, plus supplemental S1/S2 from `quickstart.md`; compare session names and foreground PIDs and record results in `tests/acceptance/results.md`. — C1–C7 and F1 PASS (C1–C5 owner-run on Wayland; C6/C7 automated on X11); S1/S2 passed

**Checkpoint**: US1 and US2 both work independently; persistence is truthful.

---

## Phase 5: User Story 5 — System clipboard in the terminal (Priority: P1)

**Goal**: Conditional Ctrl+C, VTE-native Ctrl+V, and a right-click Copy/Paste menu on the real
system clipboard, scoped to the focused terminal.

**Independent Test**: On the real Ubuntu desktop with real keyboard and mouse, exercise selection,
conditional Ctrl+C, Ctrl+V, the context menu, multiline/Unicode paste, and Ctrl+C/Ctrl+V in
ordinary GTK fields; report the display server tested.

- [x] T027 [US5] Implement `key-press-event` on each `Vte.Terminal` in `aterm/terminal.py`: Ctrl+C with `get_has_selection()` → `copy_clipboard_format(Vte.Format.TEXT)` and consume; without selection → return `False` to forward `0x03`; Ctrl+V → `paste_clipboard()` and consume. Use `Gdk.keyval_to_lower`, skip Ctrl+Shift and Alt/Meta. Per `contracts/terminal-interaction.md`.
- [x] T028 [US5] Build the per-terminal `Gtk.Menu` in `aterm/terminal.py` with Copy/Paste calling the same handlers, install it with `set_context_menu(menu)`, and update Copy sensitivity from `selection-changed`; never copy without a selection. Depends on T027.
- [x] T029 [US5] Audit shortcut scoping in `aterm/app.py`/`aterm/terminal.py`: no window/application accelerators for Ctrl+C/V; `Gtk.Entry` and the read-only viewer keep normal behaviour; the active terminal receives focus after every switch. Amended by UI-01: "every switch" means a switch the user made — a click, Enter, an opened file or a new terminal; browsing the tree with the arrow keys leaves focus in the tree.
- [ ] T030 [US5] Run acceptance D1–D7 from `quickstart.md` on the real Wayland desktop; record the display server and that X11/XWayland was not used, or run and report it separately, in `tests/acceptance/results.md`. — D1–D7 PASS on X11/Xvfb with XTEST-injected input and a separate `xclip` client; the Constitution V physical keyboard/mouse requirement and Wayland path remain outstanding

**Checkpoint**: All three P1 stories are complete and independently verified.

---

## Phase 6: User Story 3 — Organise projects into groups (Priority: P2)

**Goal**: Named groups, project membership, renaming, reordering, and moving projects — metadata
only, never touching disk or restarting sessions.

**Independent Test**: Create groups and projects, reorder and move them, restart, and verify the
hierarchy while confirming no files or ATerm files were created inside project directories.

- [x] T031 [P] [US3] Implement group operations in `aterm/model.py`/`aterm/config.py`: create/rename/reorder groups and move projects between groups, preserving `data-model.md` → `Group.id`, `Group.name`, and `Group.projects` order; removal deletes only the ATerm entry.
- [x] T032 [US3] Implement navigator actions and dialogs in `aterm/navigator.py`/`aterm/dialogs.py`: add/rename group, rename project, Move Up/Down, move between groups, remove project; block selection changes during rebuilds and reselect by stable id. Depends on T031.
- [x] T033 [US3] Persist every metadata change immediately and verify invariants in `aterm/config.py`: no file writes into project roots, no session restart or identity change on rename/move, and ordered `data-model.md` → `Group.projects` / `Project.terminals`. Depends on T031.
- [x] T034 [US3] Run acceptance A1–A5 from `quickstart.md`, add group invariants to `tests/unit/test_groups.py`, and record results in `tests/acceptance/results.md`.

**Checkpoint**: Group/project organisation works without touching files or sessions.

---

## Phase 7: User Story 4 — Inspect project files without an IDE (Priority: P2)

**Goal**: Lazy directory browsing, read-only text viewers, and automatic reload of open files,
including atomic replacement.

**Independent Test**: Create and modify files from a terminal, re-expand their directory, and
verify discoverability and automatic viewer reload without restarting ATerm.

- [x] T035 [P] [US4] Implement the lazy file tree in `aterm/files.py`: `Gtk.TreeView`/`Gtk.TreeStore` rooted at `data-model.md` → `Project.path`, placeholder children for expanders, re-read on every `row-expanded` off the GTK thread, non-following symlink rows, error children, and stale-result dropping.
- [x] T036 [P] [US4] Implement the read-only viewer in `aterm/viewer.py`: `Gtk.TextView` in a `Gtk.ScrolledWindow`, open `data-model.md` → `OpenViewer.path` as strict UTF-8, and show deleted/permission/directory/binary errors without closing the tab or affecting terminals.
- [x] T037 [US4] Implement monitoring in `aterm/viewer.py`: one parent-directory monitor with `WATCH_MOVES`, exact-path filter (including `other_file`), per-viewer debounce, async re-read by path, byte comparison, scroll capture/restore, and cancel/disconnect/recreate lifecycle, per `contracts/file-monitoring.md` and `data-model.md` → `OpenViewer.monitor`, `OpenViewer.last displayed bytes`, `OpenViewer.scroll anchor`. Depends on T036.
- [x] T038 [P] [US4] Add unit tests in `tests/unit/test_monitor.py`: exact-path filtering (temp files ignored), path-loss vs replacement classification, debounce coalescing, byte-equality no-op, and UTF-8 decoding errors.
- [x] T039 [US4] Run acceptance E1–E7 from `quickstart.md` on the integrated app; record results in `tests/acceptance/results.md`.

**Checkpoint**: File browsing/viewing works with no indexing or project-wide watcher.

---

## Phase 8: User Story 6 — Switch projects without losing workspace state (Priority: P2)

**Goal**: Switching away and back preserves terminal and file tabs; the file tree and workspace
always refer to the same project.

**Independent Test**: Open terminals and files in two projects, switch repeatedly, and verify tab
retention and tree/workspace alignment.

- [x] T040 [US6] Complete selection coupling in `aterm/app.py`/`aterm/workspace.py`: one `current_project_id`, stack pages keyed by `data-model.md` → `Project.id`, blank placeholder when nothing is selected, and no page removal on switch. Depends on T013, T035.
- [x] T041 [US6] Implement switch behaviour in `aterm/app.py`/`aterm/navigator.py`: re-root the file tree for the selected `Project.id`, restore the project's current tab, focus the active terminal or viewer, and never touch sessions. Depends on T040. Amended by UI-01: focus moves only for a user-initiated switch, not for keyboard cursor movement in the tree.
- [x] T042 [US6] Run the US6 scenarios from `spec.md` plus the A2/B6 interplay from `quickstart.md`; record results in `tests/acceptance/results.md`.

**Checkpoint**: All user stories are functional and independently testable.

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Delivery, audit, and the mandatory verification report.

- [x] T043 [P] Write `README.md` with Ubuntu prerequisites, `bin/aterm`/`python3 -m aterm` launch instructions, test commands, and the isolated-test recipe; update `AGENTS.md` and `CLAUDE.md` with the actual install/run/test commands.
- [x] T044 [P] Implement `bin/install-desktop`: substitute `@REPO@` in `packaging/aterm.desktop.in`, install to `~/.local/share/applications/aterm.desktop`, run `desktop-file-validate` and `update-desktop-database`. — implemented; four tests; the rendered entry validates cleanly
- [x] T045 [P] Audit error handling and messages across `aterm/deps.py`, `aterm/config.py`, `aterm/tmux.py`, `aterm/files.py`, `aterm/viewer.py` against FR-015: actionable, contained, and never a false success/recovery claim. — one fix: a cancelled viewer read is ignored instead of reported as an error
- [x] T046 [P] Audit threading/resources across `aterm/config.py`, `aterm/tmux.py`, `aterm/files.py`, `aterm/viewer.py`: no blocking filesystem reads or subprocess waits on the GTK main thread, bounded VTE scrollback, monitor/read cancellation on close, and no project indexing/watcher. — explicit 5,000-line VTE scrollback; audit found no main-thread blocking reads or subprocess waits
- [ ] T047 Run the full acceptance suite A–F plus supplemental S1–S3 from `quickstart.md` and write `docs/verification-report.md`: environment, display server tested, per-test results, tests not run and why, session names/PIDs for C1–C3, verified vs assumed, and measured resource use without inventing a budget. — report written; F3 and physical-input evidence remain outstanding
- [x] T048 Perform the Constitution compliance review against `.specify/memory/constitution.md` and record it in `docs/verification-report.md`: confirm no §1.2 feature exists, no project writes, no default-server access, no `kill-server`, no session destruction on detach, and no numeric budget presented as acceptance.
- [x] T049 Run the full display-free unit suite with `python3 -m pytest -q tests/unit` and fix failures; confirm the repository contains no probe logs, stray sockets, or project-directory artifacts.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: depends on Setup — **blocks all user stories**.
- **User Stories (Phases 3–8)**: depend on Foundational.
  - **US1** is the MVP and is the first story.
  - **US2** depends on US1 (tabs, terminal lifecycle).
  - **US5** depends on US1 (the terminal widget and focus).
  - **US3** depends on US1 (navigator/selection); it extends the tree with groups.
  - **US4** depends on US1 (workspace/selected project).
  - **US6** depends on US1 and US4 (file tabs + workspace pages).
- **Polish (Phase 9)**: depends on all stories selected for delivery.

### User Story Dependencies

- **US1 (P1)**: no story dependency after Foundational.
- **US2 (P1)**: integrates with US1; independently testable once US1 exists.
- **US5 (P1)**: integrates with US1; independently testable with real input.
- **US3 (P2)**: integrates with US1; metadata-only, independently testable.
- **US4 (P2)**: integrates with US1; independently testable.
- **US6 (P2)**: integrates with US1 and US4.

### Within Each Story

- Core model/tmux/config first, then terminals/workspace, then UI wiring, then error handling.
- Unit tests may be written alongside the logic they cover; acceptance tasks come last.
- Manual acceptance tasks require the real desktop and real input; do not substitute headless
  results.

### Parallel Opportunities

- Setup: T002 and T003.
- Foundational: T006, T007, T008, T010, T011 (different files); T004 → T005 and T009 are ordered.
- US1: T012, T013, T014 in parallel; T015/T016/T017 are ordered; T019 can run alongside T018.
- US2: T021 and T025 in parallel with T022–T024.
- US3: T031 first, then T032/T033; T034 last.
- US4: T035 and T036 in parallel; T037 depends on T036; T038 parallel with T039.
- Polish: T043–T046 in parallel; T047–T049 last.

---

## Parallel Example: User Story 1

```bash
# Three independent files can start together after Foundational:
Task: "Implement navigator TreeView/TreeStore in aterm/navigator.py"        # T012
Task: "Implement workspace Stack/Notebook in aterm/workspace.py"            # T013
Task: "Implement TerminalTab VTE spawn in aterm/terminal.py"                # T014
```

## Parallel Example: User Story 4

```bash
Task: "Implement lazy file tree in aterm/files.py"                          # T035
Task: "Implement read-only viewer in aterm/viewer.py"                       # T036
```

---

## Implementation Strategy

### MVP First (US1)

1. Complete Setup + Foundational.
2. Complete US1 (T012–T020).
3. **STOP and VALIDATE**: run B1/B2/B3/B6 independently; confirm nine sessions and correct cwds.
4. Demo the terminal workspace.

### Incremental Delivery

1. Foundation → US1 (MVP) → validate.
2. US2 (persistence) → validate C1–C7/S1–S2; this is where the product's defining promise is proven.
3. US5 (clipboard) → validate D1–D7 on the real desktop.
4. US3 (groups) → validate A1–A5.
5. US4 (files) → validate E1–E7.
6. US6 (workspace switching) → validate retention/alignment.
7. Polish → full acceptance report.

US1, US2, and US5 are all P1 and all required by the specification's definition of done, even
though US1 is the smallest demoable increment.

### Parallel Team Strategy

After Foundational, one developer can take US1 while another prepares the acceptance harness and
display-free tests. Once US1 lands, US2 and US5 can proceed in parallel (different concerns but
both touch `aterm/terminal.py`, so coordinate or serialize the edits). US3, US4, and US6 can then
be taken in parallel by separate developers.

---

## Notes

- `[P]` means different files and no incomplete dependency; do not parallelize tasks that edit the
  same file.
- Acceptance tasks are **manual** on the integrated app with real keyboard/mouse. This machine has
  no Xvfb, xdotool, or clipboard tooling, and the default session is Wayland; report the display
  server actually exercised.
- The three approved decisions are implemented in US2: `-f /dev/null` isolation, detached state
  with Reattach, and ended tabs.
- Commit after each task or logical group. Do not claim a story complete until its independent
  test and the relevant acceptance rows have been run.
