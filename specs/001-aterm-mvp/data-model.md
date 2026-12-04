# Data Model: ATerm MVP

**Feature**: `001-aterm-mvp`
**Source of truth**: `docs/specification/ATerm_MVP_Specification.md` §3, §5.6, §7.3, §8
**Derived specification**: `spec.md` (FR-001–FR-017)

The model has two distinct halves. **Persisted** entities reconstruct the hierarchy and
terminal associations after a restart. **Runtime** entities exist only while the GUI process
lives and are never written to disk. Terminal liveness is derived from tmux on every startup,
never stored — persisted state that claimed a session was live would become a lie after a crash.

## 1. Persisted model — `config.json`

Location: `GLib.get_user_config_dir()/aterm/config.json` (typically
`~/.config/aterm/config.json`), outside every project directory. One document, no database.

```text
Configuration
└── groups: Group[]            (ordered; array order is display order)
    └── Group
        ├── id: string         (stable, generated, never reused)
        ├── name: string       (display only)
        └── projects: Project[]
            └── Project
                ├── id: string
                ├── name: string
                ├── path: string        (absolute path to an existing directory)
                └── terminals: Terminal[]
                    └── Terminal
                        ├── id: string
                        ├── name: string
                        └── session_name: string
```

### Group

| Field | Type | Rules | Source |
|---|---|---|---|
| `id` | string | Non-empty, unique, generated at creation, stable for life, never reused | §3.1, FR-001 |
| `name` | string | Non-empty display name; renaming changes no identity | §3.1, FR-001 |
| `projects` | Project[] | Ordered; order is the navigator display order | §3.1, FR-001 |

Groups have no filesystem meaning and no destructive-delete workflow is required by the MVP.

### Project

| Field | Type | Rules | Source |
|---|---|---|---|
| `id` | string | Unique, generated, stable across rename/move | §3.2, FR-002 |
| `name` | string | Display name; independent of the directory basename | §3.2, FR-002 |
| `path` | string | Absolute, normalised path to a local directory; the source of truth for browsing and the initial cwd of new terminals | §3.2, FR-002, FR-003 |
| `terminals` | Terminal[] | Ordered; owned by exactly one project | §3, FR-003 |

A project belongs to exactly one group (the containing group). Moving it changes only the
containing group; it must not change `path`, `id`, or any terminal, and must not touch disk.

### Terminal

| Field | Type | Rules | Source |
|---|---|---|---|
| `id` | string | Unique, generated, stable across rename | §5.1, FR-003, FR-008 |
| `name` | string | Display name; renaming must not change `id` or `session_name` | §4, FR-008 |
| `session_name` | string | Deterministic function of `id`, matching `^[A-Za-z0-9_-]+$`, unique; never derived from project name or path | §5.2, FR-003, FR-014 |

There is exactly one tmux session per terminal tab, on the dedicated `aterm` server. The
association is persisted **before** the session is created (FR-006, Constitution III).

### Configuration invariants

1. All `id` values are unique within their entity kind and never reused after removal.
2. `session_name` is a pure, deterministic function of `id`; it survives renames and moves.
3. Array order is the display order for groups, projects within a group, and terminals.
4. The file contains no agent prompts, credentials, subscriptions, process memory, or copies of
   project source (FR-…, §8; Constitution III).
5. No field may be added that is not needed to reconstruct the hierarchy, order, identities,
   paths, names, and associations (Constitution III).
6. Runtime liveness is **not** a field. It is derived at startup from `tmux -L aterm`.

## 2. Runtime model — never persisted

| Entity | Fields | Lifetime |
|---|---|---|
| `AppState` | groups (loaded), selected project, per-project workspace, window geometry | GUI process |
| `Workspace` | project id, ordered tab list, visible tab | While the GUI runs; switching projects hides, never closes |
| `TerminalTab` | terminal id, `Vte.Terminal` widget, attach client child, runtime state | While the tab exists |
| `OpenViewer` | project id, absolute path, read-only text buffer, last displayed bytes, one parent-directory `GFileMonitor`, handler id, pending debounce source id, in-flight read `Gio.Cancellable`, scroll anchor, visible flag | From open to close; not restored across restarts |
| `TmuxSessionInfo` | session name, attached flag, created time (from `list-sessions -F`) | Result of a discovery call |

### Terminal runtime state

```text
UNKNOWN ──discovery finds session──▶ LIVE_DETACHED
   │                                   │ attach client starts
   │ no server / no session            ▼
   └──────────────────────────────▶ LIVE_ATTACHED
                                       │ GUI closes/killed (client gone)
                                       ▼
                                   LIVE_DETACHED

any state ──session absent on discovery──▶ ENDED
```

Rules:

- `LIVE_*` is set only from a positive tmux query, never from a successful process spawn.
- An attach `child-exited` status does **not** prove liveness: 0 is produced by both a user
  detach and an external kill, and a non-zero client exit can follow a session that is still
  alive. Query `discover_sessions` (`list-sessions -F '#{session_name}\t#{pane_dead}'`)
  afterward: live and not `pane_dead` → `LIVE_DETACHED` with Reattach; absent or
  `pane_dead=1` → `ENDED`; a query error/timeout → `UNKNOWN` with retry, never a false ended
  claim.
- `ENDED` is shown as ended/unavailable, or the stale association is removed; it is never
  presented as recovered (FR-005, §5.6).
- A missing tmux server yields no live terminals but must not erase groups or projects (FR-007).
- Terminal state is recomputed on every startup; it is not serialised.

## 3. Validation rules

