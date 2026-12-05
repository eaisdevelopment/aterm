<!--
Sync Impact Report
- Version change: 2.6.0 → 2.7.0 (2026-12-05)
- Reason: owner approved opt-in AgentMonitor F01–F22 and read-only Supervisor telemetry for 1.3.
- Modified principle: I. Adds an explicit scope exception for the isolated monitoring service
  and its GTK/browser consumers. Principles II–V and agent-neutral terminal launch still apply.
- Alignment: docs/specification/ATerm_MVP_Specification.md and specs/017-application-monitoring.
- Version change: 2.3.0 → 2.4.0 (2026-12-02)
- Reason: D-06(a) approved tmux-owned bounded pane history alongside ordinary emulator scrollback.
- Modified principle: II. The live terminal stays on the real VTE PTY. The dedicated tmux server's
  bounded history can be shown through copy mode, with no application-owned output archive.
- Follow-up: ship the keyboard and wheel routes in order under spec 009.
- Version change: 2.1.0 → 2.2.0 (2026-11-30)
- Reason: the owner approved automating the clipboard acceptance rows. Principle V required
  "real keyboard and mouse input", which no tool can provide on the owner's behalf; synthetic
  input on the native display path is now accepted, provided the mechanism is named honestly.
- Modified principles: V. Input must reach the application on the display path it actually runs
  on; physical input or native-path injection both qualify. Synthetic runs must name the
  mechanism and display server, must not be called physical, and must leave unexercised rows open.
- Unchanged: the prohibitions (library documentation, widget demo, mocked PTY, pipe substitute,
  non-terminal paste), the clipboard contract itself, and the reporting duty.
