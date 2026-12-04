# ATerm product backlog: deferred, rejected and parked

**Updated:** 30 November 2026, at `main` `72bb482` (ATerm 0.2.0 released, `v0.2.0` and `stable` at `2691df8`).
**Companion to:** [`docs/product/plan/product_plan.html`](plan/product_plan.html), the finalised product plan.

The plan schedules work. This backlog records what the plan deliberately does **not** schedule, so
ideas are not lost and refused categories are not re-proposed. Nothing here is approved:

- A **rejected** entry stays rejected unless the owner amends spec §1.2 or constitution principle I.
- A **deferred** entry needs its gate to be met, then its own spec and its own owner decision. Being
  listed here approves nothing (constitution I).

The backlog's decision record is **D-13** in the plan. Entries marked *proposed gate*, *plan reading*
or *proposed deferral* come from the plan, not from the owner. The owner confirms each one line by
line under D-13(b), and until then they are planning assumptions.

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

The owner deferred BL-D1 through BL-D10 on 30 November 2026 (topic 8, features; BL-D10 under topic 5, keyboard).
Where the owner stated no gate, the gate shown is the plan's proposal for confirmation.

| ID | Item | Gate to reopen | Then needs | Former IDs |
|---|---|---|---|---|
| BL-D1 | Opt-in desktop notifications: off by default, rate-limited, fed only by the agent-neutral Bell source, naming group > project > terminal. Click jumps to the terminal and never sends input. | Owner: "after the bell-badge decision". *Plan reading:* bell badges (FP-04, D-04(a)) have shipped, and the RSH-04 attention-trial record says D-04(c) may be put to the owner. | D-04(c) | Former plan FP-05; Codex backlog "Explicit desktop alerts" |
| BL-D2 | Recent-first ranking (in memory) and pinned terminals (persisted) in the switcher | *Proposed gate:* the RSH-03 switcher-usage observation shows repeated returns to a small set. | A D-05(1) extension for ranking; a D-13 line for pinning | Former plan FP-14; Codex backlog "Recent and pinned terminals" |
| BL-D3 | Viewer find and go-to-line in the open buffer (Ctrl+G, no replace), with a Ln/Col cursor readout | **Met:** Phase C closed in `72bb482`. | Its own spec 003 amendment and D-13 line | Former plan FP-16; Claude FEAT-12, Claude FP-14; audit EDIT-11 |
| BL-D4 | Clickable URLs and paths, OSC 8 hyperlinks first, regex paths later | *Proposed gate:* "Open project folder" (FP-12 / FEAT-50) settles the outbound launch path. | Its own spec (number assigned when drafted) and a D-13 line | Former plan FP-17; Claude FEAT-15, Claude FP-13; audit COMP-01 (medium) |
| BL-D5 | Image paste to agents | **Closed 2026-11-30 by RSH-01:** Ctrl+Shift+V delivered 0x16 and Claude Code read the clipboard image on X11 and native Wayland (tests/acceptance/rsh01-probes.md). Nothing to build. | None | Claude FEAT-13, Claude FP-12. The Ctrl+Shift+C half stays in the plan as FP-15. |
| BL-D6 | Font size and zoom (font follows the desktop by default) | *Proposed gate:* an accessibility need or trial evidence. | A D-13 line (touches constitution I's "settings" clause) | Claude FEAT-17; audit UI-04 |
| BL-D7 | Debian (`.deb`) package | *Proposed gate:* after REL-05. REL-02's pinned install stays the baseline. | A D-13 line | Claude REL-06 |
| BL-D8 | Change a project's folder in place | None set. Remove and re-add covers it today. | A D-13 line | Claude FEAT-19; audit CRIT-11 |
| BL-D9 | Per-session systemd scopes | *Proposed gate:* a startup-cost measurement. The server-level scope (STB-15) stays in the plan. | A D-13 line | Claude FEAT-20; audit CRIT-01 (per-session half) |
| BL-D10 | Further keyboard chords (the later keymap tranche, such as focus-the-navigator, next and previous tab, grid), F2 and F6 handlers outside the terminal, inline F2 rename of a tab, and a generated shortcuts window | Owner: "further chords wait for evidence". Dated evidence that each chord is missed. The F2/F6 handlers and the shortcuts window wait until at least three chords are claimed. | For each chord: the D-05(2) policy, its own D8 row on X11 and Wayland, and a D-05 decision line | Claude FP-04 (keymap and shortcuts window), Claude FEAT-01 chord list, Claude UXC-10; Claude FP-11 (inline rename half); audit UX-07 (inline or F2 rename) |
| BL-D13 | Right-click a file or folder in the left Files pane to copy its name, project-relative path, absolute path, directory path, or file URI using the same actions as the open file tab menu. The actions apply to the clicked row and work without opening it. | Owner deferred on 2 December 2026. Revisit when the owner asks. No release assigned. | Its own spec amendment and a D-13 decision | None |
| BL-D14 | Add a right panel that spans the same height as the existing left panel. Split it into two equal-height sections, with an embedded terminal named **Supervisor** above and ATerm system state and event statistics below. | Owner deferred on 2 December 2026. Discuss the design after the current ATerm delivery goal is complete. No release assigned. | Its own spec and a D-13 decision | None |
| BL-D15 | Sort projects alphabetically by display name within each group in the left Projects pane. | Owner deferred on 2 December 2026. Revisit when the owner asks. No release assigned. | Its own spec amendment and a D-13 decision | None |
| BL-D16 | Prevent orphaned terminal and acceptance-test processes. Track and reap test-owned process trees on success, failure and timeout. Make **Close Terminal** detect surviving processes and either report them or clean them up within the confirmed terminal's scope. Ordinary Quit and Detach preserve running work. | Reproduced on 4 December 2026 in ATerm 0.4.0 (`043f83ee`) on X11. Closing direct `htop` stopped it. Closing `script`-wrapped `htop` removed the tmux session and saved record while both processes survived. Acceptance runs left 64 such pairs. Deferred to a future release with no version assigned. | Define process ownership and close behavior, then verify zero surviving test-owned processes and safe targeting on X11 and native Wayland. Evaluate per-session containment under BL-D9. | None |

## Deferred, proposed by the plan

The owner has not decided these yet; confirm, change or drop each under D-13(b).

| ID | Item | Proposed gate | Former IDs |
|---|---|---|---|
| BL-P1 | Find in terminal history | After spec 009 (the history route) ships. | Claude FEAT-11 |
| BL-P2 | One-click "Restore from backup" | After the pre-upgrade copy (ARC-51) and the named, validated `.bak` (ARC-01, UX-51) ship. Manual recovery docs (DOC-01) cover it until then. | Part of audit PERS-03 |
| BL-P3 | Collapsible Files pane in the grid view, split out of grid maximise (FEAT-16) | Needs its own spec 005 amendment and decision. | Codex plan row "Monitoring: Focus and return in the grid" (collapsible Files); Codex audit, proposed next release §2 |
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
| BL-A3 | Navigator type-ahead does not select a project: typing "wor" with Billing API selected leaves Billing API selected (acodex, X11, 2026-12-01; reproduces on main 97aa2b2). Keys stay in the tree, so UI-01 holds. | Pre-existing defect, found while testing STB-02; not a 0.2.2 blocker. First check whether the tree sets a search column (Gtk.TreeView.set_search_column) and whether _select_allowed rejects the row the search lands on. |
| BL-A4 | Review the findings in the local CPU-leak audit report (`temp/cpu_leak_codex_audot.html`). | Owner requested backlog entry after the 0.3.0 release. Reproduce applicable findings against a pinned ATerm revision and record results. No release assigned. |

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
