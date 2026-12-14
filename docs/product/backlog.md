# ATerm product backlog: deferred, rejected and parked

## Current queue — reconciled 14 December 2026

This section overrides the older scheduling text below. Installed/public 1.5.0
is the shipped baseline; historical candidate documents still describe their
then-unpublished state. Owner instruction today: implement the clipboard fix
and list the remaining backlog. Only the clipboard correction is newly selected
for implementation; the other rows retain their decisions.

| Priority / ID | Remaining work | Current status |
| --- | --- | --- |
| **Next: BL-D34** | Stable plain-drag selection, Ctrl+C/Ctrl+V and right-click Copy/Paste under child mouse reporting, including stale modes, abnormal exit and reconnect. | Implemented in the isolated fix branch; 1,895 tests pass on each native display backend. Review, release and installation remain pending. |
| BL-D33 | Settings phrase library and per-terminal phrase/delay choice for opt-in Slave driver. | Owner-requested backlog item. Define idle versus stale/unavailable data, repeat/cancel and exact-input safeguards. Configuration alone must never enable input. |
| BL-D35 | Host persistent tmux sessions on a remote server and attach the local ATerm GUI over SSH. | Owner-raised idea; feasibility/specification pending. Not shipped or selected for implementation. Address reconnect, host identity, remote paths/files and credentials without losing local guarantees. |
| BL-D8 | Change a project's folder in place. | Explicitly deferred to future releases. Distinguish moved files from switching checkouts. |
| BL-D19 | Opt-in resource warning prompts to eligible terminals. | Owner deferred. Thresholds, attribution, exact target and input policy need their own decision. |
| BL-D1 | Useful desktop/Bell notifications and jump-to-terminal. | Parked pending daily-use evidence; no inferred agent-progress alerts. |
| BL-D2 | Recent-first/pinned terminals in the switcher. | Parked pending dated usage evidence. |
| BL-D4 | Clickable terminal URLs/paths, starting with OSC 8. | Parked; explicit launch/interaction policy required. |
| BL-D9 / BL-A2 | Per-session process scopes or per-project server isolation. | Parked; justify benefit/startup cost and preserve Quit/Detach/Close ownership. Existing safe close is already shipped. |
| BL-D10 / BL-P4 | More keyboard chords, focus/grid navigation, inline rename and a generated shortcuts window. | Evidence-gated; keyboard collisions and GTK-versus-PTY routing must be checked. |
| BL-D12 (terminal only) | Terminal long-line wrapping/reflow. | Unscheduled. Viewer wrapping is already shipped; terminal geometry/history need a separate design. |
| BL-P5 | Pinned subsets of terminals in grid view. | Parked pending repeated-use evidence. |
| BL-A1 | Paste confirmation/hardening beyond existing native bracketed paste. | Parked behind the incident gate. Separate from BL-D34's selection/mouse defect. |
| BL-K1 | Remove or change tmux Ctrl+B prefix. | Parked pending actual interference and replacement routes. |
| BL-K2 | Enable tmux mouse mode / bridge tmux buffers to the clipboard. | Still parked. BL-D34 does not enable tmux mouse or require a clipboard bridge. |

**Already delivered; not remaining feature work:** D13/D15/D16/D17/D20/D21/D22
in 1.1.0; viewer Find/wrap, All Terminals, history Find, guided recovery and
navigator type-ahead in 1.2.0; Supervisor/resources D14/D18 in 1.4.0; Files
creation/copy D23/D24, tab-status colours D25, process sorting D26, explicit
alphabetical/manual ordering D27/D28, tmux management D29, automatic workspace
history D30, chosen-path session files D31, named events D32, interface-only
zoom D6 and public Debian distribution D7 in 1.5.0. The approved readability
implementation and 15% right-sidebar constraint are included in that release.
This is delivery reconciliation, not a fresh claim that every historical human
or authenticated-agent acceptance row passed. Terminal/content font zoom was
not delivered by interface-only D6.

