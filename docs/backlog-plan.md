# Backlog and tech-debt plan — 2026-11-30

Produced from the audit (`docs/audit-2026-11-30.md`), the verification report, and five grounded
planning passes plus an independent sequencing review. Twenty candidate items were proposed;
several were rejected as over-engineered. This document is the agreed execution record.

## Phase 0 — data safety (do first, small)

| Item | Why | Effort |
|---|---|---|
| **P0-1 Config last-good backup** | Every group/project/terminal lives in one `config.json`; `save_config` replaces it and destroys the old inode, and there is no backup. One bad write loses the whole hierarchy. Keep the previous file as `config.json.bak` (atomic, 0600) before each replace, and document manual recovery. | S |
| **P0-2 Geometry saves the normal size** | `_current_geometry` uses `get_size()` while maximized (`aterm/app.py:176-188`), so unmaximizing after a restart leaves a window the size of the screen. Track the last unmaximized size on configure and save that. | S |
| **P0-3 `_discard_pending` can leak** | If `reload(discard_edits=True)` runs and the read fails, the flag stays set (`aterm/viewer.py:496-511`), so a later external change silently replaces unsaved edits. Clear it on every failure path; test the failed-reload-then-external-change sequence. | S |

## Phase 1 — make the claims honest and reproducible

| Item | Notes | Effort |
|---|---|---|
| **P1-1 CI on GitHub Actions** | Ubuntu 24.04, GTK/VTE/PyGObject packages, display-free step then the full suite under Xvfb. Must **fail if any test is skipped** (a display regression would otherwise silently turn 25 gated tests off), and include a **launch smoke test** — commit `07a0ec0` fixed an init-time crash that no test caught. | M |
| **P1-2 Constitution V physical run** | Owner-driven, ~15–20 min: install `wl-clipboard` (explicit prerequisite, not a silent step), run D1–D7 with real keyboard/mouse on Wayland, capture `wl-paste` output and screenshots. Rows record commit, session type and ATerm version. XTEST rows stay labelled as supplemental. | M |
| **P1-3 F3 sign-off** | Owner checks tab labels, toolbars, empty state, close affordances against named criteria while terminals stream. | S |
| **P1-4 E9 visual check** | Owner clicks a group's grid icon, resizes, re-enters; this is also the repro attempt for the blank-terminal report. | S |
| **P1-5 Pin evidence to a revision** | Every acceptance row records `git rev-parse HEAD`, display server and version. Without it "PASS" cannot be reproduced. | S |
| **P1-6 Fix stale repository docs** | `AGENTS.md:3` still says "no Git history"; `CLAUDE.md:7` says "a single initial commit". Both false. | S |

## Phase 2 — small structural work, only where a test can prove it

| Item | Notes | Effort |
|---|---|---|
| **P2-1 Viewer disk-acceptance path** | Give the viewer one place that decides "accept disk content vs keep edits", removing the `_content`/`_saved_text`/`_discard_pending` ordering hazard behind P0-3. Scoped to the ordering and the flag, not a document-model rewrite. | M |
| **P2-2 Shared atomic-write primitive** | `config.py`, `sets.py` and viewer saves each re-implement temp-file + fsync + replace + mode. One helper, used by all three, with the mode rules made explicit. Do this *with* P0-1 so the backup lands in one place. | M |
| **P2-3 Creation worker must not mutate live state** | `create_terminal` saves through the live `AppState` (`aterm/terminal.py:132-143`); make the state write happen on the GTK thread with a snapshot, and prove it with a concurrency test that races a commit against an in-flight creation. | M |

## Phase 3 — measurement and platform clarity

| Item | Notes | Effort |
|---|---|---|
| **P3-1 One honest resource measurement** | Record RSS/CPU after a defined idle period and after opening N terminals; put the numbers in the report. No benchmark suite, no invented budget. | S |
| **P3-2 Wayland placement** | Document that the compositor places windows and position is not restored; do not adopt XWayland globally (it would make native Wayland the untested path) and do not chase portals. | S |

## Deferred or rejected

- **Terminal-lifetime coordinator, pure lifetime module, transaction gateway** (LIF-1/3/4): the
  copy-mutate-save-rollback already exists in `_mutate_and_save`/`_commit`, and the six stale-tab
  guards are already exercised by `test_reconnect.py`. Revisit only when a change forces a touch.
- **Label-parsing debt**: `retitle_viewer` has no caller and `set_viewer_dirty` is passed the
  boolean; there is nothing to fix.
- **Grid blank-terminal** (diagnosis harness, 50-cycle matrix): the E9 owner run is the repro
  attempt. Build the harness only if it recurs.
- **CI-5/CI-6 as separate items**: near-zero value alone; fold into other grid/geometry work.
- **Coverage gates, version matrix, XWayland default, xdg-desktop-portal positioning**: rejected.

## Execution order (independent review)

Phase 0 → P1-1 → P2-1 → P1-2 → P1-4 → P1-3 → P2-3 → P2-2 → remaining P1 items → Phase 3.

Rationale: protect the one file that holds all metadata, then make "green" meaningful on a clean
machine, then fix the viewer ordering behind the flag bug, then spend the owner's ten minutes on
the evidence, and only then touch structure.

## Status

- **Phase 0: done** 2026-11-30 (config backup, geometry normal size, discard-flag leak), each with
  a failing test first.
- **P1-1 CI: done.** `.github/workflows/tests.yml` is green on GitHub (suite under Xvfb with a
  skip check, plus a launch smoke test).
- **P2-1 viewer ordering: done.** Disk content is recorded only when the viewer accepted it.
- **P2-2 shared atomic write: done.** `aterm/atomicfile.py` now backs config (including the
  `config.json.bak` backup), saved sets and viewer saves.
- **P1-2 Constitution V evidence: done.** All seven clipboard rows now have evidence: five with
  injected input (XTEST on X11, `ydotool` on native Wayland) and four performed by the owner with
  a real keyboard and mouse on Wayland. Constitution amended to v2.2.0 so native-path synthetic
  input is admissible, with the mechanism named per row.
- **P1-3 F3 sign-off and P1-4 E9 visual check: done** (owner, 2026-11-30).
- **P3-1 resource measurement: done.** One observation recorded in the verification report:
  12 terminals, 100.9 MiB RSS (131.7 MiB peak), 3.3 % of one core over 2.5 h, with the method.
- **P3-2 Wayland placement: documented** in the report and README as a platform limitation.
- **P2-3 creation worker: done.** `register_terminal` persists the identity on the GTK thread
  before any worker exists; `create_session_for` runs in the worker and writes no state; a failed
  session removes the persisted terminal on the GTK thread. Three tests cover the ordering and
  assert the worker never saves.
