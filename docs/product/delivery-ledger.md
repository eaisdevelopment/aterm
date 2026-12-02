# ATerm delivery ledger

H1 is active. The Activity Dashboard and Slave driver were integrated first.
The owner approved moving `stable` to 0.2.2. Both tags resolve to `cbaef45`.

The [roadmap](plan/product_plan.html) holds the complete scope, acceptance
criteria and gates. The [backlog](backlog.md) records parked and deferred
work. Milestone criterion numbers below follow the roadmap's order.

## H0 · Stabilize daily use (0.2.1 + 0.2.2)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| STB-05 | Grid launch target: '+' is insensitive in the group grid until a project is chosen, and names its target | — | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| STB-07 | Ambiguous tmux outcomes never delete a record or kill a session | QLT-01 | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| STB-17 | Reconciliation skips in-flight creations, and closing an Ended tab re-checks has-session | STB-07, QLT-01 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| STB-08 | A server ATerm starts gets its options in the same invocation | QLT-02 | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| STB-10 | Layout load names the live terminals it hides and defaults to 'Save Current Layout and Load' (D-03) | STB-07 | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| STB-14 | Bulk close is truthful: one frozen target set, processes per session, failures named | — | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| STB-11 | Undo residual: clear undo and redo on reload, and re-run the undo row | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| ARC-51 | Pre-upgrade config copy and a tested rollback to v0.1.0 (D-01) | QLT-01 | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| UX-50 | One vocabulary: Layout, Terminal, Session (D-02) | — | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| QLT-01 | Test isolation fixture for config and tmux | — | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| QLT-02 | Minimal live-tmux gate against a real private server, skipping visibly | QLT-01 | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| DOC-02 | Correct stale history evidence and the team-plan D1 CHANGELOG text | STB-08 | The interaction contract and verification report document tmux copy mode, the 10,000-line limit for new panes and the smaller limit in existing panes. [History documentation commit](https://github.com/eaisdevelopment/aterm/commit/20c1a13) |
| RSH-01 | Real-app probes: wheel over agents and Ctrl+Shift+V delivery | — | Probe recorded. [Evidence](../../tests/acceptance/rsh01-probes.md) |
| QLT-50 | Four comprehension rows, release-blocking from 0.2.1 (D-08) | STB-05, STB-14, UX-50 | The four questions are release-blocking under D-08. The 0.2.2 record traces all four on X11 and native Wayland. [Comprehension protocol](../../tests/acceptance/comprehension.md), [#59](https://github.com/eaisdevelopment/aterm/pull/59) |
| REL-01 | Ship 0.2.1 with pinned evidence and move stable to 0.2.1 after sign-off (D-01) | STB-05, STB-07, STB-08, STB-10, STB-14, ARC-51, UX-50, QLT-01, QLT-02, QLT-50, DOC-02 | Published [v0.2.1](https://github.com/eaisdevelopment/aterm/releases/tag/v0.2.1). |
| QLT-03 | Invariant guard tests and a mutation-sensitivity script | QLT-01 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| STB-06 | Size-capped reads with a byte-bounded undo, a separate tmux executor and one ps snapshot (D-14) | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| ARC-50 | Lifecycle operation token and generation counter on every async completion | STB-14 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| SEC-11 | SEC-01 residual: verify the pane's start path after creation | QLT-02, STB-07 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| SEC-12 | Sessions stop inheriting ATerm's PYTHONPATH | QLT-02 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| STB-09 | Save As for deleted files, unreadable layout files isolated, conflict copy names Save As | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| STB-02 | UI-01 residual: type-ahead test and grab_focus guards, including mapped-only focus (CRIT-08) | QLT-01 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| STB-04 | Degraded startup residual: non-modal discovery error and a missing-tmux dialog | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| DOC-01 | Operator documentation: isolation, recovery, trust model, server loss, worktree recipe | ARC-51 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| QLT-52 | One needs_display marker replacing the duplicated _display_available copies (0.2.2 or continuous, never a gate) | QLT-01 | The shared marker work from [#27](https://github.com/eaisdevelopment/aterm/pull/27) was refreshed against the 0.3.0 candidate. GitHub test and launch checks passed. A headless run passed 392 tests and reported 363 skips. Local display reruns are under review. [#95](https://github.com/eaisdevelopment/aterm/pull/95) |
| REL-08 | 0.2.2 follow-up patch gate | REL-01, STB-11, QLT-03, STB-06, ARC-50, SEC-11, STB-17, STB-04, DOC-01, QLT-53, PRF-07 | Published [v0.2.2](https://github.com/eaisdevelopment/aterm/releases/tag/v0.2.2). Owner approved the stable checkpoint. |
| SEC-13 | This VTE does not act on OSC 52: turn the probe behind team-plan D1's mouse-off into a test before mouse mode or a tmux-buffer bridge is reconsidered | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| QLT-53 | When the host cannot watch open files, the viewer says so and the reload tests skip with the real cause | QLT-01 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| PRF-07 | Measure open, first keystroke, reload and save at 1, 10 and 50 MiB, before and after the size cap | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H0.1 | 0.2.1 audit reproductions | Audit against the full criterion in the roadmap. |
| H0.2 | Bulk-close targeting and admission | The approved close list and apply step share a frozen target set. The admission guard covers process lookup, confirmation and kill results. [#9](https://github.com/eaisdevelopment/aterm/pull/9) |
| H0.3 | Creation timeout recovery | Unknown and Retry preserve the record after ambiguous creation. A definite miss is required before removal. [#5](https://github.com/eaisdevelopment/aterm/pull/5) |
| H0.4 | Quit and SIGKILL survival | Released 0.2.2 acceptance records normal close, SIGKILL and same-pane restart. [#59](https://github.com/eaisdevelopment/aterm/pull/59) |
| H0.5 | Fresh-server options | The dedicated server sets escape time, status and history options before the first session. [#4](https://github.com/eaisdevelopment/aterm/pull/4) |
| H0.6 | Rollback and documentation | The one-time pre-v2 copy and strict v0.1.0 recovery are covered by the ARC-51 tests. [#10](https://github.com/eaisdevelopment/aterm/pull/10), [rollback instructions](../releases/v0.2.1.md) |
| H0.7 | CI and mapped-window smoke | 0.2.2 tag CI passed. [Run](https://github.com/eaisdevelopment/aterm/actions/runs/46890939463) |
| H0.8 | Named and comprehension rows | Audit against the full criterion in the roadmap. |
| H0.9 | Release notes, tag and stable | v0.2.1 was published. The owner later chose v0.2.2 as the stable checkpoint. |
| H0.10 | History documentation | DOC-02 records the tmux history limit and describes which panes retain their earlier limit. [Interaction contract](../../specs/001-aterm-mvp/contracts/terminal-interaction.md), [verification report](../verification-report.md) |
| H0.11 | RSH-01 and spec 009 priority | Probe recorded. [Evidence](../../tests/acceptance/rsh01-probes.md) |
| H0.12 | 0.2.2 gate and full acceptance | Release published and stable approved. Use the candidate evidence in [#59](https://github.com/eaisdevelopment/aterm/pull/59) for the row-by-row audit. |

## H1 · Find and resume (0.3.0)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| FEAT-015 | Agent activity dashboard (spec 015) | — | Integrated first in [#62](https://github.com/eaisdevelopment/aterm/pull/62). History browsing preserves the activity clock under the fixes in [#90](https://github.com/eaisdevelopment/aterm/pull/90) and [#93](https://github.com/eaisdevelopment/aterm/pull/93). The exact 0.3.0 release candidate passed dashboard and Slave driver acceptance on both displays. |
| ARC-01 | Config schema residual: migration chain with backup, unknown-field rule and rollback test | QLT-01, ARC-51 | Schema v3 migrations landed in [#63](https://github.com/eaisdevelopment/aterm/pull/63). [#74](https://github.com/eaisdevelopment/aterm/pull/74) guards writes with unknown fields and identifies a validated backup on startup errors. The 0.3.0 candidate passed upgrade, rollback and same-pane checks from v0.1.0, v0.2.0 and v0.2.2 on both displays. |
| STB-12 | Save safety residual: File Info lines, ownership check and unwritable-directory message | — | File Info and save-safety reporting landed in [#65](https://github.com/eaisdevelopment/aterm/pull/65). The atomic-save follow-up passed 61 focused tests and live checks on both displays, including retention of unsaved edits and disk bytes when a save is refused. [#92](https://github.com/eaisdevelopment/aterm/pull/92) |
| ARC-05 | Persistence hygiene residual: write-target resolver, umask, tightening the config dir, dead code | — | Merged at `f94c10d`. Config and layout writes use their named paths. The viewer follows a link opened or chosen by the operator. The owner-controlled config directory tightened from 0755 to 0700 in an isolated launch. The focused X11 run passed 111 tests. [#68](https://github.com/eaisdevelopment/aterm/pull/68) |
| QLT-04 | Smoke test residual: seeded attach, SIGKILL with the same pane PID, and relaunch-reattach; broader live suite | QLT-02 | Merged at `6131242`. SIGKILL and reattachment passed on X11, native Wayland and [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46925628303). [#64](https://github.com/eaisdevelopment/aterm/pull/64) |
| QLT-05 | Fatal criticals, deterministic waits and shared fixtures (pyflakes linter done) | QLT-01 | Merged at `00d9010`. Both CI jobs passed, with GTK criticals fatal in the suite. Isolated X11 and native Wayland dashboard and restart checks also passed. [#69](https://github.com/eaisdevelopment/aterm/pull/69) |
| QLT-06 | Per-row pinned evidence fields and a generated verification report | — | Release verifier and CI in [#67](https://github.com/eaisdevelopment/aterm/pull/67). |
| QLT-51 | Measurement track at 12, 24 and 48 sessions, baseline vs candidate | QLT-01 | The private scale measurement covers 12, 24 and 48 attached sessions, idle and streaming. It records startup, project switching, RSS and CPU. The exact candidate was measured with the same runner. [Baseline, preflight and exact candidate](../../tests/acceptance/scale-results.md), [#88](https://github.com/eaisdevelopment/aterm/pull/88) |
| PRF-01 | Keystroke cost independent of file size, against the snapshot undo | STB-11, STB-06 | Merged at `cd4e0d4`. The focused viewer suite passed and the 20,000- and 200,000-line measurements record the coalesced edit behavior. [Measurements](../../tests/acceptance/prf01-results.md), [#70](https://github.com/eaisdevelopment/aterm/pull/70) |
| PRF-02 | Linear, batched file-tree fill with a row cap | — | Merged at `c1258b5`. The 10,000-entry mapped directory probe found the cap and Show All on X11 and native Wayland. Structural tests enforce batches up to 500 rows and discard stale fills. [#85](https://github.com/eaisdevelopment/aterm/pull/85) |
| PRF-03 | Grid reflow only on shape change, with a visible focus ring and label on the active tile | — | Merged at `78dcd05`. Thirty same-shape allocations caused zero cell unrealize events. The E9 run identified the focused grid cell, reflowed it and delivered an actual key to the same pane on both displays. [#86](https://github.com/eaisdevelopment/aterm/pull/86) |
| UX-12 | Terminal state on tab labels, navigator rows and the window title (attention tier 1) | ARC-02 | Merged at `701996b`. State labels and dashboard checks passed on X11 and native Wayland. The owner comprehension row remains a release-candidate check. [#80](https://github.com/eaisdevelopment/aterm/pull/80) |
| UX-13 | Project identity: refuse duplicate paths and disambiguate same-name projects | — | Merged at `879747d`. Duplicate path handling and name disambiguation passed targeted X11 and native Wayland checks. [#78](https://github.com/eaisdevelopment/aterm/pull/78) |
| ARC-02 | Id-keyed StateStore with in-place rollback and TerminalState events | ARC-50, ARC-01, QLT-02 | Merged at `e8d16b3`. Rollback, lifecycle and identity checks passed. Isolated dashboard tests and restart passed on X11 and native Wayland. [#72](https://github.com/eaisdevelopment/aterm/pull/72) |
| ARC-04 | Display-free SessionService | ARC-02, STB-06, STB-07 | Merged at `1edd872`. The branch passed 57 focused checks and SIGKILL with the same pane and PID on X11 and native Wayland. [#76](https://github.com/eaisdevelopment/aterm/pull/76) |
| FEAT-01 | Chord policy with its named exception, the D8 real-keyboard row and F10 cleared inside a VTE (D-05) | — | Merged at `e1ec460`. F10 reached focused VTE and stayed a GTK menu key elsewhere on X11 and native Wayland. D8 remains in the release-candidate checks. [#79](https://github.com/eaisdevelopment/aterm/pull/79) |
| FEAT-02 | Cross-project switcher 'Go to Terminal...' on Ctrl+Shift+P (D-05) | FEAT-01, ARC-02, UX-13 | Spec 008 is proposed for D-05(1), with implementation pending the owner decision. [#77](https://github.com/eaisdevelopment/aterm/pull/77) |
| FEAT-03 | Spec 009 history route: Shift+PgUp first, then the wheel (D-06) | RSH-01, STB-08, QLT-02, FEAT-01, SEC-13 | [Spec 009](../../specs/009-tmux-history/spec.md) and the keyboard route merged in [#81](https://github.com/eaisdevelopment/aterm/pull/81) and [#82](https://github.com/eaisdevelopment/aterm/pull/82). The wheel route merged at `1c26522` after 55 focused tests plus 50 X11 and 64 native Wayland checks, including Vim, htop, clipboard and the activity clock. [#83](https://github.com/eaisdevelopment/aterm/pull/83) |
| QLT-09 | Acceptance table amendments beyond the comprehension rows: daily-loop rows and an Orca row (D-08) | QLT-50, QLT-06 | Four proposed rows have first-run evidence on the exact 0.3.0 candidate `4755e73`. G-01 passed with 12 streaming panes and 24 correctly routed keys on X11 and native Wayland. G-02 restored the same panes after save-first, while plain load preserved the processes with their omitted associations unreachable in ATerm. G-03 verified the navigator keys once the list was focused. The tested Tab shortcuts did not leave VTE. G-04 recorded actual Orca utterances and same-pane reattachment. The ended tab announcement omitted Ended, and the Wayland speech probe used the outer X display for Orca. The four additional owner decisions are pending. [#108](https://github.com/eaisdevelopment/aterm/pull/108) |
| RSH-02 | BEL check (code-free) before the attention decision (D-04) | — | Recorded agent versions and settings, BEL counts from a replayed terminal workload, tmux flags across attach and native Wayland urgency. Claude's opt-in completion was unverified at the usage limit. The owner decided D-04(a) and (b) on 2026-12-02. [Evidence](../../tests/acceptance/rsh02-bel.md) |
| DOC-50 | Draft spec 010 'Terminal ownership and recovery' for the owner (D-07) | ARC-01 | [Spec 010](../../specs/010-terminal-ownership/spec.md), plan and tasks cover the FR-4 amendment, schema bump and same-pane acceptance. Spec Kit analysis mapped 13 requirements and acceptance criteria to nine tasks. The owner approved D-07(b) on 2026-12-02. [#75](https://github.com/eaisdevelopment/aterm/pull/75) |
| UX-11 | Clipboard contract changes: Ctrl+Shift+C copies; stale-selection clearing only if approved (D-12) | RSH-01, FEAT-01 | D-12(a) and (b) await separate owner decisions informed by daily-use evidence. RSH-01 verified the existing image-paste route and closed the trigger for D-12(c). [Probe](../../tests/acceptance/rsh01-probes.md) |
| REL-03 | 0.3.0 release gate | REL-01, REL-08, ARC-01, STB-12, ARC-05, QLT-04, QLT-05, QLT-06, ARC-02, ARC-04, UX-12, PRF-01, DOC-50, RSH-02 | Version and notes are staged on `main`. The current exact candidate is `4755e73`. Both CI jobs and all 110 technical acceptance results passed across X11 and native Wayland. The release verifier requires the four owner comprehension answers. [#91](https://github.com/eaisdevelopment/aterm/pull/91), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46955260088) |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H1.1 | Remaining Phase C/D work | Phase C/D residual work is merged and evidenced above. The exact candidate passed rollback, save safety, undo after reload and GUI crash survival on both display backends. |
| H1.2 | D-07(a) and move-only extraction | D-07(a) is recorded. StateStore and SessionService merged with rollback and same-pane evidence. [#72](https://github.com/eaisdevelopment/aterm/pull/72), [#76](https://github.com/eaisdevelopment/aterm/pull/76) |
| H1.3 | Consistent terminal state | The same state feeds tabs, the navigator and the window title. Exact technical checks and screen captures cover Detached and Ended. Owner comprehension remains open. [#80](https://github.com/eaisdevelopment/aterm/pull/80) |
| H1.4 | Approved terminal switcher and D8 | D8 uses real VTE and ordinary GTK input on both display backends. The switcher remains pending its own D-05(1) decision. [#79](https://github.com/eaisdevelopment/aterm/pull/79), [#77](https://github.com/eaisdevelopment/aterm/pull/77) |
| H1.5 | Spec 009 history route | Both history routes pass on the exact candidate, including clipboard, Vim and htop, and the activity clock during rapid browsing. [#82](https://github.com/eaisdevelopment/aterm/pull/82), [#83](https://github.com/eaisdevelopment/aterm/pull/83), [#93](https://github.com/eaisdevelopment/aterm/pull/93) |
| H1.6 | Spec 010 proposal | DOC-50 and Spec Kit coverage verified. The owner approved D-07(b) for 0.4.0 on 2026-12-02. [Spec 010 merged](https://github.com/eaisdevelopment/aterm/pull/75) at `2e36e20`. |
| H1.7 | BEL check and D-04 decision | BEL research recorded. The owner deferred Bell and approved persistent manual marks. [Evidence](../../tests/acceptance/rsh02-bel.md) |
| H1.8 | 0.3.0 release gates and measurements | All technical rows pass on the exact candidate. Scale measurements cover 12, 24 and 48 attached sessions. The four owner comprehension answers are pending. |

## H2 · Improve the monitoring workspace (0.4.0)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| FEAT-09 | Spec 010: outside-layout records and the recovery surface (D-07) | DOC-50, ARC-01, ARC-04, STB-07, STB-10 | Draft at `c9e13ae`. CI, 197 focused tests and live recovery passed. Exact H2 release acceptance remains open. [#96](https://github.com/eaisdevelopment/aterm/pull/96) |
| FEAT-08 | Spec 007 attention list with jump-to-next, sources chosen by D-04 after the BEL check | UX-12, FEAT-01, RSH-02 | D-04(b) approves persistent manual marks. The implementation at `29e40c3` passed 117 focused tests, 79 live X11 checks and 83 live native Wayland checks. Exact release acceptance and the RSH-04 operator trial remain open. [Spec #97](https://github.com/eaisdevelopment/aterm/pull/97), [implementation #98](https://github.com/eaisdevelopment/aterm/pull/98) |
| FEAT-07 | Spec 007 Bell source: bell badges labeled 'Bell' (D-04) | FEAT-08, RSH-02 | Owner-deferred on 2026-12-02 under D-04(a), including the Bell source for jump-to-next. Reopen after a daily-use trial shows a benefit. |
| RSH-04 | Attention operator trial | FEAT-08 | Verify scope and completion against the roadmap. |
| RSH-03 | Switcher return-pattern trial | FEAT-02 | Verify scope and completion against the roadmap. |
| FEAT-10 | Ended-terminal cleanup, explicit 'New terminal here' and an honest reconnect summary (D-11) | STB-07, UX-12 | Verify scope and completion against the roadmap. |
| FEAT-04 | Restore the last selected project and tab only, no cwd (D-10) | ARC-02 | Verify scope and completion against the roadmap. |
| FEAT-16 | Grid maximise and restore per tile (D-11) | PRF-03 | Verify scope and completion against the roadmap. |
| FEAT-21 | On-demand 'Copy diagnostics' summary, no log (D-11) | ARC-04 | Verify scope and completion against the roadmap. |
| FEAT-50 | 'Open project folder' through the default handler (D-11) | — | Verify scope and completion against the roadmap. |
| FEAT-05 | Terminal-tab menu with Rename, Copy session name, Detach and Close (D-11) | UX-14 | Verify scope and completion against the roadmap. |
| UX-14 | HIG and keyboard pass on existing chrome | — | Draft at `96384b8`. Navigator and file-tab popups use native GTK bindings and anchor to the current row or tab. Dialog mnemonics, destructive styling and inline rename validation passed. GTK can suppress hover text in a grabbed menu, so disabled actions also show their reasons in the label. Hosted X11 CI and launch passed. Both displays passed 112 focused tests, with 34 live X11 and 42 native Wayland keyboard checks. Local integration trial `7e97364` passed the same live keyboard routes. [#103](https://github.com/eaisdevelopment/aterm/pull/103), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46979396296) |
| UX-51 | Empty state with Add Project and plain recovery guidance | ARC-01 | Draft at `9caa968`. The empty-state action opens the existing chooser. The invalid-config dialog validates the recovery copies, reports their counts and leaves the original files and permissions intact. Confirmed loss retains the attachment diagnostic and requires an explicit new-terminal action. Hosted CI passed 785 X11 tests and launch. Native Wayland and X11 passed 109 focused tests each and 21 and 20 integrated startup checks respectively. [#102](https://github.com/eaisdevelopment/aterm/pull/102), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46976148623) |
| UX-16 | Accessibility: contextual names, state in accessible descriptions, announcements | UX-12 | Draft at `8cf2355`. Hosted X11 passed 790 tests and launch. A private X11 run with accessibility enabled passed 104 focused tests. Independent accessibility listeners received the reconnect summary, read-only and hard-link refusals, and the deleted-file save error on X11 and native Wayland. Native Wayland at 200% scaling verified contextual controls, long and duplicate names, and a 512 × 384 logical-pixel layout. The combined trial `cbe1110` passed the same native Wayland probe. D-08 still tracks formal Orca acceptance. [#104](https://github.com/eaisdevelopment/aterm/pull/104), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46982648144) |
| STB-13 | Viewer edge cases, plus the STB-03 residual on show_all | STB-06 | Draft at `098dc20`. The descriptor identity survives worker handoff and detects replacement before Save. Open and reload share the bounded reader. Continuous writes, cursor retention, failed-viewer recovery, and reactivation passed on X11 and native Wayland. Exact hosted CI passed 759 tests per display and launch. Integrated viewer preflight passed 31 X11 and 38 Wayland checks. [#101](https://github.com/eaisdevelopment/aterm/pull/101), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46973685080) |
| STB-15 | Start the tmux server in its own systemd user scope | STB-08 | Shipped in v0.2.2. [#58](https://github.com/eaisdevelopment/aterm/pull/58) |
| STB-16 | Record the server socket in window.json and warn on a TMUX_TMPDIR mismatch (D-14) | STB-07 | Verify scope and completion against the roadmap. |
| PRF-05 | Lazy attach for projects not yet shown, only if measurements justify it | ARC-04, QLT-51 | Measured 24 pairs on X11 and native Wayland at integration trial `cbe1110`. The 24-terminal X11 streaming case gained 576 ms at startup. Native Wayland startup gains varied and first visits were slower in all 24 pairs across both displays. The probe preserved the same panes and kept watched hidden terminals attached. Recommend retaining eager attachment for 0.4.0. Owner disposition pending. [Measurements](../../tests/acceptance/scale-results.md#prf-05-attachment-timing-experiment) |
| QLT-07 | Headless Wayland CI job and a real-VTE clipboard test | QLT-01 | Draft at `9ff31ac`. Hosted X11 and native Weston passed 754 tests each with zero skips, and launch reattached to the same pane after SIGKILL. Weston reported its actual Wayland backend and mapped ATerm. GitHub reported `main` unprotected with no active branch rules on 2026-12-02. Main integration and enforcement of the required Wayland check follow the 0.3.0 release. [#99](https://github.com/eaisdevelopment/aterm/pull/99), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46969538530) |
| REL-05 | Written release checklist and a tag-driven release workflow | QLT-04, QLT-06 | Draft at `803b333`. A hosted tag rehearsal in a private GitHub copy passed 754 tests per display, same-pane launch recovery and all seven mutations. The valid tag produced one draft with a byte-identical source archive and checksum. A second run preserved both asset IDs. Tag/version and changelog mismatches stopped at packaging. The local rehearsal also verified interrupted upload recovery and the published-release guard for `stable`. The completed 0.4.0 checklist remains open. [#100](https://github.com/eaisdevelopment/aterm/pull/100) |
| REL-04 | 0.4.0 release gate | REL-03, QLT-07, REL-05, STB-13, STB-15, UX-14, UX-16, UX-51 | Local integration trial `18b887d` combined the staged recovery, marks, Wayland CI, release tooling, viewer reliability and startup guidance drafts. It passed 197 focused tests per display, 182 live X11 and 199 native Wayland checks, and all seven invariant mutations. The official candidate gate remains open. |
| UX-52 | Reorder groups and projects by dragging, and make the menu items that already do it discoverable | ARC-02 | Verify scope and completion against the roadmap. |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H2.1 | D-07(b) ownership and recovery | Audit against the full criterion in the roadmap. |
| H2.2 | Approved attention sources and D8 | Audit against the full criterion in the roadmap. |
| H2.3 | Attention trial | Audit against the full criterion in the roadmap. |
| H2.4 | Keyboard and accessibility checks | Audit against the full criterion in the roadmap. |
| H2.5 | Required Weston CI | Audit against the full criterion in the roadmap. |
| H2.6 | 0.4.0 release gates | Audit against the full criterion in the roadmap. |

## H3 · Discovery-driven work and contract freeze (0.5 to 1.0)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| ARC-06 | Finish the controller split: viewer and layout controllers | ARC-04 | Viewer extraction is drafted at `766b46c` with green hosted X11, native Wayland and launch checks. The combined trial `92f8bf2` reduced `app.py` from 3,359 to 3,050 lines and full-application unit-test modules from 32 to 30. Live checks passed for viewer saves, reloads and same-pane behavior on both displays, Wayland keyboard navigation and save announcements. Broader local runs hit the host watch limit, which also affected the baseline capability probe. Isolated retries passed all four watch checks on each display. Saved layout extraction is drafted at `a2b90e7`. The 58 focused X11 tests and seven invariant mutations passed. In combined trial `fb276c1`, `app.py` is 2,781 lines. Live ownership and recovery passed 52 checks on X11 and 57 on native Wayland, including same-pane recovery, failed writes, and survival outside the loaded layout. Persistent marks passed 79 checks on X11 and 83 on native Wayland. The focused integration suite passed 82 tests on each display. Hosted X11, native Wayland and launch checks passed on the saved-layout draft. The GitHub merge tree matched the draft, and QA passed on the exact head. Follow-up `d0ea07e` moved saved-layout tests onto the controller and retained an end-to-end File menu test. All 37 affected test functions were retained. The combined trial `76a771a` has 28 full-application unit-test modules, down from 30 before the follow-up. It passed 96 focused tests on X11 and on native Wayland. Thirteen controller tests passed without a display, with five tests skipped that need real tabs. The new tests detected each seeded dirty-viewer and workspace-reset regression. Hosted X11, native Wayland, launch and exact-head QA passed again. The full-application test module limit and private access criterion remain open. [Viewer draft](https://github.com/eaisdevelopment/aterm/pull/106), [Viewer CI](https://github.com/eaisdevelopment/aterm/actions/runs/46990949519), [Layouts draft](https://github.com/eaisdevelopment/aterm/pull/107), [Layouts CI](https://github.com/eaisdevelopment/aterm/actions/runs/46992542244), [Standalone tests CI](https://github.com/eaisdevelopment/aterm/actions/runs/46993630033) |
| PRF-06 | Line numbers drawn in the view's left border window | PRF-01 | Verify scope and completion against the roadmap. |
| PRF-04 | Growing files: append fast path, fair debounce, size threshold | STB-06 | Verify scope and completion against the roadmap. |
| UX-15 | File tree keeps expansion, selection and scroll across refresh and project switches | PRF-02 | Verify scope and completion against the roadmap. |
| QLT-08 | Nightly soak and fault injection in isolation (informs, never gates) | QLT-02, QLT-04 | Verify scope and completion against the roadmap. |
| REL-02 | Pinned daily-driver install and a true version string | QLT-03 | Verify scope and completion against the roadmap. |
| RSH-05 | Operator interviews on editor handoff and return patterns | RSH-03 | Verify scope and completion against the roadmap. |
| REL-07 | 1.0: contract freeze, upgrade and rollback tests, user guide, support policy | ARC-06, REL-04, REL-05 | Compatibility CI draft at `b3647a0`. GitHub's merge tree matched the draft, and both display paths passed six scenarios using the actual historical writers and GUI loaders, including a same-schema reopen. Hosted suites passed 754 tests per display. The combined schema-4 trial `269f0c8` passed six scenarios on each display, preserving the original pane in every transition, including rollback to the pinned 0.3.0 candidate. Final release pins, the contract, documentation and sign-off remain open. [#105](https://github.com/eaisdevelopment/aterm/pull/105), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46988385568) |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H3.1 | Contract freeze and rollback fixtures | Audit against the full criterion in the roadmap. |
| H3.2 | Controller split | Viewer and saved-layout extraction are in draft. Verify the remaining application test boundaries and merge both slices before closing this criterion. [Viewer](https://github.com/eaisdevelopment/aterm/pull/106), [Layouts](https://github.com/eaisdevelopment/aterm/pull/107) |
| H3.3 | Discovery decisions | Audit against the full criterion in the roadmap. |
| H3.4 | 1.0 re-audit, release gates and sign-off | Audit against the full criterion in the roadmap. |

## Owner decisions

| Decision | Recorded state or next action |
| --- | --- |
| D-01 | (a), (b) and (c) decided 2026-11-30 (owner answers first_release and rollback). (d) is pending: the sign-off that moves stable, and the confirmation of the version mapping, are recorded when the 0.2.1 gate passes. Owner separately approved the 0.2.2 stable checkpoint on 2026-12-02. |
| D-02 | Decided 2026-11-30; ships copy-only in 0.2.1 (UX-50). |
| D-03 | Decided 2026-11-30; ships in 0.2.1 (STB-10). Two sub-questions (unknown-liveness presentation; gate scoring of Load Without Saving) open for the owner before the 0.2.1 release run. |
| D-04 | Owner decision, 2026-12-02. (a) Defer Bell badges and BEL-based jump-to-next until a daily-use trial shows they help. (b) Approve manual Marked flags and jump-to-next for 0.4.0. Viewing leaves the mark in place until the operator clears it. (c) Desktop alerts remain deferred until the Bell source ships. (d) The owner approved opt-in text-recency and Enter timing under spec 015 on 2026-12-02. [BEL evidence](../../tests/acceptance/rsh02-bel.md) |
| D-05 | (2) decided 2026-11-30; (1) when spec 008 is ready (December 2026 session, or between sessions). |
| D-06 | (a) Approved 2026-11-30. [Spec 009](../../specs/009-tmux-history/spec.md) covers the H1 keyboard and wheel routes after the RSH-01 result. [Constitution II](../../.specify/memory/constitution.md#ii-tmux-owns-terminal-lifetime-the-gui-only-attaches) uses the next minor version, 2.4.0. [MVP §5.3](../specification/ATerm_MVP_Specification.md#53-interactive-behaviour) covers bounded tmux history. (b) Ctrl+B remains the prefix under the existing parked decision. |
| D-07 | (a) The owner approved keeping outside-layout records on 2026-11-30. (b) The owner approved spec 010 for 0.4.0 on 2026-12-02, including the recovery surface under constitution principle I, the spec 002 FR-4 amendment, the schema version bump and the limit of 256 outside-layout records. [Spec 010](../../specs/010-terminal-ownership/spec.md) |
| D-08 | The four comprehension checks were decided 2026-11-30 and remain release-blocking. The separate recommendations for proposed G-01 through G-04 await owner decisions in QLT-09. D-08(b), the platform-capability proposal, remains open. [#108](https://github.com/eaisdevelopment/aterm/pull/108) |
| D-09 | (a), (b) and (c) decided 2026-11-30; (d) open. |
| D-10 | When spec 011 is ready: the March 2027 backstop, or between sessions. |
| D-11 | Each line when its spec is ready: the March 2027 backstop, or between sessions. |
| D-12 | December 2026 session, after RSH-01 |
| D-13 | (a) decided 2026-11-30. (b) proposed; for confirmation at the 0.2.1 sign-off or the December 2026 session. |
| D-14 | (a1), (a2) and (c) before the 0.2.2 tag; (b) by the March 2027 backstop |
| ARC-05 | Owner approval on 2026-12-02. Config and saved layout writes replace the named file entry. The viewer follows the target of a link the operator explicitly opens or chooses for Save As. This supersedes the roadmap's shared symlink resolver for persistence. |

## Follow-on workflow work

After the ATerm 1.0 delivery goal, integrate [JevMCP](https://github.com/eaisdevelopment/jevmcp) into the PDLC and SDLC runbooks. Set project scope and adopt it in task review, spec drift, code audit and CI triage.