- Follow-up: none.
- Version change prior: 2.0.0 → 2.1.0 (2026-11-30)
- Reason: the owner approved the application's "quit and close all sessions" action, which the
  2.0.0 text of principle II forbade (it permitted ending a session only by closing that
  session's own tab). This is materially expanded guidance, so it is a MINOR change.
- Modified principles: II. The termination clause now admits a second confirmed action, a bulk
  close, guarded by the conditions listed in the principle: a dialog naming every session and
  its processes, per-session exact-match kills, no `kill-server`, entries retained for sessions
  that survive, already-ended sessions counted as closed, failures reported, and unsaved viewer
  edits resolved first.
- Unchanged: every other clause of principle II, including ownership of lifetime by tmux, exact
  targeting, no `kill-server`, and no destruction on last-client detach.
- Follow-up: none.
- Version change prior: 1.0.0 → 2.0.0 (2026-11-27)
- Reason: the project owner approved in-app file editing, which redefines principle IV. A
  redefinition is a MAJOR change under the versioning rule below.
- Modified principles: IV renamed "Project Data Is Unmodified Except by Explicit Save,
  Unindexed, and Failures Are Contained". Writes are now permitted only through an explicit
  user save from an already-open viewer, must be atomic and permission-preserving, must refuse
  saves of files that did not decode as UTF-8, and must never discard unsaved edits when the
  file changes on disk. Automatic reload now applies only to viewers without unsaved edits.
- Unchanged: navigation, grouping and removal still never write; no indexing or recursive scan;
  monitoring still scoped to open viewers; projects remain unindexed.
- Added sections: none
- Removed sections: none
- Follow-up: the ratified specification still lists "code editing" as out of scope in §1.2;
  `specs/003-file-editing/` supersedes that clause for this capability and the specification
  should be reissued to match.
- Version change prior: template → 1.0.0 (initial ratification)
- Modified principles (1.0.0): five template placeholders replaced by
  I. Closed, Agent-Neutral Product Scope
  II. tmux Owns Terminal Lifetime; the GUI Only Attaches
  III. Durable, Truthful State: Persist Before Create, Reconnect Never Replace
  IV. Project Data Is Read-Only, Unindexed, and Failures Are Contained
  V. Mandatory Interactions Are Proven on the Real Integrated App
- Added sections: Technical and Interface Constraints; Development Workflow and Quality Gates
- Removed sections: none
- Follow-up TODOs: none
-->

# ATerm Constitution

## Core Principles

### I. Closed, Agent-Neutral Product Scope

The MVP product is exactly the required capabilities of §1.1 as detailed by the required
behaviours in §3–§8: named groups, directory-backed projects, independent terminal tabs per
project, session survival across tab and project switches and across GUI exit or kill,
reconnection on restart, read-only text viewing with automatic reload, standard clipboard
interaction, the operator-enabled terminal activity dashboard in spec 015, terminal
ownership and recovery in spec 010, and operator-set terminal marks in spec 007.

- A capability, control, setting, workflow, or code path without authority in §1.1, the
  required behaviours in §3–§8, or an explicitly approved specification MUST NOT be
  implemented, stubbed, hidden behind a flag, or added "for later".
- The §1.2 exclusions are refused product categories, not a deferred backlog: no agent-specific
  integrations, agent launch templates, AI provider APIs, model or subscription management,
  agent status inference, automated orchestration, prompt dispatch, task queues, SSH or remote
  execution, Git integration or worktrees, project indexing, semantic search, LSP, autocomplete,
  code editing, image previews, database server, custom background daemon, or cloud service.
  There is no recovery after a reboot or tmux-server loss, no Windows or macOS build, and no
  portability framework.
- The opt-in 1.3 monitoring feature in [spec 017](../../specs/017-application-monitoring/spec.md)
  has a limited exception to the exclusions on provider APIs, subscription observation and a local
  service. Its approved scope is read-side provider identity, quota and billing, a user-managed
  monitoring registry, observation and alert history, authenticated monitoring interfaces and
  read-only ATerm application telemetry for Supervisor. It has independent local data and provider
  profiles. It MUST NOT control installed agents, inject terminal input, start or stop existing
  terminal processes, or infer agent progress. The normal terminal remains usable when the
  monitoring service is disabled, absent, or offline.
- ATerm MUST avoid project indexing, code analysis, and unnecessary background processing.
  Required GIO monitoring of open files and necessary asynchronous or worker execution are in
  scope; the prohibition is on unnecessary work, not on every background mechanism.
- The dashboard observes attached terminal text changes and operator Enter timestamps for
  selected terminals. Its labels describe elapsed time. The operator interprets those observations.
  Terminal text and input stay local and are excluded from settings and logs.
- A layout load retains ownership of live or unverified terminals it leaves out of view, up to
  the configured schema's limit of 256. The operator can show a retained terminal or explicitly
  adopt an existing session on ATerm's dedicated server. Recovery persists the chosen project
  association before attachment. Bulk close applies to the current visible layout.
- Terminal marks represent the operator's choices. Marking and clearing update terminal metadata.
  Listing and visiting marks use the visible layout and existing terminal tabs.
- Build only on the agreed stack and components. MUST NOT add a second terminal backend, a
  plugin or extension system, an alternate configuration store, a database server, a
  portability layer, or an abstraction justified only by hypothetical future platforms.
  Separating configuration logic from widget code is ordinary organisation and MUST NOT be
  generalised into multi-backend abstraction.
- Terminals are plain user shells: the user's ordinary shell, the project root as initial
  directory, and the user's normal PATH and shell startup configuration. MUST NOT hard-code
  Claude Code, Codex, or any agent executable, and MUST NOT add an agent selector, launch
  template, or command-template dialog. The user may `cd` inside the shell; ATerm MUST NOT add
  a working-directory selector or persist the shell's current directory as a product feature.
- A new product decision, user-facing feature, or behaviour not stated in the specification
  MUST be presented with its rationale and explicitly approved before implementation. Latitude
  for implementation mechanics (the illustrative JSON schema, exact VTE and tmux arguments,
  error-handling safeguards, code organisation) MUST NOT be read as authority to change product
  behaviour, and approval for one addition MUST NOT be generalised to related additions.

**Rationale**: The objective is a small, reliable application delivered quickly, and the
specification forbids features added because they might be useful later. Each excluded category
would pull in IDE-style indexing, third-party agent lifecycle, or service infrastructure that
ATerm exists to avoid.

### II. tmux Owns Terminal Lifetime; the GUI Only Attaches

The GUI process owns presentation and VTE attachment clients. The dedicated tmux server owns
the persistent sessions. A session's lifetime MUST NOT depend on its VTE widget, its tab, the
selected project, or the GUI process.

- Every ATerm tmux operation MUST address the dedicated server named `aterm`. ATerm MUST NOT
  use, modify, or terminate the user's default tmux server or normal tmux configuration, MUST
  NOT run `kill-server` as its shutdown operation, and MUST NOT enable any policy that destroys
  a session when its last client detaches.
- Each terminal tab MUST correspond to exactly one independent tmux session with its own shell
  and PTY. Tabs MUST NOT share a shell or PTY. Each tab MUST support full-screen TUI programs,
  Unicode, control sequences, streaming output, and resizing.
- Sessions MUST be named from stable internal terminal identities, never from project names or
  filesystem paths. Destructive operations MUST target sessions exactly, using tmux exact-match
  semantics, and MUST NOT rely on prefix matching. tmux subprocesses MUST be invoked with
  argument arrays, not interpolated shell strings.
- ATerm MUST NOT terminate a terminal session except through one of two confirmed actions:
  the close of that session's tab, which MUST terminate only that session; or the explicit
  bulk close offered by the application's own menu, which MUST satisfy every condition below.
  Normal shell exit, external termination, and loss of the tmux server are accepted limits of
  persistence, not ATerm actions; ATerm MUST NOT suppress them or silently restart a session.
- A bulk close is permitted only when all of the following hold: the user confirms a modal
  dialog that names every session to be ended and the processes running in those sessions; each
  session is terminated individually with exact-match targeting, never with `kill-server`; a
  session that does not terminate keeps its persisted entry so it remains reachable; a session
  already absent counts as closed rather than as a failure; failures are reported rather than
  presented as success; and unsaved viewer edits are resolved through the normal
  save/discard/cancel prompt before anything is destroyed. The bulk action MUST NOT touch
  sessions on any other tmux server.
- Terminal persistence MUST NOT depend on a graceful GTK shutdown handler or on saving state at
  exit. On ordinary GUI close, a GUI crash, or a forced kill, the `aterm` server and every live
  session MUST remain running; only attachment clients may be detached or terminated.
- Interaction MUST use a real PTY through VTE. MUST NOT substitute subprocess stdout/stderr
  pipes, a shared shell, a web terminal, or periodic `capture-pane` snapshots for live
  attachment. Resizing the window or pane MUST update the PTY size so the attached session and
  foreground program receive correct dimensions.
- Terminal output MUST use bounded scrollback provided by VTE or bounded pane history provided
  by the dedicated tmux server. tmux copy mode MAY show its own history through the real VTE PTY.
  ATerm MUST NOT accumulate unbounded terminal logs or output copies in application memory.

**Rationale**: The defining promise is that terminals, and the programs running in them,
survive the GUI. Anything that ties session lifetime to widgets, or that fakes a terminal,
breaks that promise. (§2, §5)

### III. Durable, Truthful State: Persist Before Create, Reconnect Never Replace

- Configuration MUST live in one local JSON file in the XDG configuration directory (for
  example `~/.config/aterm/config.json`), outside every project directory, and MUST be written
  when each relevant change occurs, never deferred to application exit.
- Every write MUST replace the file atomically, so a crash leaves either the previous complete
  file or the new complete file. The file MUST contain only the hierarchy, display order,
  identities, paths, names, and terminal associations needed to reconstruct state; it MUST NOT
  store agent prompts, credentials, subscriptions, process memory, or copies of project source
  files.
- Before creating a tmux session, ATerm MUST allocate the terminal identity, persist it with
  its project association, and confirm that the write succeeded. If the association cannot be
  stored, the session MUST NOT be created. If creation fails after the association is stored,
  the failure MUST be reported and no live session recorded or shown.
- On startup ATerm MUST load the persisted state, discover live sessions on the `aterm` server,
  match them to persisted terminal identities, and attach to the existing sessions. Reconnection
  MUST NOT launch a replacement shell or agent.
- A session that has ended, or a tmux server that is absent, MUST NOT be presented as
  recovered, restored, or running. ATerm MUST show an ended or unavailable state, or remove the
  stale association (§5.6). A missing tmux server MUST NOT erase groups or projects (§8).
- A missing configuration file on first launch means an empty project list. An unreadable,
  malformed, or otherwise invalid configuration MUST be reported and preserved; it MUST NOT be
  silently overwritten, truncated, or replaced with an empty one.
- A terminal tab MUST have a display name and an explicit close action. Renaming a tab MUST NOT
  change its session identity. Closing a tab is destructive and MUST require confirmation that
  names the session and its running processes; cancel leaves everything unchanged, confirm ends
  only that session, and a failed termination MUST be reported rather than shown as success.

**Rationale**: A GUI can die at any instant. Persisting the association before the process
exists, and attaching only to what actually survives, is the only way to avoid orphaned
sessions and false "recovery" claims. (§4, §5.4, §5.6, §8)

### IV. Project Data Is Unmodified Except by Explicit Save, Unindexed, and Failures Are Contained

- ATerm MUST NOT create, modify, rename, move, or delete any file or directory inside a project
  root, except through an explicit save the user issues from a viewer that already has that file
  open. Navigation, selection, grouping, monitoring, automatic reload, and shutdown MUST NOT
  write to project files.
- A save MUST be atomic: write a temporary file in the same directory, flush it, then replace
  the target. It MUST preserve the existing permission bits, MUST NOT change contents when
  nothing changed, and MUST report failure instead of claiming success.
- A viewer whose buffer has unsaved edits MUST NOT have those edits discarded by an external
  change. It MUST indicate that the file changed on disk and MUST let the user choose between
  reloading, saving over the external change, and cancelling.
- A save MUST be refused when the opened contents were not valid UTF-8, or when the file is
  binary or unsupported, so an unknown encoding is never rewritten with substituted characters.
- ATerm MUST NOT write to project files on behalf of an agent or process, and no automatic
  formatting, line-ending conversion, or metadata change may accompany a save.
- Adding, renaming, reordering, moving between groups, and removing a project MUST change only
  ATerm's configuration. Moving a project MUST NOT move files, change its identity or root
  directory, or restart its terminals. Removing a project MUST remove only its ATerm entry,
  MUST leave the directory and files intact, and MUST NOT silently terminate live terminal
  sessions; the MVP may require those sessions to be closed first.
- Directory contents MUST be loaded on demand and re-read when the user navigates or re-expands
  a directory. Adding or selecting a project MUST NOT recursively scan it, and ATerm MUST NOT
  build or maintain an index of files, symbols, source code, Git history, or dependencies.
- GIO monitoring MUST start only for files open in a viewer and stop when that viewer closes,
  for every open viewer, not only the visible tab. If a parent directory must be watched to
  observe atomic replacement, events MUST be filtered to the relevant open file; monitoring
  MUST NOT generalise into directory-level or recursive project watching.
- When an open file changes, its viewer MUST reload automatically while it has no unsaved
  edits. With unsaved edits it MUST keep them and indicate the conflict instead. Reload MUST
  re-read by path, re-establish the monitor if replacement invalidates it, coalesce redundant
  notifications, preserve scroll position where practical, and avoid replacing unchanged content.
  A deletion or temporary access failure MUST be indicated without crashing or affecting
  terminals.
- Inaccessible directories, deleted files, binary or unreadable files, unsupported encodings,
  symbolic-link cycles, missing dependencies, and filesystem errors MUST be reported or
  indicated without crashing the GUI, blocking the GTK main thread, or stopping unrelated
  sessions or projects. An unavailable project directory MUST leave project metadata intact and
  MUST NOT cause existing sessions to be terminated.
- Before creating a terminal, ATerm MUST verify that the selected project's root directory is
  available. Long-running filesystem reads, terminal waits, and unbounded subprocess operations
  MUST NOT run on the GTK main thread; use straightforward asynchronous or worker execution.

**Rationale**: Projects belong to the user and to the tools running inside them. ATerm observes
and organises; it never owns or rewrites project data, and one faulty file or directory must
not take down unrelated work. (§3, §7, §9)

### V. Mandatory Interactions Are Proven on the Real Integrated App

- The terminal clipboard contract is mandatory behaviour, not an enhancement. With terminal
  text selected, Ctrl+C MUST copy that selection to the system clipboard and MUST NOT interrupt
  the foreground process. Without a selection, Ctrl+C MUST forward the ordinary terminal
  interrupt to the foreground program.
- Ctrl+V MUST consume the GUI shortcut and paste actual system-clipboard content through VTE's
  native paste mechanism, handling bracketed paste correctly. Paste MUST NOT be implemented by
  synthesising keypresses or by issuing shell commands, and MUST NOT append a newline that was
  not copied.
- Copy, paste, and the right-click menu MUST operate on the real Ubuntu system clipboard,
  support Unicode and multiline content, and work between terminals, the text viewer, and
  external applications. The right-click menu MUST be usable inside the actual terminal widget.
- Terminal-specific shortcut handling MUST be scoped to the active terminal so that ordinary
  GTK fields and the text viewer retain their normal clipboard behaviour.
- Every mandatory behaviour MUST be established by running the real integrated GTK/VTE/tmux
  application on Ubuntu, driven by input delivered to that application on the display path it
  actually runs on: a physical keyboard and mouse, or synthetic input injected into the same
  native display path (XTEST on X11, uinput/ydotool on Wayland). A library's documented
  capability, an isolated widget demo, a mocked PTY, a pipe-based substitute, or a successful
  paste into a non-terminal field MUST NOT be accepted as evidence.
- When synthetic input is used, the record MUST name the mechanism and the display server, MUST
  NOT be labelled "physical", and MUST list any interaction it could not exercise (for example a
  pointer gesture whose target cannot be located). A row that was not exercised MUST remain open.
- Smaller automated tests MAY supplement this evidence but MUST NOT substitute for it.
- The verification report MUST state the environment and display server tested (X11 or Wayland
  when both are available), the tests performed and their results, and the tests not performed,
  and MUST distinguish verified behaviour from assumptions. Untested environments and
  outstanding external-agent cases MUST be listed as such; compatibility MUST NOT be claimed
  without running the test.
- For reconnection, session names and foreground process identities MUST be compared and
  reported; a new shell that happens to open the same directory is not a successful
  reconnection. If that comparison cannot be made, the report MUST say so.
- The report MUST NOT introduce a numeric memory or performance budget as an acceptance
  threshold, because none was agreed. Measured resource consumption MAY be reported when it was
  actually measured.

**Rationale**: The specification rejects documentation-based confidence. Clipboard behaviour
and process survival are the features most likely to look correct in isolation and fail in the
integrated desktop session. (§6, §10, §11)

## Technical and Interface Constraints

- **Stack**: Python 3, GTK 3 via PyGObject, VTE for GTK 3 (`Vte` 2.91) as the terminal widget, a
  dedicated tmux server for persistence, a local JSON configuration file, and GIO
  `GFileMonitor` for open files. No database is required. These are the only components;
  substitution requires an approved amendment.
- **Target and locality**: Ubuntu Linux is the MVP target. macOS is the next platform and is
  not part of this implementation. All operation is local: no account, network service,
  external API, cloud service, or custom persistent daemon beyond the dedicated user-level
  `aterm` tmux server. Running ATerm as root MUST NOT be necessary.
- **Deployment**: use standard Ubuntu dependencies and ship concise English installation and
  launch instructions. A complex installer or cross-platform packaging pipeline is out of
  scope.
- **Interface**: one primary window with a project navigator (groups, then projects), a file
  tree, and a tabbed workspace, built from native GTK components and resizable panes. No
  dashboard, custom visualisation, or agent-specific widget is required. The `+` action creates
  a plain terminal in the selected project.
- **Selection coupling**: the file tree and workspace MUST always refer to the same selected
  project. Switching projects hides the previous project's workspace without closing its
  sessions or discarding its open terminal or file tabs during the running GUI session;
  returning restores access. Persistence of open file tabs across application restarts is not
  required.
- **File viewing**: open text files in read-only tabs; plain text is sufficient. Syntax
  highlighting, Markdown or image rendering, editing, saving, formatting, and code intelligence
  are out of scope. Arbitrary binary files MUST NOT be rendered as text.
- **Tab actions**: terminal and file tabs each have a visible tab entry and an explicit close
  action; closing a file viewer MUST NOT affect any terminal process.

## Development Workflow and Quality Gates

- **Spec-driven sequence**: work proceeds constitution → specify → clarify (as needed) → plan →
  tasks → implement. Every plan MUST pass a Constitution Check before Phase 0 research and
  re-check after Phase 1 design; each violation MUST be recorded in the plan's Complexity
  Tracking table with the reason the simpler, compliant alternative was rejected. A plan with
  an unjustified violation MUST NOT proceed.
- **Approval gate**: any new product decision or user-facing behaviour not stated in the
  specification requires the project owner's explicit approval, with the decision and its
  rationale presented first.
- **Acceptance evidence**: the §10 acceptance tables A–F define done for behaviour and MUST be
  executed against the integrated application on Ubuntu. Unit or component tests may supplement
  them. A feature is not verified because a library is documented to support it.
- **Scope during implementation**: do not add features beyond the required capabilities, and do
  not read the implementation sequence in §11 as permission to change priorities or deliver
  staged product versions.
- **Language and deliverables**: all project documentation and specifications are written in
  English. Delivery includes working source code, English installation and launch instructions,
  and a verification report that separates verified behaviour from assumptions and names the
  tests not performed.

## Governance

- This constitution supersedes conflicting practices, preferences, and templates. The
  specification governs product requirements; this document governs how compliance is judged,
  and the specification's definitions prevail where wording differs.
- **Amendments**: propose the change in writing with its rationale and the affected principles,
  obtain the project owner's approval, update this file, and increment the version. Record the
  change in a Sync Impact Report at the top of the file for review, and remove that report
  before committing.
- **Versioning**: semantic versioning. MAJOR for backward-incompatible governance changes,
  principle removals, or redefinitions; MINOR for a new principle or materially expanded
  guidance; PATCH for clarifications and non-semantic refinements.
- **Compliance review**: every plan, review, and pull request MUST verify compliance with these
  principles. Complexity and every Constitution Check violation MUST be justified in the plan.
  Unjustified deviations block the change. A principle cannot be waived informally, and
  repeated violations require an amendment rather than precedent.
- **Ratification**: amendments are ratified when merged with an updated version line. The
  current version is the authority for the next Constitution Check.

**Version**: 2.7.0 | **Ratified**: 2026-11-27 | **Last Amended**: 2026-12-05
