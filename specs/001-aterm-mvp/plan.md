# Implementation Plan: ATerm MVP

**Branch**: `001-aterm-mvp` | **Date**: 2026-11-27 | **Spec**: `specs/001-aterm-mvp/spec.md`
**Input**: Feature specification derived from `docs/specification/ATerm_MVP_Specification.md`

## Summary

ATerm is a single-window Ubuntu desktop application for organising terminal work across
projects. It is built from Python 3 + PyGObject/GTK 3, embeds VTE 2.91 terminals, and keeps
each terminal tab's process in a dedicated `tmux -L aterm` server so sessions survive tab or
project switches and GUI close, crash, or kill. State is one JSON configuration file written
atomically; project files are browsed on demand and opened read-only, with GIO monitoring only
for open viewers.

The implementation follows the specification's engineering sequence: establish a working
GTK/VTE/tmux terminal workspace first, verify real clipboard interaction and process survival,
then add grouping and persistent associations, then the file tree and monitored viewers, and
finally run the integrated acceptance suite (§11).

## Technical Context

**Language/Version**: Python 3.12 (3.12.3 verified on this machine)

**Primary Dependencies**: PyGObject 3.48.2, GTK 3.24, VTE for GTK 3 (`Vte` 2.91 / VTE 0.76),
tmux 3.4, GLib/GIO. These are the only components; no portability layer.

**Storage**: One JSON document at `GLib.get_user_config_dir()/aterm/config.json`
(typically `~/.config/aterm/config.json`), written by atomic file replacement. No database.

**Testing**: `pytest` 9.1.1 (runs without a display) for unit logic — config
validation/atomicity/preservation, model invariants, session-name and tmux argv construction,
dependency-check failure modes, UTF-8 decoding, monitor filtering/coalescing. **No Xvfb,
xvfb-run, xdotool, or clipboard tooling is installed**, so GUI integration cannot be automated
here; widget-level checks may run on the live display, but the **mandatory** acceptance tables
A–F must be run manually on the integrated application in a real Ubuntu desktop session with
real keyboard and mouse. Clipboard, TUI resizing, and GUI-kill survival cannot be proven
headlessly.

**Target Platform**: Ubuntu Linux desktop (MVP); macOS is the next platform but is not part of
this implementation.

**Project Type**: desktop application (single flat Python package, `aterm/` at the repo root)

**Performance Goals**: No numeric memory or throughput budget was agreed and none is invented.
Requirements are qualitative: keep the GTK main thread free of blocking filesystem reads,
subprocess waits, and unbounded work; use VTE's bounded scrollback; load directory contents on
demand; never index or recursively scan; report measured resource use if measured.

**Constraints**: dedicated `aterm` tmux server only; never touch the default server or normal
tmux configuration; never `kill-server` or enable destroy-on-last-detach; persist terminal
identity before creating its session; atomic config writes; invalid config preserved; project
files never written; read-only viewers; monitors only for open viewers; failures contained;
no network service, daemon, database, or root requirement.

**Scale/Scope**: one local user; several groups and projects; at least nine concurrent
terminals (acceptance B1); a handful of open file viewers.

## Constitution Check

*GATE: evaluated before Phase 0 research and re-checked after Phase 1 design.*

| Principle | Gate | Result | Evidence / planned mechanism |
|---|---|---|---|
| I. Closed, agent-neutral scope | Only §1.1 capabilities; §1.2 excluded | **PASS** | Plan and source tree contain no agent integration, orchestration, indexing, editing, SSH, or extra stores. Out-of-scope items are absent by construction. |
| II. tmux owns lifetime | Dedicated server, exact targeting, no shutdown kill, real PTY | **PASS** | `contracts/tmux-operations.md` fixes server, argv-array calls, `=` targeting, `-f /dev/null` first start, no `kill-server`, no `destroy-unattached`. |
| III. Durable truthful state | Persist-before-create, atomic writes, reconnect-never-replace | **PASS** | `data-model.md` §4.1 orders persistence before creation; runtime liveness is never persisted; invalid config is reported and preserved. |
| IV. Read-only, unindexed, contained failures | No project writes, on-demand browsing, open-viewer-only monitors | **PASS** | `contracts/file-monitoring.md`; lazy tree in `files.py`; read-only viewer; parent monitor filtered to the open path only. |
| V. Proven on real integrated app | Acceptance A–F with real input; report verified vs assumed | **PASS** | `quickstart.md` maps every table and requires environment/display-server reporting, identity comparison for C1–C3, and no invented budgets. |

**Gate result**: PASS. No violations; Complexity Tracking has no entries.

## Project Structure

### Documentation (this feature)

