# ATerm product backlog: deferred, rejected and parked

**Current scope correction — 8 December 2026:** BL-D14 Supervisor and BL-D18 resource panels are required in the remaining delivery and are not delivered in 1.3.2. BL-D19 automatic warnings and BL-D8 project-folder changes are explicitly deferred by the owner. [Decision and correction](plan/owner-scope-correction-2026-12-08.md) supersedes conflicting historical planning statements below.

**Updated:** 30 November 2026, at `main` `72bb482` (ATerm 0.2.0 released, `v0.2.0` and `stable` at `2691df8`).
**Companion to:** [`docs/product/plan/product_plan.html`](plan/product_plan.html), the finalised product plan.

The plan schedules work. This backlog records what the plan deliberately does **not** schedule, so
ideas are not lost and refused categories are not re-proposed. The decisions below record any exceptions.

- A **rejected** entry stays rejected unless the owner amends spec §1.2 or constitution principle I.
- A **deferred** entry needs its gate to be met, then its own spec and its own owner decision. Being
  listed here approves nothing (constitution I).

The backlog's decision record is **D-13** in the plan. Entries marked *proposed gate*, *plan reading*
or *proposed deferral* come from the plan, not from the owner. The owner confirms each one line by
line under D-13(b), and until then they are planning assumptions.

## Supervisor and resources candidate — 8 December 2026

BL-D14 and BL-D18 are implemented in the unpublished 1.4.0 candidate. They remain missing from published 1.3.2; their earlier deferral is superseded by the owner correction above. [Requirements and acceptance](../../specs/018-supervisor-resources/spec.md) cover the visible sidebar, ownership, resource attribution and read-only sampling. This does not mark them publicly shipped or change the deferrals of BL-D19 and BL-D8.

## Approved for ATerm 1.1.0

The owner authorised these eight items for the 1.1.0 release goal.
The [workspace continuity specification](../../specs/016-workspace-continuity/spec.md)
records the requirements and acceptance rows.

| ID | Release scope | Acceptance |
| --- | --- | --- |
| BL-A4 | Replay the CPU incident findings against published 1.0.0. | SC-005 |
| BL-D13 | Copy paths from the Files pane for the clicked file or folder. | SC-004 |
| BL-D15 | List projects alphabetically within each group. | SC-004 |
| BL-D16 | Clean up verified terminal survivors and contain acceptance processes. | SC-005 |
| BL-D17 | Drag and persist terminal and file tab order within a project. | SC-002 |
| BL-D20 | Restore file tabs on normal restart. | SC-001 |
| BL-D21 | Give terminal labels room and make shortened names accessible. | SC-003 |
| BL-D22 | Rename the clicked terminal through its tab menu. | SC-003 |

## Rejected (refused categories)

The owner decided these on 30 November 2026: BL-R1 to BL-R5 under topic 8 (features), and BL-R6
under topics 3 and 4 (ownership, next release).

| ID | Item | Why it is rejected | Former IDs |
|---|---|---|---|
| BL-R1 | Per-terminal or per-agent launch presets | Spec §1.2 and constitution I refuse "agent launch templates". | Audit UX-08; Codex backlog row "Launch presets and worktrees" |
| BL-R2 | Worktree management or guided worktree setup | Spec §1.2 refuses Git worktree management. Only a documented manual recipe for adding a worktree as a project remains (DOC-01). | Codex backlog row "Launch presets and worktrees" |
| BL-R3 | Agent-specific hooks, or alerts from configured agent events | This hard-codes agents and drifts into orchestration. Attention stays agent-neutral (BEL only). | Codex "explicitly configured event" alerts |
| BL-R4 | Inferring agent status or progress from terminal activity | Spec §1.2 excludes agent status inference. On 2026-12-02 the owner approved opt-in text recency and Enter timing under [spec 015](../../specs/015-agent-activity-dashboard/spec.md), which reports observed events for the operator to interpret (D-04(d)). | Claude FEAT-14, Claude FP-03; audit UX-02 tier 3 |
| BL-R5 | In-viewer conflict diff | IDE drift ("code editing"). The conflict dialog keeps Reload, Save over and Cancel. The in-spec "Cancel, then Save As" wording is in STB-09. | Claude FEAT-18; audit EDIT-12 (approval half) |
| BL-R6 | Refreshing `config.json.bak` before a layout load as the safety net | The single `.bak` is overwritten by the next load, so only a saved layout is a durable way back. The owner chose "Save Current Layout and Load" instead (D-03, STB-10). | D-03 option 2; Claude STB-10 (`.bak` refresh part) |