**Separate scope / not part of the current fix:** provider quota/balance/billing
monitoring remains deferred under the core-scope decision. Previously rejected
agent launch presets, Git worktree management, agent hooks, progress inference
and viewer conflict diff remain rejected. The superseded shared-catalog proposal
and closed Files-only grid-collapse proposal are not active backlog requests.

Sources: installed 1.5.0 backlog/follow-up ledger and specification 019; public
1.5.0 source/package identity already verified during installation; later owner
requests in this conversation. Historical planning and test receipts below are
preserved. No new release or installation is implied by updating this list.

## BL-D34 · Clipboard stability — owner-required fix, 14 December 2026

COGENT Terminal 3 retained all-motion mouse reporting after returning to Bash,
while tmux's own mouse option was off. Runtime mode reset restored the normal
selection route without restarting the session. The originating program and
exit cause are unknown. The owner explicitly selected a permanent correction.
The implementation reserves ordinary selection/menu gestures for native VTE
rather than requiring Shift or a shell reset; keyboard and wheel routes stay
unchanged. No release or local installation is claimed here.

Acceptance for the selected fix:

- Plain drag selects through VTE even while child mouse modes are enabled;
  a later drag replaces the old selection and no selection auto-copies to the
  regular clipboard. Double/triple click and intentional Shift selection remain
  usable. No mouse click/drag bytes leak to the foreground program for these
  clipboard gestures.
- Ctrl+C copies only an existing selection; otherwise it remains the interrupt.
  Ctrl+V and right-click Copy/Paste share native VTE clipboard behavior, including
  Unicode/multiline and no added Enter. No hidden terminal receives input.
- Program wheel input and ATerm history routing keep their existing semantics.
- Active child reporting, an abnormal child exit with leftover reporting, and
  detach/reattach to the same pane/process cannot disable ordinary copying.
- Exercise native X11 and native Wayland input in private displays/config/tmux
  scopes; record controls and limits. An unchanged old build must fail the new
  reproduction for the reported reason. No claim of a permanent fix before the
  production change and its relevant checks pass.

## BL-D35 · Remote tmux host proposal

Owner idea raised during the promo discussion: keep sessions on a stable remote
host and use ATerm as the local GUI. Record as a proposal, not shipped support.
An SSH backend needs a separate specification and explicit scope decision; do
not imply the local-only 1.5.0 implementation already manages remote sessions.

## Historical delivery notes


**Current delivery — 9 December 2026:** The owner goal authorizes D29,
D23–D28, D30–D32, interface-only D6 and preparation of D7, plus the standalone
approved readability implementation. These are implemented in an unpublished
1.5.0 candidate; publication and complete release acceptance remain open.
[Exact candidate, evidence and remaining gates](plan/workspace-readability-candidate-review.md).
The published 1.4.0 already delivers Supervisor/resources. D19 warning input
and D8 in-place folder changes remain deferred. Historical requests and gates
below retain their original context; current status overrides old scheduling text.

**Historical scope correction — 8 December 2026:** BL-D14 Supervisor and BL-D18 resource panels are required in the remaining delivery and are not delivered in 1.3.2. BL-D19 automatic warnings and BL-D8 project-folder changes are explicitly deferred by the owner. [Decision and correction](plan/owner-scope-correction-2026-12-08.md) supersedes conflicting historical planning statements below.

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

## Supervisor and resources — 1.4.0