```text
specs/001-aterm-mvp/
├── spec.md              # Feature specification (exists)
├── plan.md              # This file
├── research.md          # Phase 0 output — resolved technical unknowns
├── data-model.md        # Phase 1 output — entities, rules, transitions
├── contracts/           # Phase 1 output — interface contracts
│   ├── config.schema.json
│   ├── tmux-operations.md
│   ├── terminal-interaction.md
│   └── file-monitoring.md
├── quickstart.md        # Phase 1 output — run/validation guide
└── tasks.md             # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
README.md
aterm/                   # flat package: `python3 -m aterm` works from the repo root
├── __init__.py
├── __main__.py          # entry point; gi.require_version("Gtk","3.0") / ("Vte","2.91") first
├── deps.py              # startup dependency checks with actionable errors
├── app.py               # Gtk.Application, single window, lifecycle, startup reconciliation
├── config.py            # XDG path, load/validate, atomic write, identity allocation
├── model.py             # Group, Project, Terminal, AppState data structures
├── tmux.py              # dedicated-server argv wrapper: resolve, create/probe/list/attach/kill
├── terminal.py          # TerminalTab: Vte.Terminal, spawn_async, clipboard, menu, child-exited
├── navigator.py         # groups/projects TreeView + add/rename/move/reorder/remove
├── files.py             # lazy directory TreeView; on-demand reads; refresh on re-expand
├── viewer.py            # read-only viewer + one filtered parent-directory GFileMonitor
├── workspace.py         # Gtk.Stack of per-project Gtk.Notebooks; show/hide; tabs
└── dialogs.py           # modal confirmations, rename, error presentation

bin/
└── aterm                # readlink -f launcher: PYTHONPATH=<repo> exec /usr/bin/python3 -m aterm

packaging/
└── aterm.desktop        # absolute Exec to bin/aterm; Terminal=false

tests/
├── unit/                # config, model, tmux argv, session-name, decoding, monitor filtering
└── acceptance/          # scripts/checklists for specification §10 A–F
```

**Structure Decision**: flat `aterm/` package at the repository root, launched with the system
interpreter. PEP 668 blocks pip installs and `python3.12-venv` is absent, so a `src/` + editable
install or a venv would not run on the target machine. Configuration, model, and tmux operations
are kept separate from widget code (§2) — ordinary organisation, not a multi-backend abstraction.
No module exists for any §1.2 exclusion.

## Phase 0: Research

Research resolved the concrete API and behaviour questions against the installed stack (VTE
2.91 spawn/attachment, clipboard wiring, tmux 3.4 server semantics, GFileMonitor atomic
replacement, GTK 3.24 structure, Ubuntu runtime/verification). Findings, alternatives, and
evidence are consolidated in `research.md`; the contracts encode the behavioural decisions. No
`NEEDS CLARIFICATION` remains in Technical Context.

Load-bearing findings:

- **VTE**: `Terminal.spawn_async` takes 11 positional args (an undocumented `child_setup_data`);
  pass an absolute tmux path and `envv=None`; one long-lived VTE per tab, hidden not destroyed;
  `child-exited` is a raw wait status and exit 0 cannot distinguish detach from a killed session.
- **tmux**: start with `-L aterm -f /dev/null` (a user `destroy-unattached on` can destroy the
  first detached session during `new-session`); validate the project directory yourself and
  post-check with `has-session` because `new-session` can return 0 on failure; target `=name`
  exactly.
- **Clipboard**: gate `copy_clipboard_format(TEXT)` on `get_has_selection()` (an ungated copy
  clears the clipboard); `paste_clipboard()` only (no `paste_clipboard_format`); VTE shows no
  context menu unless `set_context_menu()` installs one.
- **GIO**: one filtered parent-directory monitor with `WATCH_MOVES`; per-viewer debounce; async
  re-read by path; compare bytes, not etag/mtime.
- **GTK**: TreeView/TreeStore navigator and lazy file tree; a `Gtk.Stack` of per-project
  Notebooks (hide pages, never `remove_page` for switching); a persistent `+` button (the
  notebook action widget is invisible with zero pages); explicit focus after every switch.
- **Runtime**: flat package + `bin/aterm` launcher + `.desktop`; `gi.require_version` before any
  import (GTK 4.14 is also installed); no pip/venv (PEP 668); no Xvfb or input automation.

## Phase 1: Design

- `data-model.md` — persisted hierarchy, runtime-only entities, validation rules, transitions.
- `contracts/` — config schema, tmux operations, terminal interaction, file monitoring.
- `quickstart.md` — prerequisites, run, isolated test environment, acceptance A–F, report.

### Post-Design Constitution Check

Re-evaluated after Phase 1: **PASS**, unchanged. The design adds no capability outside §1.1;
every mandatory behaviour has a contract and an acceptance test mapping; all failure paths
preserve truthful state and isolate faults. The three product decisions below were approved by
the project owner on 2026-11-27.

## Approved Product Decisions (2026-11-27)

The research surfaced three user-visible choices the specification does not settle. The project
owner approved:

1. **tmux configuration isolation** — start the dedicated server with `-f /dev/null`, because a
   user `~/.tmux.conf` with `destroy-unattached on` can destroy the first detached session during
   `new-session` before any corrective `set-option` runs. Consequence: the user's tmux
   keybindings/status settings do not apply inside ATerm terminals; session survival is
   guaranteed.
2. **User-initiated detach (`Ctrl-b d`)** — when the attach client exits and pane_dead-aware
   discovery confirms the session is alive, the tab shows a truthful **detached** state with an
   explicit reattach action. It is neither auto-reattached nor shown as ended; a failed query
   shows unknown with retry.
3. **Ended-session presentation** — keep an **ended/unavailable tab** so the user can see and
   close it; closing it removes the association. Never present it as recovered.

Recorded implementation choices (not new product features): no initial project selection; explicit
Move Up/Down reordering rather than drag-and-drop; no extra project-removal confirmation; Copy
item disabled when there is no selection; eager terminal-tab creation after startup discovery
(live sessions attach; missing sessions show an ended tab), which is simpler than lazy attachment
and permitted by §5.6; pane geometry not persisted.

## Complexity Tracking

> No Constitution Check violations. No entries required.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| — | — | — |
