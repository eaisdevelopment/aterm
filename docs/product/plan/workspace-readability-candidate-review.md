# Workspace/readability candidate review — 9 December 2026

Implementation is present in an **unpublished 1.5.0 candidate**. This is a
review checkpoint, not release approval or a claim that the full acceptance
catalogue passed. The owner's 8 December goal authorizes all rows below under
[specification 019](../../../specs/019-workspace-management/spec.md) and the
separate [readability specification 020](../../../specs/020-interface-readability/spec.md).
Earlier backlog implementation deferrals do not override that goal. Provider
work, automatic warning input and in-place project-folder changes stay outside
this delivery. The published installation remains 1.4.0.

## Consolidated draft integration

The isolated `integrate/workspace-review-complete-2026-12-09` proposal combines
the completed source-rollback actors, native resource-scrolling actor,
copy-budget failure tests and documentation. Its `aterm/` Git tree is
`2c147afc5d37f9291164ffe86dc02af5a139945e`, identical to the exercised runtime
below. This is a local draft integration, not a merge of source PRs into `main`.
The proposal's exact committed source/package markers, hashes, CI and fresh
verification belong to its generated review provenance and receipts. They are
separate from the historical checkpoint described below.

[PR #208](https://github.com/eaisdevelopment/aterm/pull/208) adds five WM-03
failure cases: entry-budget exhaustion, real directory-depth acceptance/refusal,
mid-stream cancellation and controlled-clock expiry. The file-operation suite
passes all 22 cases. Four isolated removals of the entry/depth/deadline/cancel
guards each fail at the expected assertion; original working files remain
unchanged. Interruption assertions forbid any further source read, including an
EOF read, without fixing an implementation chunk size. The clock test is not a
five-minute wall-clock run. No production copy code changes.

## Exact source and artifacts — exercised 0fc94d4 checkpoint

Runtime/source-export pin: `0fc94d4b5d5b14f4830dce409c661d33357ef8c1`,
[draft PR #203](https://github.com/eaisdevelopment/aterm/pull/203). Source,
package, full-history replay bundle and their receipts use this exact pin.
The later fixture-only [PR #204](https://github.com/eaisdevelopment/aterm/pull/204)
and [PR #205](https://github.com/eaisdevelopment/aterm/pull/205) supply additional
rollback evidence against that same application. This documentation branch
does not claim its own head was packaged or that the runtime suites ran on it.

Artifacts are in `/home/dev/aterm-candidates/combined-context-0fc94d4/`:

| Artifact | SHA-256 |
| --- | --- |
| `aterm-1.5.0.tar.gz` | `eb06b52349d6a5d691c7c7dac781862a0442282761c9f8946e3b08a0ef8a360d` |
| `aterm_1.5.0_all.deb` | `c5d5e8efcd65535de71e200a11a3bf7c781afbd2d963834ee1302c68254d742b` |

No 1.5.0 tag, public download, protected/source merge, QA approval, host install
or stable move is established by this checkpoint. Integration would require
freezing and checking the resulting exact revision through the normal runbook.

## Goal inventory

All entries are owned by Codex for the current delivery. “Exercised” identifies
the evidence below; it does not replace remaining human/independent gates.

| Goal item | Candidate behavior | Current evidence |
| --- | --- | --- |
| D29 / WM-01 | On-demand dedicated-server management; read-only inventory/resources, scoped diagnostics/history settings and verified session actions. Stop/restart explicitly enumerates and confirms destruction; unknown or changed scopes refuse. | Installed management: 262 X11 / 245 Wayland checks, 12 native interactions each. |
| D23 / WM-02 | Create one folder or empty file at the clicked Files directory, including root; cancel, invalid names, collisions and errors preserve existing paths. | Installed file operations: 208 checks per display, shared with D24. |
| D24 / WM-03 | Local cross-project Copy/Paste, off-thread bounded recursive staging and complete publication; no terminal clipboard use, symlink following, merging or overwrite. | Same file-operation reports; source/readers and clipboard preserved. |
| D25 / WM-04 | Each tab's circle uses its own activity palette, with neutral unknown/off states and accessible text. | Installed monitoring: 85 checks per display, shared with D26/D32; controlled activity clock is disclosed. |
| D26 / WM-05 | Process/CPU/RAM ascending/reverse sorting before the 20-row display limit; stable ties, unknown CPU last, choice retained through refresh. | Same monitoring reports; actual bounded sample exceeds 20 rows. |
| D27 / WM-06 | Explicit A–Z/manual heading choice without changing project-row selection. | Installed ordering: 90 checks per display, shared with D28. |
| D28 / WM-06 | Native project dragging and clicked-row/group move actions; persisted manual order survives A–Z and layout/restart. | Same ordering reports, including persistence-failure and visible pointer-target checks. |
| D30 / WM-07 | Atomic serialized recovery snapshots, latest 30 distinct valid entries, startup Restore/Start fresh; declining preserves ownership/history and subsequent tracking. | Five installed recovery phases and 58 checks per display. |
| D31 / WM-08 | Native Save Session As / Load Session at chosen paths; Home/last-folder chooser, validated metadata, atomic private save, overwrite/errors and dirty-file decisions. | 114 installed checks and 28 native interactions per display; original pane identity and zero input. |
| D32 / WM-09 | Retained observed project/tab event labels, truthful detected/no-longer-detected wording, bounded ring/count; raw IDs in explicit diagnostics. | Installed monitoring reports plus management diagnostic export. |
| D6 / WM-10 | Persisted ATerm interface zoom and desktop-default reset; system scaling respected. VTE and file-content fonts remain outside the controls. | Twelve installed UI cases exercise native zoom/reset, 100/125/200% zoom and scale factors 1/2. Twelve additional desktop-DPI 150/200% cases pass native scrolling to the process table/events and back to the top; the earlier controller manifest mismatch is retained below. Owner reading trial remains unperformed. |
| D7 / WM-11 | Release-pinned Debian artifact/checksum and installation/publication text; package lifecycle and source coexistence prepared. | Six backend lifecycle phases and eleven GUI/coexistence phases per display. Package publication still requires the exact-candidate owner decision. |
| Standalone UI-01 | Approved blue headings, teal field names/table headers, semibold values, selected text/backgrounds and visible **+ in [project]**. Styling is confined to ATerm chrome. | Twelve installed light/dark/HighContrast cases and 24 captures, active/backdrop/focus and contrast. Same pane/input, 32 ANSI cells/background/font and viewer-byte/font comparisons are retained. Owner reading trial remains unperformed. |

## Receipts and methods

The original receipts stay immutable; additional evidence is associated rather
than used to rewrite earlier rows or failed probes.

| Receipt root under `/home/dev/aterm-candidates/` | Scope and outcome |
| --- | --- |
| `core-complete-combined-context-0fc94d4/` | 70 automatable core jobs complete; two authenticated-agent jobs not run. Original matrix: 152 pass, zero fail, 44 not run. Normal module/source launchers map on X11/native Wayland. |
| `installed-combined-context-minimal-tools-0fc94d4/` | 24/24 installed feature/UI cases. Every case checks the actual installed import path, version and full marker. Native XTEST is routed through X11 or the private native Wayland compositor; APIs used for setup are identified by each actor. |
| `package-lifecycle-offline-0fc94d4/` | Six backend phases and eleven GUI/coexistence phases per display against published 1.4.0. Nine GUI phases use native controls and two separately observe normal launch/forced GUI exit. A package downgrade is distinct from restoring older config bytes. |
| `source-rollback-historical-all-panes-0fc94d4/` | Exact original 1.0 installers plus installed continuity/labels/Files rows and rollback on each display: 155 X11 / 158 Wayland checks. All six original/actor pane-process identities survive; raw readers receive zero input, exact original config/layout bytes return. |
| `installed-resource-scroll-dpi-matrix-0fc94d4/` | Twelve native light/dark/HighContrast cases at 150/200% desktop text DPI, 1440×900, app zoom 100 and scale 1. Native wheel reaches the process table and event footer, then restores the top without stealing focus or sending input. All children and the corrected exact-plan controller exit 0; 12 reports/48 captures independently validated, contrast ≥5.155. Same pane and ANSI/viewer invariants remain. No production layout change was needed: content below the viewport was reachable through the existing outer scroller. |
| `installed-desktop-dpi-0fc94d4/` | Earlier twelve DPI children exit 0, but the copied controller retains the old 24-case feature/UI list and exits 1. Separate copied-report validation passes without changing that raw verdict. The later scrolling matrix adds native reachability assertions and an exact predeclared 12-case plan; it does not erase the earlier mismatch. |
| `core-teardown-combined-context-0fc94d4/` | Twelve real process cases against 1.0; current close leaves no known descendants, baseline direct/wrapped leaves two/four, subsequently reaped. Adjacent processes survive. This is one display-independent process comparison plus separate normal-launch checks on both displays, not two native close-dialog trials. |

The original 1.0 pin is `b6ab9d17711b4870f40b42bfc5917b231e114e01`.
Rollback actor head is `be41ad307cac55b61a51c7cda27ea9930646b972` (PR #205).
It preserves existing checks/deadlines; export-marker provenance, GDK captures
and actual Weston resizing are recorded adaptations. Dirty choices, startup
recovery, rename responses and menu selection use fixture APIs; drags, context
clicks and Return use native input. Normal launch mapping is a separate receipt.
No uncoached answer or owner signature is inferred from these actors.

All listed containers were exactly identified, bounded independently and
removed after evidence transfer. The host test guard also reports cleanup and
exit zero for these successful runs. The earlier preparation/runtime failures
remain available. No owner profile, credential or live tmux server was used.

At runtime pin 0fc94d4, hosted test/launch/Wayland checks are green; the focused
GTK pump regression is red on the former helper and green on the corrected
helper, and all seven mutation faults are caught. The full consented spec-010
advisory checks 58 claims: zero DRIFT/unknown, 49 review and nine ok. Its paired
source review is reused from unchanged excerpts; it is not independent approval.
PR #205's test/launch/Wayland checks are also green at its exact fixture head.
The additional scrolling actor in [PR #207](https://github.com/eaisdevelopment/aterm/pull/207)
is `b44a2891ad5c3e7923c14c6404e070b0d895aa5e`, with all three hosted checks
green. Only test code changes; the installed application stays pinned to 0fc94d4.

## Retained failures and required disposition

| Observation | Evidence-based disposition |
| --- | --- |
| 069c127 X11 session chooser accepted without a filename; later dirty-save checks unexercised | Original failure retained. PR #198 observes focused location entry, exact typed/selected path and a single commit. The same installed app then passes, but the initial failure was not causally reproduced. Independent disposition remains required. |
| 43ca2d1 native Wayland viewer missed the third expected `w` | Diagnostic PR #199 records all three delivered keys and passes; the original loss remains unexplained, not waived. |
| ef6c95c ordering pointer targeted outside the collapsed navigator | Production minimum-width correction in PR #201 has red/green visible-target evidence and both-display installed replays. |
| ef6c95c Wayland management raw input contained late capability replies | PR #202 timing traces reproduce the late replies; PR #203 corrects starvation in the test GTK pump. Same installed app/actor then passes with early replies and zero reader bytes. No application/tmux filter or weakened zero-input assertion. |
| ef6c95c full baseline failed the X11 fixed heartbeat-progress check | Current 0fc94d4 full baseline passes; the earlier failure's individual cause remains unproven. |
| Missing Git, unused scrot dependency preparation, first historical screenshot-adapter TypeError and supplemental DPI manifest mismatch | Failures retained. Frozen original-tag export, removal of an unused capture dependency, and corrected shared-wait call change fixture preparation/mechanics, not product acceptance predicates. All12 intended DPI children pass, but the reused controller expects the previous 24-case list; a separate bounded validator checks their reports/captures and retains the raw exit 1. |

## Remaining completion gates

- The home review artifact `acceptance-review-scroll.json` associates 28 rows
  with current supplemental receipts while preserving every original verdict.
  The unchanged strict summariser still reports 152 pass / 44 not run / zero
  stale and exits 1. Qualify each method and remaining condition explicitly;
  supplemental automated receipts do not supply human answers or approval. Retained 016 conditions need explicit review of native/process method
  boundaries even though installed new-row and 1.0 rollback evidence now exists.
- Retain the additional desktop-DPI case validation alongside its original
  failed outer-controller verdict. The expanded scrolling run has an exact
  12-case plan, exit zero and independent copied-evidence validation. Neither
  result changes the older raw verdict.
- Record fresh C-01–C-04 comprehension, conditional 008/SC-005 participation or
  owner usage observation, and the approved readability reading trial. Neither
  preview approval nor automated contrast supplies those answers.
- Resolve B4/D8/008/SC-002 authenticated-agent availability without copying
  credentials or silently carrying a prior release exception forward.
- Obtain independent source/evidence review and dispositions for retained
  unexplained failures. Complete the exact-revision release checklist and
  protected integration, then freeze/check the resulting source/package pin.
- Only after that concrete result, request the exact-candidate publication and
  public Debian decisions. Stable movement remains a separate decision.

No configured knowledge vault was found (`memory/` and `knowledge-vault/` are
absent). Grounding uses the approved specifications, constitution, existing
actors, release/operations runbooks and copied receipts. Configuration is
private synthetic XDG/tmux/display data; provider credentials are not needed.