| Rule | On violation | Source |
|---|---|---|
| Config file missing | Treat as empty project list (first launch) | §8, FR-007 |
| Config unreadable/malformed/invalid schema | Report the problem. Keep the active entry unless the operator confirms a validated copy after preview. Preserve the original bytes before installing that copy. | §8, FR-007 and Edge Cases |
| Project `path` not absolute or not an existing directory at add/create time | Reject add/terminal creation with a clear error; never mutate project metadata | §3.2, FR-015 |
| Project directory unavailable later | Keep metadata, show actionable error for the failed operation, keep sessions running | §3.2, Edge cases |
| `session_name` unsafe or colliding | Refuse to create; report; store nothing that would imply a live session | §5.2, FR-014 |
| Association cannot be persisted | Refuse to create the session | §8, FR-006 |
| Terminal identity rename | Allowed; `id` and `session_name` unchanged | §4, FR-008 |
| Project removal with live terminals | Do not silently kill; require the sessions to be closed first (MVP) | §3.2, FR-008 |

## 4. State transitions

### 4.1 Create terminal (ordered)

```text
1. Verify project root is an accessible directory            (FR-015, §5.1)
2. Allocate terminal id; derive session_name; set default name
3. Atomically persist the terminal + project association     (FR-006)
   └─ write fails → abort; no session; report error
4. tmux -L aterm -f /dev/null new-session -d -s <session_name> -c <path>  (FR-003, FR-014)
   ├─ exit code alone is unreliable (invalid -c and socket failures can return 0)
   ├─ verify with `has-session -t =<session_name>`            (§5.1, FR-006)
   └─ fails → report; do not present a live session; association is reconciled later
5. Create the VTE tab and spawn the attach client             (FR-003, §5.3)
6. Set runtime state from the verified discovery result, then allow input
```

### 4.2 Reconnect on startup

```text
load config → tmux -L aterm list-sessions -F '#{session_name}'  (off the GTK thread)
  ├─ rc 0 + name present → LIVE; attach the existing session only
  │                        (never spawn a shell/agent)                  (FR-005)
  ├─ rc 0 + name absent  → ENDED tab (keep it; closing removes the association)  (§5.6)
  └─ rc 1 (absent/stale socket) → all terminals unavailable;
                                   groups/projects intact               (FR-007)
```

A socket file is not proof of a live server; rc 1 covers both a missing file and a stale one.
If `remain-on-exit` is ever on, a listed session with `pane_dead=1` is ended, not live.

### 4.3 Close terminal tab

```text
request close → confirmation naming session + running processes (FR-008)
  ├─ cancel  → nothing changes
  └─ confirm → tmux -L aterm kill-session -t =<session_name>
                ├─ success → remove tab + persisted association
                └─ failure → report; keep tab and association; do not claim success
```

Only that session may be affected. No other terminal in the same project may be touched.

### 4.4 GUI shutdown / crash / kill

No session is killed. Only attachment clients end. Configuration must not depend on an exit
handler: every relevant change was already persisted when it happened (FR-004, FR-006).

### 4.5 Open file viewer

```text
open path → validate a regular readable file; read as UTF-8
          → errors → unsupported/error indication                    (FR-011)
          → create read-only viewer tab
          → one parent-directory monitor with WATCH_MOVES, exact-path filter (FR-012)
change event → exact-path filter → per-viewer debounce → async re-read by path
             → bytes equal? skip
             → changed? capture scroll, replace buffer, restore scroll
             → parent directory replaced? recreate the monitor
close → remove timeout, disconnect handler, cancel monitor and read   (FR-012, §9)
```

### 4.6 Manual detach and reattach (approved 2026-11-27)

```text
attach client exits (any status)
  → discover_sessions: list-sessions -F '#{session_name}\t#{pane_dead}'
    (asynchronous, off the GTK thread)
      ├─ live and pane_dead=0 → LIVE_DETACHED: keep the tab; show a truthful
      │                         "detached" state with a Reattach action
      ├─ absent or pane_dead=1 → ENDED: move the tab to the ended page;
      │                          never launch a replacement
      └─ query error/timeout  → UNKNOWN: show retry, never a false ended claim
Reattach action → spawn a new attach client for the same session
                (no new session, no new shell, no agent)
```

Closing a detached or unknown tab still requires the normal confirmation and attempts to kill
only that session; if the session is already gone, the tab and association are removed. A
detached session is not auto-reattached and is never shown as ended.

## 5. Traceability

| Requirement | Entity / field / transition |
|---|---|
| FR-001 groups | `Group`, order arrays, §4 project transitions |
| FR-002 project identity | `Project.id`, `Project.path`, rename/move invariants |
| FR-003 terminals | `Terminal`, create-terminal transition §4.1 |
| FR-004 survival | §4.4; absence of any shutdown kill path |
| FR-005 reconnect | §4.2; derived runtime state |
| FR-006 persist-before-create | §4.1 step 3; atomic write contract |
| FR-007 config/error semantics | Validation rules table |
| FR-008 tab naming/close | `Terminal.name`, §4.3 |
| FR-009 one window/coupling | `AppState`, `Workspace` |
| FR-010 lazy browsing | `OpenViewer` is per file; no project index entity exists |
| FR-011 read-only viewer | `OpenViewer` has no write path |
| FR-012 monitoring | §4.5 transition; `OpenViewer` monitor handle and lifecycle |
| FR-013 clipboard | Separate contract: `contracts/terminal-interaction.md` |
| FR-014 tmux server/targeting | Separate contract: `contracts/tmux-operations.md` |
| FR-015 errors | Validation rules table; failure tables in the contracts |
| FR-016 responsiveness/resources | §4.4; runtime entities only |
| FR-017 scope | No entity exists outside this document |