BL-D14 and BL-D18 are delivered in 1.4.0. They were missing from 1.3.2; their earlier deferral is superseded by the owner correction above. [Requirements and acceptance](../../specs/018-supervisor-resources/spec.md) cover the visible sidebar, ownership, resource attribution and read-only sampling. The owner authorized publication on 8 December 2026. BL-D19 and BL-D8 remain deferred.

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
| BL-D6 | ATerm interface size/zoom with desktop default/reset | Owner goal authorizes WM-10; implemented in the unpublished candidate. | Native evidence and remaining reading trial in the [candidate review](plan/workspace-readability-candidate-review.md). Terminal/content fonts remain excluded. | Claude FEAT-17; audit UI-04 |
| BL-D7 | Debian (`.deb`) package | Release-pinned Ubuntu 24.04 pilot completed in [PR #176](https://github.com/eaisdevelopment/aterm/pull/176). | Publication has a separate approval. | Claude REL-06 |
| BL-D8 | Change a project's folder in place | Owner explicitly deferred in-place folder changes to future releases on 8 December 2026. Current removal still requires terminal tabs to be closed; re-adding creates a new identity. | A D-13 line | Claude FEAT-19; audit CRIT-11 |
| BL-D9 | Per-session systemd scopes | *Proposed gate:* a startup-cost measurement. The server-level scope (STB-15) stays in the plan. | A D-13 line | Claude FEAT-20; audit CRIT-01 (per-session half) |
| BL-D10 | Further keyboard chords (the later keymap tranche, such as focus-the-navigator, next and previous tab, grid), F2 and F6 handlers outside the terminal, inline F2 rename of a tab, and a generated shortcuts window | Owner: "further chords wait for evidence". Dated evidence that each chord is missed. The F2/F6 handlers and the shortcuts window wait until at least three chords are claimed. | For each chord: the D-05(2) policy, its own D8 row on X11 and Wayland, and a D-05 decision line | Claude FP-04 (keymap and shortcuts window), Claude FEAT-01 chord list, Claude UXC-10; Claude FP-11 (inline rename half); audit UX-07 (inline or F2 rename) |
| BL-D11 | Show all terminals across projects on one screen. | Integrated as **View → All Terminals** in [PR #174](https://github.com/eaisdevelopment/aterm/pull/174). | Shipped in 1.2.0. | None |
| BL-D12 | Wrap long lines to the available width and preserve the original text and line breaks. | Viewer soft wrap is integrated in [PR #168](https://github.com/eaisdevelopment/aterm/pull/168) and shipped in 1.2.0. | Reopen terminal wrapping with a dated case and a design preserving terminal geometry and history. | None |
| BL-D14 | Add a right panel that spans the same height as the existing left panel. Split it into two equal-height sections, with an embedded terminal named **Supervisor** above and ATerm system state and event statistics below. | Delivered in 1.4.0; absent from 1.3.2. The owner corrected the claimed deferral on 8 December 2026; see specification 018 and the scope correction above. | Its own spec and a D-13 decision | None |

## Owner additions on 7 December 2026

### BL-D23 · Create folders and empty files from the Files tree

**Status:** Implemented in the unpublished 1.5.0 candidate. **Owner:** Codex.
**Requested:** Owner request, 7 December 2026.
**Evidence:** WM-02; installed file-operation checks on both displays.
**Next action:** Complete the independent/human release gates and exact-candidate
review; see the [candidate review](plan/workspace-readability-candidate-review.md).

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

**Status:** Implemented in the unpublished 1.5.0 candidate. **Owner:** Codex.
**Requested:** Owner request, 7 December 2026.
**Evidence:** WM-03; installed cross-project copy checks on both displays.
**Next action:** Complete the independent/human release gates and exact-candidate
review; see the [candidate review](plan/workspace-readability-candidate-review.md).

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

### BL-D25 · Match terminal-tab circles to navigator status colours

**Status:** Implemented in the unpublished 1.5.0 candidate. **Owner:** Codex.
**Requested:** Owner request, 8 December 2026. The owner reported white tab circles; no screenshot accompanied that original request.
**Evidence:** WM-04; installed monitoring/status checks on both displays.
**Next action:** Complete the independent/human release gates and exact-candidate
review; see the [candidate review](plan/workspace-readability-candidate-review.md).

Colour each terminal tab's existing small circle using the same activity/status
palette and meanings as the left navigator. Derive the colour from that tab's
own terminal state; a project badge can aggregate several terminals and must
not make every tab display the same aggregate state. Reuse the existing status
model, including its blue/green/yellow/red states and neutral cases. Keep the
separate project resource-use indicators unchanged.

Proposed acceptance checks for implementation:

- Tabs with different terminal statuses show the matching existing navigator
  colours and update when their statuses change, including inactive tabs.
- Disabled monitoring, watching, unavailable and ended states retain explicit
  neutral/unknown treatment; never imply a healthy or active state without data.
- Preserve a readable status tooltip or accessible label so colour is not the
  only way to identify the state. Check selected/inactive tabs and light/dark
  themes for visibility.
- Project switching and GUI reconnect refresh the correct tab's indicator;
  changing the circle never changes focus or sends terminal input.
- Verify status/colour consistency on X11 and native Wayland. This is a display
  improvement using existing observations, not agent-progress inference.

### BL-D26 · Sort the resource process table by its column headings

**Status:** Implemented in the unpublished 1.5.0 candidate. **Owner:** Codex.
**Requested:** Owner request, 8 December 2026.
**Evidence:** WM-05; installed numeric sorting checks on both displays.
**Next action:** Complete the independent/human release gates and exact-candidate
review; see the [candidate review](plan/workspace-readability-candidate-review.md).

Make **Process**, **CPU** and **RAM** column headings in the lower-right
Resources & Events panel clickable. The first click sorts ascending (process
names A–Z, CPU/RAM smallest first); another click on that heading reverses to
descending (Z–A or largest first). Show the active column and direction. Preserve
the selected ordering across background refreshes rather than resetting it to
RAM descending on each sample.

Current-source observation: the 1.4.0 resource view always selects and renders
the 20 largest RSS processes in `aterm/resource_view.py`. Proposed acceptance:

- Sort CPU and RAM by their underlying numeric values, not formatted strings;
  distinguish zero from unavailable readings and place unavailable values
  consistently without presenting them as zero.
- Apply the selected sort to the available bounded process snapshot before the
  visible-row limit, so CPU descending can show the largest CPU consumers even
  if they were outside the previous top-20 RAM rows. Keep existing sample and
  display bounds.
- Use a stable tie-breaker, show the direction, and preserve sorting through
  sample updates, partial/stale results and project switches.
- Verify pointer/keyboard access and accurate heading descriptions on X11 and
  native Wayland. Sorting must never send terminal input or steal focus.

### BL-D27 · Offer alphabetical project sorting from the navigator heading

**Status:** Implemented in the unpublished 1.5.0 candidate. **Owner:** Codex.
**Requested:** Owner request, 8 December 2026.
**Evidence:** WM-06; installed explicit alphabetical/manual mode checks.
**Next action:** Complete the independent/human release gates and exact-candidate
review; see the [candidate review](plan/workspace-readability-candidate-review.md).

Provide an explicit alphabetical sorting action for the left project list.
Working interpretation of the owner's wording “click on project on left panel”:
click the **Project** column heading to sort project names A–Z within each group;
clicking a project row continues its existing selection/opening behaviour.
Confirm the heading placement when implementing; the request does not authorize
reordering the navigator on every project-selection click.

BL-D15 already supplies always-alphabetical project display in 1.4.0. This new
request makes sorting an explicit choice compatible with BL-D28's manual order.
Define the visible alphabetical/manual mode and its persistence together with
BL-D28. Alphabetical display must not destroy the stored manual order. Recheck
names with mixed case and equal names, group boundaries, selected-project
identity and focus on X11 and native Wayland.

### BL-D28 · Allow manual project and group ordering

**Status:** Implemented in the unpublished 1.5.0 candidate. **Owner:** Codex.
**Requested:** Owner request, 8 December 2026.
**Evidence:** WM-06; installed native drag/menu and persistence checks.
**Next action:** Complete the independent/human release gates and exact-candidate
review; see the [candidate review](plan/workspace-readability-candidate-review.md).

Allow projects to be moved within their current group to set a manual order.
Support drag reordering and **Move Up** / **Move Down** from the clicked
project's context menu, with corresponding ordering actions for groups.
Group context-menu actions already exist; retain them and verify their behaviour.
Project Move Up/Down is currently disabled because the navigator forces
alphabetical display (`aterm/app.py`); BL-D27 and this entry must define a coherent
manual/alphabetical ordering choice instead of immediately undoing manual moves.

Proposed acceptance:

- Move the clicked project up/down within its own group, including an inactive
  project. Disable moves at the first/last position. Keep project identity,
  directory, terminals, running processes and selection unchanged.
- Reorder projects within a group by dragging; define the drag target and mode
  transition clearly. Existing cross-group moves retain their own semantics.
- Move groups up/down through their context menus without changing their
  projects' identities or internal manual order.
- Persist manual order across normal restart and layout save/load. Switching
  to alphabetical display and back restores the stored manual order.
- Verify pointer and menu routes on X11 and native Wayland, including failed
  persistence. No move may send input to or recreate a terminal.

### BL-D17 follow-up · Recheck tab dragging inside a project

**Status:** Native mixed terminal/file drags, active-tab retention and restart/
named-layout ordering rechecked on both displays in the installed historical
workflow. **Requested:** 8 December 2026. **Owner:** Codex.
BL-D17 remains delivered; the [candidate review](plan/workspace-readability-candidate-review.md)
records the exact method. This does not claim every proposed narrow-strip or
project-switch gesture below was separately demonstrated.

Current source makes both terminal and file tabs reorderable and handles GTK's
`page-reordered` signal in `aterm/workspace.py`. The mixed-tab unit case and
`tests/acceptance/workspace_continuity_live.py` cover existing reorder behaviour.
The new installed historical workflow supplies fresh native mixed-tab drag and
restart evidence; the original backlog update itself ran no interactive check.

Recheck actual drag movement within one project's tab strip on X11 and native
Wayland: terminal and file tabs, inactive tabs, narrow/scrolling strips, project
switches, normal restart and layout restoration. Confirm that the order is saved,
active page/keyboard target is preserved and no process/session is recreated.
Record the gesture and result if a failure is reproduced.

### BL-D29 · Manage ATerm's tmux server and sessions from the main menu

**Status:** Implemented in the unpublished 1.5.0 candidate. **Owner:** Codex.
**Requested:** Owner-selected next feature, 8 December 2026.
**Evidence:** WM-01; installed dedicated-server management checks.
**Next action:** Complete the independent/human release gates and exact-candidate
review; see the [candidate review](plan/workspace-readability-candidate-review.md).

Add **Management → tmux & Sessions…** to the main menu. Open a separate window
on demand; no additional permanent panel is required on the main dashboard.
Initially target ATerm's dedicated tmux server.

Requested scope:

- **Server overview:** running/unavailable state, PID, uptime, CPU, RAM,
  sessions/panes, connected clients and reported history storage. Distinguish
  the tmux server's own usage from programs running in panes; high child-process
  memory is not attributed to the server or called a leak without evidence.
- **Sessions table:** known ATerm project and terminal association, current
  attached/detached state, clients and resource observations where verified.
  Keep unknown ownership and unavailable/partial metrics explicit.
- **Session actions:** open/recover a terminal, detach a view, and close a
  specifically selected owned session using existing ownership/scope rules.
- **Diagnostics:** bounded refresh and an explicit troubleshooting-report export.
  Do not include terminal contents, commands, environment or credentials by
  default; show the report scope before exporting.
- **Advanced controls:** review history limits and define server stop/restart
  separately from ordinary GUI quit or attachment changes. Explain that server
  restart destroys its sessions and may stop their running commands; it cannot
  preserve running work merely by restoring a layout. List the affected scope
  and require explicit confirmation before a destructive action.

Additional Management entries for existing saved-layout, configuration-backup
and application-diagnostic tools can reuse their current functions. Detailed
placement is part of the specification, not approval to build unrelated new
management systems or manage arbitrary host processes/other tmux servers.

Proposed acceptance:

- Menu opens the management window without adding dashboard clutter; reads run
  off the GTK thread, are bounded, and do not start a missing server merely to
  inspect it. Refresh and stale/partial states remain explicit.
- Display server RSS separately from attributed process usage and history;
  preserve existing RSS/shared-page and attribution qualifications.
- Verify project/terminal identity and the exact server/session target before
  each action. A stale selection or changed server identity refuses the action;
  unknown/unowned sessions are inspect-only under the initial scope.
- Ordinary open/recover/detach and diagnostics preserve running sessions.
  Cancelled destructive actions change nothing. Stop/restart lists every
  affected session; define how unknown/unowned sessions block destructive
  server-wide actions before implementation.
- Validate history settings and explain whether changes affect existing or
  future panes. Do not silently clear existing history.
- Test server absence, restarts during refresh, ownership uncertainty, failed
  commands and safe report export on X11 and native Wayland using disposable
  private servers. Never operate the owner's live server for acceptance tests.

### BL-D30 · Automatic workspace recovery history and a fresh-start choice

**Status:** Implemented in the unpublished 1.5.0 candidate. **Owner:** Codex.
**Requested:** Owner request, 8 December 2026.
**Evidence:** WM-07; installed recovery/fresh-start/history checks.
**Next action:** Complete the independent/human release gates and exact-candidate
review; see the [candidate review](plan/workspace-readability-candidate-review.md).

Automatically preserve session/workspace configuration as groups, projects and
session/tab arrangements change in the app, even when the user never chooses
Save Layout. On restart, offer to recover the last workspace or start fresh.
Declining recovery opens a fresh visible workspace while continuing to record
subsequent changes for recovery. It must not discard the previous recovery
history or overwrite its only usable snapshot with the new empty workspace.

The app already persists its active configuration automatically and keeps a
previous-file backup; shipped BL-P2 offers recovery when configuration is
unreadable. This request adds recoverable history and an explicit startup choice
for a readable prior workspace. Preserve those existing capabilities and named
layouts. It does not reopen the closed recent-layout proposal BL-R6.

Proposed acceptance and specification decisions:

- Capture accepted group/project additions, renames, moves, ordering, removals
  and session/tab configuration changes, without requiring a manual save.
  Define the complete persistent-state coverage in the specification.
- Write validated snapshots atomically off the GTK thread; keep ordering so a
  delayed old write cannot replace newer state. Define bounded retention and
  interrupted-write recovery before implementation; do not record terminal
  contents, commands, credentials or process memory.
- After normal exit or a GUI crash, offer the latest valid recoverable workspace
  with enough name/time information to identify it. Restore reconnects verified
  existing sessions; missing sessions are shown honestly and never silently
  replaced by new shells.
- Start fresh leaves an empty visible workspace, preserves prior recovery points
  and ownership of live/unknown sessions, and does not close or kill them.
  Later changes form a new recovery history without erasing the declined one.
- Preserve explicit named layouts and unsaved-file protections. Corrupt or
  missing snapshots and unavailable storage have clear outcomes; define the
  retry/error policy without silently losing the last recoverable state.
- Verify restore, decline, continued changes, repeat restarts, crash recovery,
  failed writes and live-pane identity on X11 and native Wayland. Saved
  configuration does not restore process memory after reboot or tmux loss.

### BL-D31 · Save a session as a chosen file and load it from disk

**Status:** Implemented in the unpublished 1.5.0 candidate. **Owner:** Codex.
**Requested:** Owner request, 8 December 2026. Companion to BL-D30.
**Evidence:** WM-08; installed native chosen-path session-file checks.
**Next action:** Complete the independent/human release gates and exact-candidate
review; see the [candidate review](plan/workspace-readability-candidate-review.md).

Offer **Save Session As…** to choose a disk directory and filename for the
current session/workspace configuration, and **Load Session…** to select a
previously saved file from a chosen disk path. Internal named layouts and
background recovery remain available; the user is not restricted to ATerm's
internal saved-layout directory.

Proposed acceptance:

- Save As uses a native file chooser, writes the chosen path atomically, confirms
  replacement of an existing file, and reports success with its actual location.
  Cancellation changes nothing; write failure preserves an existing destination.
- Round-trip the specified groups, project paths, terminal identities/display
  names, order and supported layout settings. Define the versioned export scope
  before implementation; exclude credentials, terminal/file contents and process
  memory. Preserve the distinction between a layout and monitoring settings.
- Load uses a native file chooser and validates the entire selected file before
  replacing active state. Missing, malformed, unsupported-version or inaccessible
  files leave the current workspace intact and produce a useful error.
- Use the existing unsaved-edit confirmation and persist-before-attach rules.
  Preserve omitted live-session ownership; a file path or matching session name
  does not itself grant ownership. Reattach verified owned sessions, require
  deliberate adoption where applicable, and report missing sessions without
  launching replacement processes or executing anything from the file.
- Keep BL-D30 recovery history when a file is loaded. Verify paths containing
  spaces/Unicode, overwrite cancellation, permissions, missing project folders,
  and the same live panes on X11 and native Wayland.

### BL-D32 · Show understandable terminal events and keep pane IDs in diagnostics

**Status:** Implemented in the unpublished 1.5.0 candidate. **Owner:** Codex.
**Requested:** Owner request, 8 December 2026. Following feedback on the right-bottom event messages.
**Evidence:** WM-09; installed named-event and diagnostics checks.
**Next action:** Complete the independent/human release gates and exact-candidate
review; see the [candidate review](plan/workspace-readability-candidate-review.md).

Replace messages such as `Pane %70 observed` in the Resources & Events panel
with the project name, terminal-tab name and meaningful observed change.
Use everyday terminal terminology. Raw tmux pane IDs belong in an explicitly
opened diagnostics view, coordinated with BL-D29, rather than the dashboard.

Example proposed presentation: **12:26 — Website → Build: terminal no longer
detected.** This is an observation, not a claimed reason for process termination.

Proposed acceptance:

- A known event identifies the actual project and terminal tab. Resolve names
  from verified identity/ownership and retain the observed association when a
  tab is renamed, removed, moved or hidden by a layout change. Do not assign an
  old event to a replacement terminal or guess an ambiguous association.
- Distinguish first detection from confirmed creation. A pane missing from a
  later complete observation does not establish why it disappeared; do not
  invent an exit code, crash, user action or progress state. Preserve explicit
  unknown/unassigned wording and the existing partial/stale protections.
- Keep timestamps and the bounded event buffer/count. The dashboard does not
  display raw `%` pane identifiers as its normal event labels. Diagnostic
  detail retains those identifiers for troubleshooting through an explicit view.
- Verify known and unknown terminals, initial discovery, renames, closure,
  layout switches, partial observations and bounded history on X11 and native
  Wayland. Rendering and opening diagnostics send zero terminal input and do
  not create, terminate or replace any terminal session.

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

### BL-D33 · Configurable activity-trigger phrases and delays

**Status:** Backlog request only; not scheduled or implemented.
**Requested:** Owner, 9 December 2026, during the candidate readability trial.

Provide a phrase configurator in Settings for the existing opt-in "Slave driver"
feature (called "slave master" in the request). When enabling it for a terminal,
let the user choose a configured phrase and the time period after which it is
triggered when that terminal is idle or stale. Persist the configured phrases
and the explicit per-terminal choice; do not enable automatic input merely by
configuring a phrase.

Before implementation, define observed idle versus unavailable/stale monitoring,
one-shot versus repeated triggering, reset/cancel behavior and confirmation of
the exact text/delay. Keep the existing opt-in, ownership and input safeguards;
terminal inactivity alone must not be represented as inferred agent progress.
This request does not change current trigger behavior or the current release scope.

## How an entry leaves this backlog

1. Its gate is met, and the evidence is dated (a probe, a failing test, an owner daily-loop log entry,
   a comprehension-check result or a trial result).
2. A spec or spec amendment is drafted that names the spec §1.2 or constitution text it touches.
3. The owner records a decision on its own line, never bundled. The entry then moves into the plan
   under the release whose gate it joins.