## Deferred, named by the owner

The owner deferred BL-D1 through BL-D10 on 30 November 2026 (topic 8, features; BL-D10 under topic 5, keyboard). The owner added BL-D11 and BL-D12 on 1 December 2026. The [follow-up ledger](backlog-followup-ledger.md) records the current evidence, scope and disposition for the reviewed entries.
Where the owner stated no gate, the gate shown is the plan's proposal for confirmation.

| ID | Item | Gate to reopen | Then needs | Former IDs |
|---|---|---|---|---|
| BL-D1 | Opt-in desktop notifications: off by default, rate-limited, fed only by the agent-neutral Bell source, naming group > project > terminal. Click jumps to the terminal and never sends input. | The owner deferred Bell badges under D-04(a) until a daily-use trial shows they help. Desktop notifications stay deferred under D-04(c) until the Bell source ships. | D-04(c) | Former plan FP-05; Codex backlog "Explicit desktop alerts" |
| BL-D2 | Recent-first ranking (in memory) and pinned terminals (persisted) in the switcher | The owner parked RSH-03. Reopen with at least five working days of dated terminal returns that show repeated use of a small set. | A D-05(1) extension for ranking; a D-13 line for pinning | Former plan FP-14; Codex backlog "Recent and pinned terminals" |
| BL-D3 | Viewer Find and Go to Line in the open buffer, with a line and column readout | Integrated under the follow-up goal in [PR #167](https://github.com/eaisdevelopment/aterm/pull/167). | Shipped in 1.2.0. [Spec 003](../../specs/003-file-editing/spec.md) | Former plan FP-16; Claude FEAT-12, Claude FP-14; audit EDIT-11 |
| BL-D4 | Clickable URLs and paths, OSC 8 hyperlinks first, regex paths later | *Proposed gate:* "Open project folder" (FP-12 / FEAT-50) settles the outbound launch path. | Its own spec (number assigned when drafted) and a D-13 line | Former plan FP-17; Claude FEAT-15, Claude FP-13; audit COMP-01 (medium) |
| BL-D5 | Image paste to agents | **Closed 2026-11-30 by RSH-01:** Ctrl+Shift+V delivered 0x16 and Claude Code read the clipboard image on X11 and native Wayland (tests/acceptance/rsh01-probes.md). Nothing to build. | None | Claude FEAT-13, Claude FP-12. The Ctrl+Shift+C half stays in the plan as FP-15. |
| BL-D6 | Font size and zoom (font follows the desktop by default) | *Proposed gate:* an accessibility need or trial evidence. | A D-13 line (touches constitution I's "settings" clause) | Claude FEAT-17; audit UI-04 |
| BL-D7 | Debian (`.deb`) package | Release-pinned Ubuntu 24.04 pilot completed in [PR #176](https://github.com/eaisdevelopment/aterm/pull/176). | Publication has a separate approval. | Claude REL-06 |
| BL-D8 | Change a project's folder in place | Owner explicitly deferred in-place folder changes to future releases on 8 December 2026. Current removal still requires terminal tabs to be closed; re-adding creates a new identity. | A D-13 line | Claude FEAT-19; audit CRIT-11 |
| BL-D9 | Per-session systemd scopes | *Proposed gate:* a startup-cost measurement. The server-level scope (STB-15) stays in the plan. | A D-13 line | Claude FEAT-20; audit CRIT-01 (per-session half) |
| BL-D10 | Further keyboard chords (the later keymap tranche, such as focus-the-navigator, next and previous tab, grid), F2 and F6 handlers outside the terminal, inline F2 rename of a tab, and a generated shortcuts window | Owner: "further chords wait for evidence". Dated evidence that each chord is missed. The F2/F6 handlers and the shortcuts window wait until at least three chords are claimed. | For each chord: the D-05(2) policy, its own D8 row on X11 and Wayland, and a D-05 decision line | Claude FP-04 (keymap and shortcuts window), Claude FEAT-01 chord list, Claude UXC-10; Claude FP-11 (inline rename half); audit UX-07 (inline or F2 rename) |
| BL-D11 | Show all terminals across projects on one screen. | Integrated as **View → All Terminals** in [PR #174](https://github.com/eaisdevelopment/aterm/pull/174). | Shipped in 1.2.0. | None |
| BL-D12 | Wrap long lines to the available width and preserve the original text and line breaks. | Viewer soft wrap is integrated in [PR #168](https://github.com/eaisdevelopment/aterm/pull/168) and shipped in 1.2.0. | Reopen terminal wrapping with a dated case and a design preserving terminal geometry and history. | None |
| BL-D14 | Add a right panel that spans the same height as the existing left panel. Split it into two equal-height sections, with an embedded terminal named **Supervisor** above and ATerm system state and event statistics below. | Required in the remaining delivery; not implemented in 1.3.2. The owner explicitly corrected the claimed deferral on 8 December 2026; see the scope correction above. | Its own spec and a D-13 decision | None |

## Owner additions on 7 December 2026

### BL-D23 · Create folders and empty files from the Files tree

**Status:** Backlog; no release assigned. Requested by the owner on 7 December
2026. This addition does not change the frozen current release candidate.
**Owner:** Unassigned; Codex maintains the backlog record. **Next action:** Draft
and schedule the Files-pane creation behavior for a future release.

Right-clicking a folder in the Files tree should offer **Add new folder** and
**Add new file**. Each action asks for a name and creates the new item directly
inside the clicked folder. A new file must be empty (zero bytes).

Proposed acceptance checks for implementation:

- Both actions target the clicked folder, including a nested folder, regardless
  of the currently selected tree row.
- Confirming a valid name creates exactly one directory or zero-byte file, and
  the tree refreshes to show it.
- Cancel creates nothing. Empty names, `.`/`..`, and names containing path
  separators are rejected; valid spaces and Unicode names are preserved.
- An existing file or directory is never overwritten. A name collision, missing
  parent or permission failure produces a useful error without partial changes.
- Existing files, open views and running terminal sessions remain intact.
- Verify the real folder context menu and creation flow on X11 and native Wayland.

### BL-D24 · Copy files and folders between projects

**Status:** Backlog; no release assigned. Requested by the owner on 7 December
2026. **Owner:** Unassigned; Codex maintains the record. **Next action:** Specify
and schedule cross-project Copy/Paste in the Files tree for a future release.

Right-click a file or folder in one project's Files panel and choose **Copy**.
Switch to another project, right-click the destination folder in its Files
panel and choose **Paste** to create a copy there. The pending copy survives
switching projects. Copying a folder includes its contents and subfolders;
the source remains unchanged. This is file-content copying, distinct from
BL-D13's existing path-copy actions.

Proposed acceptance checks for implementation:

- Copy a file in project A, switch to project B and paste into the clicked
  destination folder; preserve its name and bytes and refresh the target tree.
- Copy a populated folder, including nested folders and empty files, across
  projects without modifying its source.
- Preserve the pending source selection across project switches; Paste must
  target the clicked folder, regardless of the currently selected tree row.
- Handle name collisions explicitly without silently overwriting existing
  destination files. Report permission errors, disappeared sources and partial
  failures without truncating existing data.
- Refuse copying a folder into itself or one of its descendants. Define symlink
  handling and unsupported source types before implementation.
- Verify Copy/Paste menus and cross-project behavior on X11 and native Wayland.

## Deferred, proposed by the plan

The table records both decided proposals and proposals with open evidence gates under D-13(b).

| ID | Item | Proposed gate | Former IDs |
|---|---|---|---|
| BL-P1 | Find in terminal history | Integrated in [PR #175](https://github.com/eaisdevelopment/aterm/pull/175) using the spec 009 tmux history path. Shipped in 1.2.0. | Claude FEAT-11 |
| BL-P2 | Restore from backup | Integrated in [PR #173](https://github.com/eaisdevelopment/aterm/pull/173) through the startup configuration dialog. Shipped in 1.2.0. | Part of audit PERS-03 |
| BL-P3 | Collapsible Files pane in the grid view, split out of grid maximise (FEAT-16) | Closed by the owner on 2026-12-04. Hiding Files alone did not gain grid width. | Codex plan row "Monitoring: Focus and return in the grid" (collapsible Files); Codex audit, proposed next release §2 |
| BL-P4 | Keyboard movement between grid cells | Dated evidence, its chord through the D-05(2) policy, and a D8 row. | Claude FP-15 (grid zoom and keyboard movement); Claude FEAT-16 (keyboard part) |
| BL-P5 | A pinned "viewing set" of terminals in the grid | Dated evidence that a stable small set is watched together. | Codex plan row "Monitoring: Focus and return in the grid" (pinned set) |

## Not adopted by the plan

Superseded by a decision, not deferred. Recorded so they are not proposed again without new
evidence. Confirm under D-13(b).

| ID | Item | Why it is not adopted | Former IDs |
|---|---|---|---|
| BL-X1 | "Layouts are views over one terminal catalog" as the ownership model | Superseded by D-07 and spec 010: a load keeps the records of the live terminals it hides (`outside_layout`), and the visible layout is still replaced, not merged. | Codex plan "Find and resume: Record ownership independently of layout visibility" |

## Deferred audit findings

| ID | Finding | Status |
|---|---|---|
| BL-A1 | SEC-04: bracketed-paste and paste-confirmation hardening | Deferred past 1.0. bash 5.2 and the agents already use bracketed paste. A gate cannot cover middle-click PRIMARY paste, and any prompt would have to be off by default. Revisit only after a real incident. |
| BL-A2 | SEC-03: per-group or per-project tmux servers | Deferred, because it changes spec §2's single-socket rule. The documentation half is DOC-01. Related CRIT-01 work: the server-level scope (STB-15) is in the plan, and per-session scopes are BL-D9. |
| BL-A3 | Navigator type-ahead failed to select the matching project. Published 1.1.0 reproduced this on X11 and could clear the highlighted row. | Fixed on `main` in [PR #165](https://github.com/eaisdevelopment/aterm/pull/165). Verified with real keys on X11 and native Wayland. Shipped in 1.2.0. |

## Parked decisions

These are decided as "not now" and have no release slot. They are reopened only when the stated
conditions hold.

| ID | Item | Reopen only when | Record |
|---|---|---|---|
| BL-K1 | tmux prefix None, so Ctrl+B belongs to the program | The history route (spec 009) and a GUI Detach (FP-13 / FEAT-05) have shipped, **and** trial data shows Ctrl+B getting in an agent's way. Reopening amends approved decision 2 and quickstart row S1 together. | D-06(b); team-plan D1; Claude FEAT-06, Claude FP-07; audit SESS-01 (prefix) |
| BL-K2 | tmux mouse mode, and a tmux-buffer-to-clipboard bridge | A decision citing SEC-13's checks. This VTE (0.76) does not act on OSC 52, so with mouse mode on, a plain drag forms no VTE selection and Ctrl+C would interrupt the agent. History scrolling does **not** wait for this: Shift+PgUp/PgDn and the wheel are scheduled in FEAT-03 (spec 009, D-06(a)) with mouse mode off. | Team-plan D1; D-06(a); SEC-13 |

## How an entry leaves this backlog

1. Its gate is met, and the evidence is dated (a probe, a failing test, an owner daily-loop log entry,
   a comprehension-check result or a trial result).
2. A spec or spec amendment is drafted that names the spec §1.2 or constitution text it touches.
3. The owner records a decision on its own line, never bundled. The entry then moves into the plan
   under the release whose gate it joins.
