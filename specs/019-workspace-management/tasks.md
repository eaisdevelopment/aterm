# Delivery tasks

| Task | Status | Evidence / next action |
| --- | --- | --- |
| WM-01 D29 management | Implemented; native milestone verified with an unresolved earlier probe failure; final integrated review open | Dedicated-server inventory, verified detach/open/confirmed close, future-pane history, allowlisted export and complete-scope confirmed stop/restart-empty. See the D29 checkpoint below. |
| WM-02 D23 creation | Implemented; native milestone verified, final release acceptance open | Real root/folder menu creation, both Cancel choices, literal spaces, collision/invalid-name refusal on X11 and native Wayland. |
| WM-03 D24 copy | Implemented; native milestone verified, final release acceptance open | Cross-project native Copy/Paste, binary/empty recursive copies, clicked folder, collisions, inaccessible destination, symlink refusal, unchanged clipboard and readers; cleanup repair integrated. |
| WM-04 D25 indicators | Implemented; combined native milestone verified, final release acceptance open | Actual per-tab threshold colors, real-output reset, aggregate independence and neutral off/ended states on both displays. |
| WM-05 D26 process sorting | Implemented; combined native milestone verified, final release acceptance open | Native ascending/reverse heading clicks over more than twenty actual processes, mixed known/unknown CPU, arrows and refresh persistence. |
| WM-06 D27/28 ordering | Implemented; native milestone verified, final integrated release acceptance open | Explicit heading modes, schema-v5 persistence, within-group handle drags and boundary-aware menu moves. Both display native results are recorded below. |
| WM-07 D30 recovery | Implemented; native milestone verified, final integrated release acceptance open | Accepted configuration/tab capture, serialized bounded snapshots, startup Restore/Fresh/Cancel and preservation of newer canonical configuration. |
| WM-08 D31 session files | Implemented; native milestone verified, final release acceptance open | Native chosen-path Save/Load, mode-0600 atomic exports, overwrite/revision guards, dirty-viewer and ownership transaction. |
| WM-09 D32 event names | Implemented; combined native milestone verified, final release acceptance open | Real project rename and reader termination preserve old event names and use freshly observed names for later detection changes. |
| WM-10 D6 UI text sizing | Implemented; native scaling/reset milestone verified, final release acceptance open | View → Interface Text Size, persisted desktop-relative choices, font-aware process columns and scrolling. Preserve VTE/viewer content fonts. |
| WM-11 D7 Debian distribution | Unpublished candidate; installed GUI/coexistence verified on both displays | Actual 5653f32 package/source: eleven GUI phases each, including native save/reopen, installed downgrade with explicit config rollback, desktop precedence and source launch after purge. Exact-candidate publication remains open. |
| UI-01 approved readability | Native scaling/backdrop milestone and HighContrast regression verified; owner reading trial open | Six native input/scale/theme cases per display; measured contrast and actual inactive windows. Owner reading trial and final release review remain open. |
| Integrated/native/regression acceptance | In progress | 5653f32 full suites: 1,796 passed/zero skips each; mutation gate 7/7 caught. Files 208 checks each, monitoring 85 each, UI six cases each. Installed-feature replays and final runbook/human review remain open. |
| Release documentation/publication | Unpublished 1.5.0 review candidate prepared | Changelog, draft notes and local source/deb/checksums; final owner decision after complete candidate |

## Batch 1 verification

- Fresh origin/main verified at 3fc5c1919b96bd27a41a161717b1787fa999133d.
- Initial focused logic: 19 passed. Focused GTK/management: 66 passed.
- First broad X11 run: 1621 passed, five failed, five skipped. Not acceptance.
  The new backend imported subprocess outside the existing boundary (fixed by
  moving the bounded runner into tmux.py, without changing its invariant test).
  Private HOME hid user-installed pytest from subprocesses, and umask 077 changed
  permission fixtures and package directory modes. Corrected the workload to
  CI-style umask 022 and explicit existing pytest dependency path; test oracles
  were not relaxed. Added file menu entries legitimately revise its expected
  labels while retaining exact clipboard assertions.
- Focused management/files/failure/invariant replay: 160 passed, zero skips.
- Full X11 replay with private Xvfb/D-Bus/native keyboard/clipboard fixtures:
  **1648 passed, zero skips**, three deprecation warnings, exit 0; bounded service
  cleanup verified. Log and JUnit: /home/dev/temp/aterm-backlog-delivery-2026-12-08/
  x11-unit-batch1.log and x11-unit-batch1.xml. This supplements, not replaces,
  the pending feature-specific integrated native input acceptance rows.
- spec-010 advisory: 21 selected claims checked, zero DRIFT, 20 review, one ok,
  zero unverifiable after repairing a shifted menu excerpt. Reviewed all eight
  higher-risk groups (eight claims) and lower-risk ownership/absence/focus paths;
  no confirmed behavior change in ownership. The menu map now names the current
  enforcing View block. Full final-candidate review still required. Receipt:
  /home/dev/temp/aterm-backlog-delivery-2026-12-08/spec010-batch1.json.
- Native Wayland: normal application mapped inside a disposable existing image,
  but initial runner setup did not reach the unit suite (tmpfs execution, then
  missing git/mis-mounted worktree metadata). These are NOT accepted test passes;
  resolve environment and replay the same script. No image build/pull performed.
- Source syntax parsed (70 modules), git diff whitespace check clean.
  Host pyflakes unavailable; lint remains NOT VERIFIED.

File copy publication uses Linux renameat2(RENAME_NOREPLACE), with no replacing
fallback if unsupported. Primary API reference:
https://man7.org/linux/man-pages/man2/rename.2.html . No project-wide indexing or
background file watcher is introduced; recursive reads occur only for an
explicit Copy/Paste request.

The approved readability implementation is deliberately still a separate task.
D27/D28, D30/D31, D6, D7 and full D29 acceptance remain open. No release, install,
publication, owner-session change or goal completion is claimed by this batch.

## Frozen first-batch checkpoint

Candidate: **14cdbff2abee782bce265aa5b2d7b96811b514be**.
Draft PR: https://github.com/eaisdevelopment/aterm/pull/186 .
Native Wayland replay completed with **1648 passed, zero skipped** (four warnings),
exit 0. The mapped normal app and nine historical/current configuration-schema
cases also passed on native Wayland, retaining pane/session identity. The
existing image was reused with 2 GiB memory/no swap, 256 tasks, two CPUs, a
600-second deadline and a private compositor; no owner preview was changed.
The final replay adds the missing gio executable and existing read-only host
test libraries; earlier environment attempts and their nonzero results remain
retained as non-passes. Final log:
/home/dev/temp/aterm-backlog-delivery-2026-12-08/wayland-unit-batch1-gio.log.

Pyflakes 3.2.0 was downloaded as a distribution package and extracted only under
/home/dev/temp/aterm-backlog-delivery-2026-12-08/test-dependencies (no host package
installation). Lint of the first-batch aterm package passed, exit 0.

Next work remains the full listed scope. UI implementation has its own worktree
and specification 020; it is not part of the 1648-test feature checkpoint.


## D6 implementation checkpoint

The text-size branch is stacked on the standalone readability checkpoint, not
mixed into its source commit. Interface settings are read/written on the existing
file pool; one in-flight change is disabled until the durable result. Compare-
before-replace prevents stale writes. 100% removes the font rule and inherits
the desktop. Explicit sizes derive from the desktop font baseline on tagged
chrome leaves/lists, so nested headers do not double-scale. Theme/font/DPI
notifications reload that scoped provider; VTE and TextView remain excluded.
New notebook pages and tab labels are explicitly tracked, including the viewer's
Save button. Numeric process columns derive minimum widths from font metrics;
a vertical resource viewport keeps large readouts reachable at constrained height.

Evidence in /home/dev/temp/aterm-backlog-delivery-2026-12-08/:
- Preferences/controller: 18 focused checks passed; an initial missing GTK3
  version declaration caused a collection failure and was corrected explicitly.
- Initial wired run: 55 passed/one skipped (native clipboard fixture absent).
- Broad run: 1,669 passed/one failed; the exact menu list correctly flagged the
  new text-size submenu. Updated that declared UI expectation, preserving all
  prior entries. Not a final pass.
- A broad allocation-based discovery attempt caused excess layout work and a
  native deadline/quit failure. Removed it; notebook page-added tracking covers
  the observed missing chrome without scanning during every allocation.
- Final focused replay at that point: 65 passed/one skipped; native dark X11
  200% at 1100×800 passed with unchanged VTE font, file-content font/bytes and
  exact pane identity, zero reader input. The viewer Save control is now enlarged;
  process numbers fit their columns. Full final suites are still required.
- Settings tests also cover every supported percentage, external stale writes,
  failed saves, unknown/future data preservation and a fresh control instance
  restoring the last choice. Final replay after the last test additions pending.

No owner app installation, live server, credential profile or published release
was changed. D29 full actions, D27/28, D30/31, D7 and integrated acceptance remain
open; this does not reduce the active goal.


D6 at 5eba4cf: full X11 1,671 passed/zero skips. Native Wayland reached
1,656 passed but failed 15 cases and three teardowns with process/thread creation
EAGAIN at the existing 256-task container bound. Do not count this as acceptance
or increase the limit. Source inspection found interface settings were starting
file pools in build_window, including standalone widget-test windows that never
enter the application shutdown lifecycle. Moved the load to do_activate after
shutdown wiring; attach now only binds chrome, and start is idempotent. The menu
controller test asserts zero submissions on attach and one after repeated start.
Re-run the complete candidate on both displays at the original task limit.


## Verified D6 source checkpoint 1e987f3177f129df40ff05b10bbf177671cd207a

- Full X11: 1,671 passed, zero skips, four deprecation warnings, exit 0;
  x11-d6-activation.log/xml; bounded service cleanup verified.
- Native Wayland: 1,671 passed, zero skips, five warnings, exit 0; all nine
  schema continuity cases and all nine subsequent light/dark/HighContrast
  interface-menu renders (100/125/200%) passed in the same bounded disposable
  container at the original 256-task limit. Container removed on exit.
  wayland-d6-activation.log and d6-wayland-native/ retain the evidence.
- X11 nine-case D6 menu/render replay also passed after the last source edit:
  d6-x11-matrix-final.log and d6-native/. Both backends keep the exact private
  pane identity, unchanged VTE and file-content font, unchanged file bytes,
  zero unintended reader input and the + in [project] action. The Wayland
  compositor uses kiosk size (1600×1000); it does not prove requested 920px
  width. Native pointer gestures, actual inactive-window/display-scale states
  and the owner reading trial still need final integrated acceptance.
- Advisory spec-010 at this source: nine selected claims, zero DRIFT, eight
  review, one ok, zero unverifiable, complete. Reviewed the four higher-risk
  groups against the same unchanged load/ownership/recovery paths and spot-
  checked the menu/activation wiring. No confirmed ownership divergence;
  full release-candidate review remains required. spec010-d6-activation.json.
- Lint/diff checks pass. D6 is implemented and regression-tested; the full goal
  is still active. No installed app change, merge or public release is claimed.


## D27/D28 ordering checkpoint

- Backend: 98 config/model/layout checks pass. Editor/navigator: 31 pass.
- Heading/menu/drag-handle GTK replay: 68 passed, one skipped because the native
  clipboard fixture was not enabled. Exact schema/heading expectations were
  updated to v5 and the explicit mode menu; prior data-preservation assertions
  remain. Full display runs with the fixture are required.
- The header offers Alphabetical (A–Z) / Manual order. Handle presses on an
  inactive project suppress selection and preserve the selected project; label
  clicks retain their native route. Actual native drag gestures remain NOT
  VERIFIED. Drops carry stable IDs, accept only a same-widget source and a
  same-group target, reject stale layout revisions and publish only after the
  LayoutEditor transaction persists. No source-delete callback is used.
- Context-menu first/last moves are disabled. Manual mode enables within-group
  moves; failed writes restore mode, order and selection.
- Config schema v5 and a 4→5 migration preserve the previous alphabetical view
  and original-byte rollback copy. Named layouts retain mode and manual arrays.
  Clarified spec-010's historical introduction of ownership in v4 rather than
  falsely describing the new ordering field as that original v4 extension.
- Spec-010 advisory selected 33 claims. Initial moved excerpts produced four
  abstentions; two oversized replacements were then narrowed to enforcing
  ranges. Final map validates without truncation warnings: zero DRIFT, 29 review,
  four ok, zero unverifiable, complete. Read the changed config/serialization/
  transaction paths and the previously reviewed load/recovery call order; no
  confirmed ownership change. This is advisory evidence, not native acceptance.
  Receipt: spec010-ordering.json. Full final-candidate review remains required.
- Native pointer/keyboard validation, long-list drag scrolling, startup/layout
  mode round trips and complete X11/Wayland regressions remain open. Existing
  historical schema checks must replay for v5. No app install or release.

## Ordering native and regression follow-up (9 December)

- Fixed the real PyGObject drop hit-test return shape, added bounded edge
  scrolling during a held handle drag, and kept context-menu state lookup by
  ID. The original model-capture invariant remains unchanged. The navigator's
  column check now includes the manual-only handle and retains name/icon widths.
- Real pointer/keyboard probes pass on X11 and native Wayland: alphabetical /
  manual switching; retained manual order; within-group drags; cross-group drop
  refusal; project and group Move Up/Down; a held drag to an initially offscreen
  target; failed-write rollback. Four private reader panes retain their exact
  identities and receive zero bytes, including after ordinary Quit.
- Native probe corrections are explicit: await painted row allocations after
  rebuild; wait for modal keyboard focus before Return; move continuously while
  the Wayland drag-enter handshake establishes its seat grab. Earlier failed
  runs remain retained, including the modal-focus timeout and the input failure.
  Final logs: /home/dev/temp/aterm-backlog-delivery-2026-12-08/
  ordering-native-x11-context-final.log and ordering-native-wayland-context-final.log.
- Full bounded container runs pass **1,686 tests, zero skips on each display**.
  Native Wayland also passes all nine schema upgrade/restart/rollback cases for
  schema v5. Logs: x11-ordering-container.log and wayland-ordering-final.log under
  the same evidence directory. X11 schema replay also passed all nine cases
  (eight historical upgrade/rollback cases and current-schema reopening), exit
  0: x11-ordering-schema-final.log. Its first launcher omitted PYTHONPATH and
  failed before exercising the app; that failure is retained separately.
- The earlier host X11 full run passed 1,685 tests and failed one existing
  close-process uncertainty assertion. It is not a pass. A focused diagnostic
  replay kept all four close assertions unchanged and passed; it did not
  reproduce the uncertainty. Its cause remains unproven. The separate full
  X11 container run passed at the original resource bounds. No safety check,
  timeout or assertion was relaxed to obtain that result.
- Updated the shifted View-menu excerpt in the spec-010 map. Validation resolves
  all 58 entries and 26 exclusions, no truncation warnings. Nine affected app
  claims: zero DRIFT, eight review, one ok, zero unverifiable. Reviewed all four
  higher-risk groups, remaining lower-risk claims, load/persist/reset/reconcile
  ordering, worker/generation guards and recovery attachment. No confirmed
  ownership change. Receipt: spec010-ordering-app-final.json in that directory.
- Source and new native probe pass pyflakes and whitespace checks. Full D29,
  D30/D31, D7, other feature-specific acceptance and final integrated review
  remain unfinished. This checkpoint is not a release or goal completion.

## Workspace recovery storage checkpoint (9 December)

New workspace_document and workspace_backups modules implement WM-07/08's
metadata foundation without changing the running app. Full grounding is in the
plan. Documents freeze model fields and tab references as immutable bytes before
worker submission. UTF-8/JSON/schema/duplicate/unknown-field/ref validation and
the 10-MiB cap apply to chosen-file reads. A FIFO cannot block the reader. Regular
short reads are assembled; files changed during reading are refused.

Recovery keeps thirty distinct valid snapshots, makes revisiting an old state
latest, and rejects late lower-sequence work within the single history writer.
Failed publication preserves all prior points. Corrupt, unsupported and linked
points are preserved/reported, with no traversal. A new snapshot never replaces
an unknown same-name file; retention revalidates a point before removal. A failed
retention pass cannot let an older request replace a newer durable state.

Focused X11 document/history/workspace/invariant checks: **67 passed, zero
skips**, exit 0. Initial pure storage replay: 27 passed; final expanded pure
replay: 31 passed, followed by the additional collision case in the 67-test run.
A mistakenly named test-file argument caused a no-tests collection failure;
that receipt remains workspace-history-final.log, not a pass. Final component
receipt: /home/dev/temp/aterm-backlog-delivery-2026-12-08/workspace-history-x11-final.log.
Pyflakes and whitespace checks pass. Neither new module is mapped to spec 010;
ownership integration will require its mapped-file review when implemented.

Automatic capture, activation/shutdown ordering, the startup restore/fresh
choice, Save/Load choosers, dirty-buffer/ownership transactions and real native
acceptance remain unfinished. Full integrated regression remains required.
This storage checkpoint is not delivery of D30 or D31 and does not complete the
full owner goal.

## Automatic capture and startup recovery milestone (9 December)

- App activation inspects backups before reconciliation/attachment. First startup
  preserves legacy open-file references. Successful metadata writes and accepted
  file-tab changes trigger immutable snapshots. Failed configuration writes
  produce no accepted backup. The existing file pool drains one history write
  at a time with a bounded pending queue. Normal Quit waits for accepted writes;
  abrupt destruction leaves the last complete recovery point.
- Restore Latest / Start Fresh / Cancel are real startup choices. Fresh retains
  all live/unverified ownership and prior history, refuses the 256-record capacity
  overflow, and continues tracking the new workspace. An explicitly offered
  Keep Saved Workspace preserves canonical metadata that differs from the last
  completed backup. Late results after window destruction cannot persist or
  install a workspace. Snapshot records do not authorize adoption of live sessions.
- Component replay: 129 passed/one skipped because the native keyboard fixture
  was absent. The initial timeout was a restart test waiting for the new modal;
  tests now explicitly choose recovery. A test importing a seventh whole app
  module triggered the existing six-module invariant; moved its wiring scenario
  into the established app-shell module rather than weakening the invariant.
- The initial full display suites each passed 1,731 and failed one ownership
  cleanup test. Its disk-failure injection still addressed the old local writer;
  the app now supplies the shared accepted-write hook. Retargeted the injection
  to the actual app writer, preserving every record/byte/retry assertion. Focused
  failure replay: 37 passed; final late-callback/failure replay: 25 passed.
- Final full source replays: **1,733 passed, zero skips on X11 and native Wayland**,
  exit 0. Native Wayland also passes all nine historical/current schema cases.
  Existing pinned image only, original finite memory/task/CPU bounds, no build,
  pull, owner-container or live-profile changes. Receipts under
  /home/dev/temp/aterm-backlog-delivery-2026-12-08/:
  x11-recovery-final.log/xml and wayland-recovery-final.log.
- Real native input on both displays covers five separate GUI lifetimes:
  automatic capture without manual Save, abrupt GUI teardown, Restore Latest,
  Keep Saved Workspace when canonical metadata is newer, Start Fresh with
  continued capture, and Cancel without changing config/history. All three
  private reader panes keep exact identity and receive zero bytes throughout.
  No attachment clients exist before a startup choice. The absent fourth
  terminal stays Ended and is never recreated. Each display passes 58 assertions.
  Receipts: recovery-native-x11-guarded.log, recovery-native-wayland-guarded.log
  and recovery-native/*.json in that directory. GTK response helpers in the
  schema/component tests are not represented as native input evidence.
- Spec-010 map: retained all 58 entries and 26 exclusions, updating moved numeric
  excerpts. An attachment-failure abstention exposed a fragment missing the full
  final reconciliation branch. Narrowed wiring and paired the complete finish
  method; no spec requirement was removed. Final affected scope: 45 checked,
  zero DRIFT, 38 review, seven ok, zero unverifiable, complete. Reviewed all 18
  higher-risk groups/20 claims, skimmed remaining review claims and spot-checked
  two ok claims against load/persist/reset/reconcile/ownership/generation paths.
  No confirmed ownership divergence. Receipt: spec010-recovery-wiring-final.json.
- Production package/new controller and native probes pass pyflakes; whitespace
  check passes. D31 choosers/writes/load installation, complete D29 controls,
  D7 artifacts and the other goal's final integrated release gates remain open.
  No main merge, installation or publication is claimed by this milestone.

Hosted launch follow-up: candidate 2e481c passed the local full display suites
but the launch job in run 48201291478 failed because the old smoke launcher
reported the now-expected Recover last workspace dialog as an error. Retrieved
the exact job log (ci-launch-recovery-job.log). The launcher now requires an
explicit --recover-workspace opt-in on the relaunch phase, chooses that one
known dialog once, and still refuses every other/unexpected dialog. The first
launch retains its no-dialog assertion. A mapped window is reported only when
it is sensitive, after the startup choice. Server/pane/PID equality and two
distinct attachment clients remain required. The guarded local replay passed,
exit 0, preserving all three identities across SIGKILL; recovery-launch-smoke.log.
The new helper is component/smoke input control, not native keyboard evidence.
Hosted checks on the follow-up head remain required.

The same run's two suite jobs collected all tests but errored on fourteen
recovery cases: the helper named `setup` was interpreted as a legacy module
setup hook. A preserved copy of the committed test module reproduced all
fourteen errors with distro pytest 7.4.4; recovery-legacy-pytest-before.log.
Renaming only that helper and its calls leaves every test and assertion in
place. Recovery plus acceptance-isolation checks then passed: 35 tests, zero
skips, exit 0, recovery-legacy-pytest.log. This distro package was downloaded
and extracted into the private evidence directory, not installed on the host.
Pyflakes and diff checks pass for the follow-up. Hosted checks remain open
until the new exact head completes.


## D31 chosen-path session files

Implemented on the dedicated session-files branch, based on the D30 CI follow-up
d10ab965fd01c84567f99b5d1d70ae14e7ed41f6. That base now has successful hosted
test, launch and native-Wayland checks. No owner checkout, installed app, live
server, credentials or preview container was changed.

Save Session As / Load Session are separate File-menu controls alongside named
layouts. Native choosers begin at Home, retain the chosen folder during this app
instance and report the complete saved/loaded path. Exports freeze allowlisted
metadata before file-worker work. New files use atomic no-replacement publication;
existing supported documents require a distinct confirmation and revision checks.
Directory identity is pinned; failed/changed/unknown destinations are preserved.

External load validates before dirty decisions and prepares retained ownership
using current configuration only. Imported records cannot enable activity/driver
input: existing preferences follow current ownership; other entries default off.
Persist precedes reset, pending-file invalidation and reconciliation. Selection,
file references and automatic backups continue; missing sessions never restart.

Verification receipts are under
/home/dev/temp/aterm-backlog-delivery-2026-12-08/:
- Initial storage/controller/atomic/invariant checks: 40 passed, zero skips.
- Wired checks: 82 passed/one skip (native clipboard fixture absent), not full
  acceptance; session-files-wired.log. Integrated app round trip: one passed,
  session-files-app-roundtrip.log; real dirty Cancel/Discard and file-tab restore.
- Initial broad display suites: 1,758 passed/one failure each. The older D-02
  vocabulary guard forbade the owner-requested Save Session and Load Session
  labels. Kept every forbidden phrase and added a narrow exception for the two
  exact WM-08 labels only. Named layouts and internal names remain unchanged.
- Native final input: 98 assertions and 28 interactions on each display, through
  real File-menu pointer/keyboard input, native choosers and actual decisions.
  Covers Home/remembered folder, path entry, chooser cancel, new save, overwrite
  cancel/confirm, load cancel, dirty Save/Discard/Cancel, invalid-file refusal,
  file-tab/selection restore, ongoing backups and Quit. The same three private
  session/pane/process identities survive, with zero bytes in all raw readers.
  X11 uses XTEST; native Wayland uses XTEST into Weston's x11-backend native seat,
  not XWayland for the app. Logs: session-files-native-x11-menu-final.log and
  session-files-native-wayland-menu-final.log; JSON in session-files-native/.
- Earlier native probe failures are retained: initial mapping focus needed an X
  synchronization; xdotool type consumed a following command; GTK filename
  selection preserved a suffix without Ctrl+A; --sync mouse motion at the same
  position waited indefinitely. Corrected the harness's input sequence, not
  product behavior or native test assertions. No failed attempt is acceptance.
- Full final X11 suite: 1,759 passed, zero skips, exit 0;
  session-files-x11-final.log/xml. Full final native-Wayland: 1,759 passed,
  zero skips, exit 0, plus mapped app and all nine schema cases;
  session-files-wayland-final.log. Existing container image only, 2 GiB/no
  swap, 256 tasks, two CPUs and a 600-second deadline; no build or pull.
- Package/new-test/probe pyflakes and diff checks pass. A broader optional lint
  of the existing app-shell test module also reported its pre-existing fixture
  import/unused Path warnings; no package lint warning is hidden.
- Spec-010 advisory: map remains 58 requirements/26 exclusions; four shifted
  numeric app references repaired, new load enforcement paired without deleting
  requirements. Selected 19 claims: complete, zero DRIFT/zero ??, 17 review/two ok.
  Read all eight higher-risk groups/nine claims, skimmed the other eight review
  claims and spot-checked both ok claims. Capacity is refused by save_config
  validation before reset; failed writes preserve active layout/attachments;
  complete absence alone permits pruning; stale/closing checks prevent late load
  installation. No confirmed spec mismatch. Receipt: spec010-session-files.json.

This is an implementation/native milestone, not the completed full owner goal.
Complete D29 controls, D7 artifacts, combined-candidate acceptance and final
review/publication decisions remain open.

## D29 dedicated-server management checkpoint (9 December)

Implemented on feat/tmux-management-actions-2026-12-09, based on the chosen-path
session-file checkpoint 38d92ed3356ac16a5b93374f07b89f5f56da4e0f. Construction
remains inert; Management opens the inventory on demand. The window now has
verified Open/Detach Here/Close Session actions, the existing recovery entry,
future-terminal history settings, allowlisted diagnostics export and explicit
advanced Stop/Restart Empty Server controls. The user guide identifies these as
development-candidate features, not the published 1.4.0 interface.

Inventory uses one bounded native format expansion with an end marker, validates
server identity and attached-client counts, and supports a running empty server.
Unknown, stale or partial rows cannot authorize actions. Detach destroys only
this app's VTE client and invalidates prior state callbacks; reattach uses the
existing verified path. Confirmed single close reuses TerminalClose. Retained
sessions require recovery before a single visible-terminal close.

History is a strict versioned mode-0600 tmux.json preference, read on ordinary
terminal and Supervisor creation workers. The option is set before creating a
pane; existing pane capacities/history and processes remain unchanged. Export
shows its allowlist before a native Home/remembered-folder chooser, writes a new
private JSON file, refuses collisions and reports the full destination. It
never reads terminal contents, commands, environment, clipboard or credentials.

Server confirmation lists the complete known visible/retained scope, including
Supervisor. Worker checks verify native session identity, server PID/start ticks
and pane scope, then the native command queue checks the full fingerprint again.
An unknown session or a new pane appearing at that last boundary prevents Stop.
Verified process cleanup uses the existing pidfd/ancestry implementation and
reports uncertainty. Restart proves creation using a one-use configuration and
nonce, preserves an intervening server, and never recreates terminated sessions.
Ordinary Quit and layout bulk-close keep their existing scope.

Receipts are under /home/dev/temp/aterm-backlog-delivery-2026-12-08/:
- Backend/inventory/history/private-server checks: 87 passed, zero skips;
  management-backend-clients.log. Wired GTK/attachment checks: 78 passed,
  zero skips; management-actions-components.log. These selections overlap.
- Final added native scope-race replay: six server-control tests passed, zero
  skips, guarded exit 0 and cleanup verified; management-final-scope-race.log.
  Covers unknown/replaced/stale scopes, both last-moment session and pane
  additions, stop/restart-empty, PID reuse and intervening-server preservation.
- Final production-source full suites initially passed 1,787 tests each, zero
  skips, exit 0; management-x11-final.log and management-wayland-final.log. The
  subsequent expanded suite adds the pane-race test without changing production.
  Both expanded suites passed **1,788 tests, zero skips**, exit 0;
  management-x11-final-expanded.log/xml and management-wayland-final-expanded.log.
  Native Wayland also mapped the app and completed all nine schema cases.
  Existing pinned image only, finite 2-GiB/no-swap, 256-task, two-CPU and
  600-second limits; no image build/pull or owner-container changes.
- Real native X11 input passed 265 assertions and twelve dialogs, guarded exit
  0; management-native-x11-traced-final.log. Native Wayland passed 253 assertions
  and twelve dialogs, exit 0; management-native-wayland-input-trace.log. The app
  uses native Wayland; input reaches Weston's native seat through its X11 backend.
  Both exercise the main menu, owned/unknown rows, detach/reattach, single-close
  cancel/confirm, history cancel/save/new-pane effect, actual native export
  chooser, restart cancel/confirm and stopping the resulting empty server.
  Three original reader session/pane/process identities remain exact until the
  explicitly confirmed server restart, with zero unintended bytes. The extra
  single-close fixture and later enumerated server scope intentionally end.
- Earlier failures are retained and are not passing acceptance. Backend fixture
  attempts exposed empty-server/list-target assumptions and the inspection
  client's inclusion in the client loop. The final coherent inventory handles
  both. A detach unit fixture used the wrong VTE attribute. The initial native
  X11 probe checked navigation before its asynchronous verification completed;
  the harness now awaits the lifecycle and worker result.
- The initial native Wayland probe failed a compound identity-or-input assertion
  after creating a new terminal. It did not preserve which operand failed;
  therefore its cause is unproven, not claimed fixed. Separate identity/input
  assertions, bounded private-input diagnostics and a per-action zero-input
  oracle then passed without a production change. Keep this unresolved evidence
  limitation for independent/final integrated review; do not infer a product
  diagnosis from the later pass.
- Spec-010 map validation retains 58 requirements and 26 exclusions. Checked
  31 affected claims: complete, zero DRIFT, 29 review, two ok, zero unverifiable.
  Read all thirteen higher-risk groups/fourteen claims, skimmed the remaining
  fifteen review claims and spot-checked both ok claims. Persistence precedes
  reset/attach; capacity validation occurs before publication; incomplete
  discovery preserves ownership; recovery/adoption verifies native identity;
  existing visible-layout bulk-close scope and stale-generation fences remain.
  No confirmed mismatch; spec010-management.json retains the full raw report.
- Package, new tests and native probe pass pyflakes; whitespace checks pass.
  Native destructive fixtures disable scope creation; the new empty-server
  bootstrap with an actual host user-manager scope is not directly exercised
  here. Existing scope machinery remains reused, not replaced.

This is a draft implementation/verification checkpoint. Independent review,
the unresolved initial native-probe limitation, final combined acceptance,
Debian delivery and the exact-candidate publication decision remain open. No
main merge, installed-app change, owner-session action or release is claimed.

## D7 Debian builder preparation checkpoint (9 December)

Separate feat/debian-delivery-2026-12-09 worktree starts at management checkpoint
46d5f66779ebedafeca0b116bb4a73dbc4a8ce51. That draft PR194 has successful hosted
test, launch and native-Wayland checks. This packaging step does not alter any
application module, live install, config or session.

The builder now reads the launcher from the same extracted full source pin as
the application/desktop/icons and normalizes only its package-staging directories
to 0755. A private output folder stays private. Explicit --candidate prepares
review bytes without requiring/creating a tag; the source version must match,
and an existing tag pointing elsewhere is refused. The later tagged build of
the same commit has byte-identical output. No release tag was created by this
work; test tags exist only inside temporary fixture repositories.

Guarded evidence under /home/dev/temp/aterm-backlog-delivery-2026-12-08/:
- debian-pinned-launcher-before.log: one failure/two passes. Restrictive umask
  caused dpkg-deb to reject the 0700 control directory before the launcher check.
- debian-pinned-launcher-before-022.log: one failure/two passes. The independent
  pinned-launcher assertion showed local checkout bytes in the built package.
- debian-pinned-launcher-after.log: four passes, zero skips; pin preservation,
  private/ordinary umask reproducibility, archive root ownership and system-readable
  directory modes, version/pin refusal. Guard cleanup verified, exit 0.
- debian-candidate-before.log: candidate-without-tag failed because the old CLI
  did not accept --candidate. This is not a passing candidate build.
- debian-candidate-after.log: collection error from an incorrect release-export
  test filename; no tests ran, no acceptance claimed. The corrected command uses
  the existing test_release_archive.py module.
- debian-candidate-final.log: **nine package/source-export tests passed, zero
  skips**, exit 0 and bounded cleanup verified. Includes absent-tag candidate
  preparation, unchanged tag state, exact byte equality to the later tagged
  fixture build and conflicting version/pin refusal in both modes.
- Builder/tests pass pyflakes and whitespace checks. No changed file is mapped
  to spec 010, so this packaging-only scope is outside that advisory pilot.

Actual release-pinned .deb artifacts/checksums, final version/changelog,
clean install, upgrade, installed downgrade, remove/purge, source-install
coexistence, installed X11/native-Wayland GUI/identity/input evidence and the
exact-candidate public-distribution decision remain unfinished. This preparation
checkpoint does not satisfy WM-11 or complete the owner goal.

D7 disposable lifecycle follow-up:
- Builder checkpoint 8db68b46f23a944a05d982e0f54e61dcd93d114a (draft PR195)
  passed all hosted test/launch/native-Wayland checks. No app modules changed.
- Built genuine pinned 1.3.0 (25e49e1ddbd3dba304d7df7c7c689a2bb0cf46db) and
  1.4.0 (3fc5c1919b96bd27a41a161717b1787fa999133d) baseline packages, using
  the repaired builder under the bounded guard. Artifacts and checksums remain
  private in debian-baselines/ under the same owner-accessible evidence root.
- New tests/acceptance/debian_lifecycle.py refuses non-root, non-Docker,
  non-opted-in and network-enabled environments. Package inputs are explicit
  /packages files and expected full source pins. Uses a fresh private config,
  runtime, D-Bus and tmux socket in an existing disposable Ubuntu image.
- Real apt clean install → upgrade → installed downgrade → remove → reinstall
  → purge passed all six phases, exit 0. Actual CLI/dpkg versions, installed
  source markers, complete installed code/launcher/docs/desktop/icon removal,
  original server/session/pane/process birth identities, zero raw input, and
  byte-preserved valid configuration and named layout were required. Final
  log: debian-baseline-lifecycle-docs.log. Container limits: 1 GiB/no swap,
  128 tasks, one CPU, 150-second workload/175-second client deadline; network
  disabled, source/packages mounted read-only, no build/pull or owner container.
- Earlier lifecycle failures remain: initial/diagnostic logs exposed apt's
  --no-download also disabling local-file acquisition. Removing that flag did
  not enable the container network. The first successful local-acquisition
  replay covered the six package phases, but used opaque metadata and lacked
  the later installed-source checks; it is narrower evidence, not the final
  strengthened result. The next strengthened attempt (lifecycle-final.log)
  correctly failed because this slim image excludes package documentation.
  Read its actual dpkg configuration and the primary dpkg --path-include manual;
  the final fixture explicitly includes only ATerm's docs, retaining every
  documentation installation/removal assertion. No product assertion was relaxed.
- Final probe passes pyflakes and whitespace checks. These are backend checks
  of published-source baseline fixtures, not installed GUI/coexistence evidence
  and not acceptance of the new combined candidate. Repeat them with the final
  versioned candidate; the remaining WM-11 gates above are still required.
## File-copy cleanup follow-up (9 December)

WM-03 failure probe reproduced a defect: after copying read-only directories,
an injected publication failure left staging behind and masked the original
error with a PermissionError. The regression failed before the production fix;
the failing receipt is retained as file-copy-readonly-red.log under
/home/dev/temp/aterm-backlog-delivery-2026-12-08/.

Cleanup now pins staged directories with O_PATH/O_NOFOLLOW, restores owner
access through the pinned inode and removes entries relative to directory
descriptors. Links are unlinked without chmod/traversal; a changed directory
identity refuses cleanup. The source and published destination are never
chmodded or removed by cleanup. This uses the existing Linux-only copy contract.

Final focused X11 Files/copy/invariant run: 45 passed, zero skips, exit 0.
Coverage includes nested read-only trees after failed publication, an
inaccessible staged directory, external symlink targets retaining contents and
permissions, collisions and cancellation. Log: file-copy-cleanup-x11-final.log
in the same evidence directory. Source lint and whitespace checks pass.
No configured knowledge vault; unchanged WM-02/03 and existing file-operation
worker/configuration boundaries provide the task grounding. No credentials or
live profiles are read. Integrated D23/D24 acceptance and final-candidate full
regressions remain required; this is not a release or goal completion.

## Combined-candidate assembly (9 December)

The isolated integrate/backlog-candidate-2026-12-09 branch starts from Debian
checkpoint 62d84f045c062bc45bc9047a57bd5741c7f22b5a and merges the separately
reviewable file-copy cleanup d4f81365d9ad742bde8e88b1a18a407b9a6fbe47. Application
and test files merged cleanly. The sole conflict was the appended task evidence;
both complete sections were preserved. No protected/source PR was merged.

The new runbook helper's first use refused an untracked source branch because
this release repository has narrow fetch refspecs. Its follow-up fetches only
explicit requested source heads without changing configured refspecs. Missing
arguments, the owner checkout and a non-integration feature branch were refused
before mutation. A real merge then preserved this document conflict for repair.

Guarded combined Files/copy/invariant replay passed 37 tests, zero skips, exit
0 with cleanup verified; integration-file-copy.log in the existing evidence
directory. This is a focused integration check, not full candidate acceptance.

## 1.5.0 candidate and native Files milestone (9 December)

Runtime candidate: bda3395d04b9a859c95e4d950c723bb1b4d31844, draft PR196,
stacked on PR195. Includes the feature stack and separate copy-cleanup repair;
the working release version is 1.5.0. No tag, main/source-PR merge, host install,
publication or stable movement occurred. The new native probe/evidence commit
does not change application files; later source exports must record their own
full source pin rather than relabel these artifacts.

The source archive, Debian package, combined SHA256SUMS, draft notes and full
pin provenance are under /home/dev/aterm-candidates/1.5.0-bda3395d04b9/.
The exporter correctly refused the group-writable /home/dev/temp ancestor
(mode 0775); its rules and that folder's permissions were left unchanged.
The private direct-Home destination satisfies the exporter and is accessible
without navigating system temp. Receipts remain under
/home/dev/temp/aterm-backlog-delivery-2026-12-08/.

- Actual source/deb preparation: guarded exit 0 and cleanup verified;
  combined-candidate-build-home.log. The refused first attempt is retained as
  combined-candidate-build.log. Both artifacts derive from committed bda3395,
  with version 1.5.0 and recorded SHA-256, not dirty working-tree files.
- Actual candidate .deb lifecycle: six apt phases passed, exit 0:
  1.4.0 clean install → 1.5.0 upgrade → installed 1.4.0 downgrade → remove →
  1.5.0 reinstall → purge. Exact source markers/versions, both valid metadata
  files, server/session/pane/process births, zero raw input and installed-file
  removal were checked; debian-candidate-lifecycle-bda3395.log. This backend
  gate does not exercise GUI migration/reattachment or source-install coexistence.
- Correctly mounted combined suites: **1,795 passed, zero skips on X11 and
  native Wayland**, exit 0. Native Wayland also maps the app and passes all nine
  schema cases, whose receipts name bda3395. Logs:
  combined-x11-bda3395-pinned.log/xml and combined-wayland-bda3395-pinned.log.
  Existing bounded image only, 2 GiB/no swap, 256 tasks, two CPUs, 600 seconds.
  The first two logs without the -pinned suffix used the earlier management
  mount and passed 1,788; they are NOT combined-candidate acceptance. The mount
  was corrected explicitly and source revision/version checked before replay.
- Hosted test/launch/native-Wayland checks at bda3395 are successful. The full
  spec-010 map remains 58 requirements/26 exclusions. Full check completed all
  58: zero DRIFT/zero ??, 49 review/nine ok. Reviewed all 23 higher-risk groups/
  26 claims, skimmed the other 23 review claims and spot-checked the ok ownership,
  hints, capacity and menu claims. Verified unchanged prior enforcing files by
  diff against 46d5f6; read the current additional configuration, saved-layout,
  editor and recovery paths. The checker warned of one truncated generation
  pairing; the complete final callbacks and reset invalidation were inspected
  manually. No confirmed mismatch. Raw receipt: spec010-combined-bda3395.json.
- Native Files acceptance: **208 assertions / twelve dialogs on each display**,
  exits 0; files-native-x11-births.log and files-native-wayland-births.log,
  with files-native/x11.json and wayland.json. Actual GdkX11Display and
  GdkWaylandDisplay are asserted. Native Wayland input enters Weston's native
  seat through its X11 backend; the app has no DISPLAY and is not XWayland.
  Actions use physical pointer/key events, not direct callback activation.
- Covers root folder creation, file creation in the clicked folder with literal
  surrounding spaces, both cancellation choices, invalid path/name and file
  collision refusal, file Copy/Paste across real project switches, clicked
  destination targeting, recursive binary/empty-file copy, no-merge collision,
  inaccessible-target refusal, symlink-source refusal, preserved source bytes,
  no residual staging and unchanged terminal clipboard. Both original raw
  readers retain exact native identity and server/reader start ticks, with zero
  unintended bytes. Shutdown uses the app cleanup path, not a claimed native
  Quit gesture. Directory expansion is fixture setup; project selection and
  every Files action/decision are native input.
- Earlier Files harness failures are retained. The initial project click targeted
  an unexpanded row; exposing the fixture rows before native selection corrected
  that precondition. The next probe read a row before the post-write async scan
  published it; it now awaits the actual row and scan completion. No production
  behavior or assertion was weakened. Intermediate narrower 184- and 207-check
  passes remain logs, not substitutes for the final display/birth assertions.
- Final package/probe lint and whitespace checks pass. D25/D26/D32 native
  monitoring controls, final UI/D6 scaling/backdrop, actual installed X11/Wayland
  GUI and coexistence, final-candidate package replay, independent review and
  exact-candidate publication remain open. The original unexplained Wayland
  management probe failure remains disclosed; Files passes do not diagnose it.

This milestone advances the complete owner goal; it does not complete it.

## Combined native monitoring milestone (9 December)

Source HEAD 9528a5469b81a8d7989f09acafa42d347d65b376; application tree remains
b4f4fa070295b82fa6bf2235883d25febf1b1a6d, identical to runtime bda3395.
Hosted CI for 9528a54 is SUCCESS. The new monitoring probe changes no application
source or unit tests. Receipts are in the existing Home evidence directory
/home/dev/temp/aterm-backlog-delivery-2026-12-08/.

- X11: 85 assertions, one native rename dialog, zero unintended input, exit 0;
  monitoring-native-x11-painted.log and monitoring-native/x11.json. Guard
  cleanup verified. Actual GdkX11Display is asserted.
- Native Wayland: the same 85 assertions/one dialog/zero input, exit 0;
  monitoring-native-wayland-initial.log and monitoring-native/wayland.json.
  Actual GdkWaylandDisplay is asserted with DISPLAY absent from the app; native
  input enters Weston's seat through its X11 backend. Existing pinned image,
  network disabled, 2 GiB/no swap, 256 tasks and finite 180-second deadline.
- Native divider drag exposes the process headings. Each heading is clicked
  ascending then descending, compared with an independent comparator across the
  actual sample before its twenty-row limit. Twenty-five bounded private worker
  processes supply mixed names, RAM and known/unknown CPU. Visible direction
  arrows and preservation across a real five-second refresh are checked.
- Green/yellow/red tab glyphs use spec-015 controlled monotonic offsets, not a
  claim of ten minutes of elapsed wall time. Actual new PTY output resets Alpha
  to blue while Beta and its project aggregate remain red. Off/watching/ended
  indicators are neutral; timers preserve held resource-table focus, unobserved
  Enter clocks and zero raw input. Native monitoring-off clears Alpha's color.
- Native project rename freezes old detected-event labels. After a real sample
  observes the new label, explicitly ending only Beta's private reader produces
  the new project/tab name with truthful no-longer-detected wording. The footer
  excludes raw IDs; explicit diagnostic text includes them. Ring/count bounds
  and exact surviving server/session/pane/reader start identities are verified.
- Initial harness failures are preserved: an async-reconciliation dictionary was
  queried before entries existed, then the project menu targeted a stale
  pre-paint row after a navigator rebuild. The final probe awaits actual entries
  and a paint, and checks hit identity. No product assertion was weakened.
  Wayland logged a nonfatal GDK popup-parent unmap warning during shutdown; all
  input, identity and final assertions passed. This warning is not called fixed.
- Probe pyflakes and whitespace checks pass. Final UI/D6 true-scale/backdrop,
  installed GUI/coexistence, final candidate replay, independent review and owner
  publication decision remain open. Prior management limitations remain recorded.

The complete owner goal stays active; these are monitoring milestone results.

## Native UI/D6 scaling and HighContrast repair (9 December)

Application follow-up is limited to HighContrast chrome in aterm/ui_style.py:
SHA-256 c58e5ee2c373ae5bfc5485144f5801d0e4ce907a598d3e9fd7178de75b8f9018.
The existing full 1,795-test bda3395 results remain bound to that older source;
they are not final verification of this new repair. Prepared bda3395 source/deb
artifacts likewise need a new pinned export. All receipts below are under
/home/dev/temp/aterm-backlog-delivery-2026-12-08/.

- Actual native HighContrast exposed enabled Process headings at 2.981:1 on
  white; a heading-only correction then exposed inactive resource text at
  2.773:1. The independent 4.5:1 check was retained. The final provider resolves
  explicitly tagged ATerm labels/fields through native theme_fg_color, disabled
  labels through insensitive_fg_color and selected menus through the native
  selected foreground. It imposes no fixed HighContrast RGB/background or VTE/
  TextView rule. The focused style suite passes five tests, zero skips;
  ui-highcontrast-field-and-label-green.log. The visible-heading red regression
  is ui-highcontrast-heading-visible-red.log; the first unit fixture forgot to
  show its custom column widget and is not claimed as the correct red oracle.
- Final native matrices: **six cases on X11 and six on native Wayland**, exits
  0; ui-final-v4-x11-matrix.log and ui-final-v4-wayland-matrix.log. Each covers
  real View/menu input, actual backend type, persisted mode-0600 preference,
  exact window width, actual scale factor, active then true BACKDROP state,
  selected/context colors, unchanged VTE/file-content fonts and bytes, exact
  server/reader start ticks and zero unintended input. 100% cases first choose
  125% and then reset through the menu; no direct item activation in this mode.
- Cases (theme, interface zoom, logical width, actual display scale): light/100/
  920/1; dark/200/1100/1; HighContrast/125/920/1; light/125/1440/2; dark/200/
  1100/2; HighContrast/100/920/2. Height is 900 logical pixels. X11 uses a private
  xfwm4 inside Xvfb/private D-Bus; native Wayland uses existing Weston 13's X11
  backend, native seat input and --scale, not font-DPI emulation or XWayland.
- All measured enabled samples exceed 4.5:1: minima are 6.059 light, 7.247 dark
  and 5.155 HighContrast (selected text). Repaired HighContrast headings measure
  14.132 active / 13.775 inactive; resource values 13.885 / 12.978. Headers and
  selection are read from resolved GTK contexts, not only palette constants.
  Reports and active/inactive PNGs are in ui-final-native/ and ui-final-wayland/.
  Representative dark scale-2 and HighContrast inactive images were inspected.
- Native Wayland PNGs capture the actual private Weston output via its outer
  X11 display. Its inactive fixture partially occludes the app; active images
  and resolved inactive contrasts remain separately recorded. This is not a
  claim of every inactive glyph being visually inspected or of a human trial.
  The actual large-text viewport/scrolling and shortened titles remain visible
  in the screenshots, with + in Website intact.
- Harness failures are retained in separately named logs: initial keyboard
  assumptions did not select the first top-level menu entry; native navigation
  now checks actual selected items and sends bounded Down keys until the named
  target before Right/Return. Plain Xvfb lacked a WM for true backdrop. Initial
  Weston width doubled logical dimensions at scale 2 and is excluded. A local
  screenshot-helper name collision was caught by lint and one diagnostic run.
  Early per-case matrix names were reused before separate v2/v3/v4 log names;
  preserved-heading-fix-* and red unit logs retain the failures, and no earlier
  partial matrix is counted as the final twelve-case result.
- Probe/style/unit lint and whitespace checks pass. Full post-repair regression,
  exact final source/package and installed GUI/coexistence, remaining runbook
  acceptance, owner reading trial, independent review and publication remain
  open. The overall goal is active; no installed owner app or terminal changed.


## Installed GUI and source coexistence checkpoint (9 December)

Actual artifact source: **5653f32a140b0bca3680757bd04a3193eeab7dc2**, version
1.5.0; unchanged application tree 8f0b4db51b926b8d844bf56306a08b10a2a1b392.
The post-HighContrast full suites pass **1,796 tests / zero skips each** on X11
and native Wayland. Hosted test/launch/Wayland checks are successful for this
pin. The isolated mutation gate catches **all seven documented mutations**,
exit 0; mutation-5653f32.log. It runs against an archive of the exact commit and
restores every mutated file; it never edits the working candidate or owner tree.

Fresh, checksum-verified source/deb assets are under
/home/dev/aterm-candidates/1.5.0-5653f32a140b/ (unpublished). The actual package's
six-phase backend lifecycle passes; debian-candidate-lifecycle-5653f32.log.
Full-suite receipts: combined-x11-5653f32.log/xml and
combined-wayland-5653f32.log. All receipt names below are relative to
/home/dev/temp/aterm-backlog-delivery-2026-12-08/.

The new reusable tests/acceptance/debian_gui_lifecycle.py requires a network-none
explicitly opted-in disposable container. Only apt runs as root; GUI, source
installer and raw readers run as UID 1000 with private XDG/runtime/tmux state.
The actual baseline is published 1.4.0 at
3fc5c1919b96bd27a41a161717b1787fa999133d. No host install or owner preview changed.

- **X11: eleven phases, exit 0**, debian-gui-x11-reinstall.log and its directory.
- **Native Wayland: eleven phases, exit 0**, debian-gui-wayland-shared-uid.log
  and its directory. Worker logs assert GdkWaylandDisplay, with DISPLAY absent
  from ATerm and physical input entering Weston's native seat, not XWayland.
- Nine instrumented installed/source GUI phases per display use actual native
  Rename Project and File → Quit controls. They cover baseline read, candidate
  save/restart, installed older-code refusal of schema 5 with byte preservation,
  explicit documented schema-4 backup restoration/reopen, source-install save,
  package reading the same saved metadata, source after remove, package reinstall
  and source after purge. The original named layout remains byte-identical.
- Two additional normal-entry-point phases per display launch the unmodified
  /usr/bin/aterm and exported source bin/aterm. Native mapping plus actual
  attachment is checked before ending only that GUI via pidfd SIGTERM. These
  forced exits are explicitly not counted as ordinary native Quit. The normal
  source phase uses a fresh metadata clone to exclude a startup recovery prompt;
  the separate instrumented source phases prove shared-config interoperability.
- Startup recovery in instrumented phases uses the existing explicit fixture
  API choice; it is not claimed as native recovery acceptance. Nine native Quit
  actions are separate. Native recovery decisions have their own D30 probe.
- GIO resolves desktop entries system → user/source → system → user/source;
  source entry and eight user icons survive remove/reinstall/purge byte-for-byte.
  All system package files disappear after purge. Every transition preserves
  exact server/session/pane identities, server/reader start ticks, the hidden
  owned reader and **zero unintended input**. result.json records both full pins.
- Actual normal-launch and native-GUI screenshots were inspected. Wayland
  screenshots are the private composited output; a rename dialog may still be
  in its repaint/closing transition, so screenshots alone do not establish the
  saved rename. Durable configuration and subsequent native reopen assertions
  independently establish that result.
- Failed probes are preserved: the first screenshot helper depended on a missing
  test-only gi._gi_cairo bridge; actual Gdk root-window capture removes that
  dependency. A later purge followed complete apt removal and had no installed
  package to purge; the final sequence reinstalls and GUI-reopens before purge,
  matching the existing lifecycle gate. Neither failure changed app behavior.
- First Wayland compositor startup failed before ATerm: Pixman could not attach
  MIT-SHM to root-owned Xvfb from UID 1000 (xcb_shm_attach error 10). The diagnostic
  startup-trace log preserves this. The final probe starts its private outer
  Xvfb as the GUI user and retains compositor/console logs on failure. The
  application and compositor are still unprivileged; the assertions are intact.
- An early normal-launch preflight used an incorrect window class and timed out.
  Its trace showed the app in its main loop. The corrected same-PID/title check
  proved mapping/attachment without any app patch; it is not a startup defect.

Final installed-feature replay, release-row/comprehension acceptance, independent
review and the exact-candidate publication decision remain open. Prior unexplained
management-probe limitations remain disclosed; other passes do not diagnose them.
The complete owner goal remains active, with no release or stable movement.


## Installed feature replay and release-row audit (9 December)

The actual 5653f32 .deb, not /work application code, was installed into bounded
network-none containers. Every phase logs /usr/lib/aterm/aterm/__init__.py,
version 1.5.0 and checks the independent full pin. UID-1000 GUI children and
D30 child workers inherit /usr/lib/aterm before the read-only test checkout;
physical XTEST/native-seat input and private buses/state remain separate.
Receipts: /home/dev/temp/aterm-backlog-delivery-2026-12-08/
installed-features-5653f32/{x11,wayland}/.

- Ordering: **82 checks each**, exits 0. Recovery: **58 checks / five phases
  each**, exits 0. Session files: **98 checks / 28 interactions each**, exits 0.
  These are fresh installed-code replays, not relabeled historical passes.
- X11 management: **248 checks / twelve interactions**, exit 0, including
  unknown-scope refusal, detach/reattach, cancelled/confirmed close, future-pane
  history, diagnostic export, cancelled restart, restart-empty and final stop.
- Native Wayland management initially failed at the second history dialog with
  a native-dialog deadline. That complete run is not acceptance. Added failure-
  only dialog/focus/pending-action diagnostics without changing native inputs,
  deadlines or assertions. The diagnostic replay passed **254 checks / twelve
  interactions**, exit 0 (management-trace.log). It did not reproduce or explain
  the earlier timeout, so no product fix or causally resolved failure is claimed.
  The older creation identity-or-input failure also remains unexplained.
- Weston recorded an unmapped-surface/view warning in the private compositor;
  this is retained and not called fixed. Feature reports establish their own
  actual-input/process assertions, not compositor-wide absence of warnings.
- Full fresh spec-010 advisory at 5653f32: **58 checked; zero DRIFT / zero ??,
  49 review / nine ok**, complete. Read all **23 higher-risk groups / 26 claims**,
  skimmed the other 23 review claims and spot-checked ok ownership/hints/limits/
  menu claims. All seventeen mapped source files are unchanged since the prior
  bda3395 review. Actual persist-before-reset, capacity/absence, adoption identity,
  worker generation and reset invalidation were reread; no confirmed mismatch.
  The validator warns of one overlong generation pairing; complete local callbacks
  were inspected. Raw/spec review receipts: spec010-combined-5653f32.json and
  spec010-combined-5653f32-review.json in the same evidence directory.
- New GUI probe lint/whitespace pass. The guarded current-tree invariant suite
  passes **13 tests / zero skips**, exit 0, with service cleanup verified.
- After the diagnostic/gate edits, guarded invariants plus acceptance-summary
  checks pass **21 tests / zero skips**, exit 0, with verified cleanup;
  debian-gui-gate-invariants.log. Probe lint and whitespace checks also pass.
- The release gate now explicitly requires all eleven 019 rows plus 020/UI-01
  on both displays. This adds requirements; it does not invent passing evidence.
  Full baseline release/comprehension rows, remaining exact-candidate native
  replays, unresolved management failures, independent review, owner reading and
  publication decisions remain open. No source/feature PR is merged or published.


## Release catalogue completeness correction

Hosted CI at 59dba589542c3f49b4c9df18a46a097cc06f95df correctly failed both
full display suites: adding twelve required IDs without extending the retained
core replay catalogue violated its exact-authority test. Each suite ran 1,796
tests with **one failed / 1,795 passed**, zero skips; launch passed. This is an
introduced acceptance-tooling omission, not a product regression or accepted CI.
Raw job logs are preserved in ci-59dba58-first/ under the Home evidence root.

The catalogue, pinned-manifest guard, inventory/assembler counts and completeness
tests now retain all 74 inherited plus twelve earlier feature IDs and add all
**twelve 1.5 workspace/readability IDs: 98 requirements / 196 display rows**.
Those new rows explicitly remain Not run in the retained core driver: no old
receipt, generic job success or scripted text can promote them. Their separate
exact-candidate native/installed-app and human evidence is still required by
the normal release gate. This is an inventory extension, not a waiver or a
claim that native feature probes have become core replay jobs.

Added a regression proving a valid old workspace receipt cannot promote any
new milestone row. Exact set equality, the original 74+12 split and every prior
receipt/cleanup/hash test remain. Fresh guarded catalogue/acceptance/invariant
checks: **60 passed / zero skips**, exit 0, cleanup verified;
release-catalogue-98-focused.log. Source-only plan enumerates 98 IDs and twelve
explicit pending conditions; release-catalogue-98-plan.json. Lint and whitespace
checks pass. New full display CI is required after this correction.

The historical manual acceptance guide now distinguishes ordinary Quit from
the explicitly confirmed D29 server-management exception. A separate operations
helper draft PR192 adds exact-head read-only failed-job log retrieval; it was
verified against the actual failures and rejects a changed head before creating
any output. No external log-review service or CI rerun was used.


## Outer-controller correction and fresh installed Files/monitoring

The first catalogue correction at 18b94a5 extended the inner plan but missed the
outer Docker controller's independent fixed 86/172 validation. Hosted full X11
and native Wayland each correctly failed **eleven tests / 1,786 passed**, zero
skips; launch passed. The recording-manager tests stopped at plan validation
before reaching their lifecycle/teardown scenarios. Both complete job logs are
preserved in ci-18b94a5-complete/; no failing test was skipped or retried as green.

Both outer validations now require 98 IDs / 196 display rows and retain all
scope, receipt, exact-CID cleanup and hash checks. Unsupported new milestone
passes are rejected alongside the existing human-condition refusal; a new outer
regression proves that rejection. The existing malformed-plan, timeout, cleanup,
failed-scope and optional teardown tests retain their original expectations.
The broader guarded replay/controller/summary/invariant suite passes **118 tests,
zero skips**, exit 0, verified cleanup; release-catalogue-98-outer-controllers.log.
The complete unchanged-runtime **X11 suite passes 1,798 tests, zero skips**, exit
0, inside the bounded network-none image after this correction;
release-catalogue-outer-full-x11.log/xml. Its read-only checkout emits one cache
write warning alongside four GTK deprecations. Fresh hosted full display CI is
still required on the next commit; these logs do not claim that future result.

Actual 5653f32 installed-package follow-up, each using UID 1000/private native
input and asserting the installed source/full marker rather than /work code:
**Files 208 checks / twelve dialogs each**, and **monitoring 85 checks / one
dialog each**, exits 0 on X11 and native Wayland. Final reports/logs are under
installed-features-fm-5653f32/{x11,wayland}/ in the Home evidence directory.
Readers retain exact server/session/pane/process births and zero input; clipboard
and original copy-source bytes remain unchanged. Wayland retains the disclosed
nonfatal popup-parent warning. These fresh installed replays supersede the
historical-only limitation for these feature milestones, without diagnosing the
separate management failures or satisfying owner/human rows.

Application code and prepared assets remain at the same 5653f32 runtime tree;
this follow-up changes acceptance infrastructure only. The full original goal
and its remaining independent/human/exact-publication gates remain open.

## Packaged interface/color preservation checkpoint

Hosted test/native-Wayland/launch CI is SUCCESS at
aceeb795aef73bf001251a23328ddfc9ffffa56c. The application tree and prepared
package remain unchanged at the 5653f32 runtime pin.

Twelve final packaged native UI/D6 cases pass (six per display) with actual
scales 1/2, light/dark/HighContrast, zoom/reset and active/inactive states.
The stronger oracle compares all sixteen foreground and sixteen background
ANSI sample cells plus the actual terminal background, before/after native
menu actions and BACKDROP. VTE/viewer fonts, file bytes, original process births
and zero reader input remain checked. Minimum measured UI contrast is 5.155:1.
Methods, failed coordinate probes, the diagnosed synthetic submenu key-serial
race, result paths/hashes and physical/owner limits are recorded in
specs/020-interface-readability/tasks.md. This is acceptance-tooling work only;
it does not diagnose the two retained management failures or satisfy unperformed
baseline/human/publication gates.

## Fresh retained baseline discovery at 2995b1b

The full-history clean source bundle includes the exact candidate HEAD and
release tags, with SHA-256 43e46905d2c94950f06259a2c71efdae721e031426452c6b8e5229d56f53abd1.
The bounded existing-image/systemd controller runs a private UID-12345 checkout,
disconnects preparation networks before replay, and owns only its nonce-labelled
container. No owner container or profile is used. Evidence lives under the
private Home parent /home/dev/aterm-candidates/.

- core-normal-2995b1b: actual unmodified python-module and source launcher
  mapping/attachment pass on both displays, controller exit 0 and exact container
  removal verified. Its 196 release rows remain Not run; normal launch is an
  independent prerequisite, not evidence for those rows.
- core-baseline-batch2-2995b1b: config-error, f4b, grid, pointer and programs,
  plus normal launch, complete on both displays. The strict assembler promotes
  ten requirement/display rows, leaves 186 Not run, no failed rows. Controller
  exit 0, evidence copied and exact container removal verified. This is a partial
  baseline replay, never full release acceptance.
- The first batch's X11 workspace exercise passed its existing layout/input/
  close checks, then restart blocked in the new WM-07 recovery dialog. Read-only
  xwininfo on that fixture's actual display confirmed "Recover last workspace?";
  its original 70-second driver deadline failed honestly. X11 lifecycle's first
  ordinary close/identity/input checks passed, then the crash child similarly
  stopped before its ready signal. These failures are retained as failures.
- Adapt only the two legacy component setups to explicitly answer the actual
  mapped recovery dialog through Gtk.Dialog.response. Workspace restart chooses
  Restore Latest. Lifecycle restarts keep the persisted configuration when it
  differs, otherwise restore the matching backup. SIGKILL can follow config
  persistence before backup completion, so blindly restoring an older snapshot
  would invalidate its original created-pane persistence scenario. All original
  layout/session/process/input/no-recreation assertions and deadlines remain.
  Logs explicitly identify fixture API setup; it cannot satisfy native D30 or
  normal-entrypoint acceptance. Separate WM-07 native checks remain required.
- After both adapter edits, guarded replay/controller/summary/invariant checks
  pass 86 tests, zero skips, exit 0 and cleanup verified. Lint/whitespace pass.
  The first focused invocation named a nonexistent test file and collected zero
  tests (exit 4); that log is retained, not counted as verification. Final log:
  /home/dev/temp/aterm-backlog-delivery-2026-12-08/core-startup-adapters-final-focused.log.
  Actual adapted native reruns and the remaining baseline are still required.

Prepared review assets at /home/dev/aterm-candidates/1.5.0-2995b1b36d14/ include
source, .deb, checksums and provenance at the full 2995b1b pin. A file-by-file
package comparison with 5653f32 finds only _version.txt and source-revision
changed; every application byte is identical. These are unpublished review
bytes, not approval or acceptance of a later pin. All three hosted CI jobs pass
at 2995b1b; subsequent adapter commits need their own CI and frozen receipts.

## Explicit startup setup replay and further baseline findings

At 43e31d4de2ebdf400bb62bb4eeba84fca2fd6153, actual normal launch, workspace
and lifecycle replay complete on both displays: 34 passed requirement/display
rows, no failed rows and 162 Not run in that partial matrix. Controller exit 0,
evidence copied and exact container removal verified. Receipts are under
/home/dev/aterm-candidates/core-startup-adapters-43e31d4/. Logs prove both
Restore Latest and Keep Saved Workspace were actually selected by the disclosed
fixture API; all original crash/session/input assertions remain. Hosted test,
Wayland and launch CI also pass at this head.

The first 2995b1b batch remains failed (22 passed / 34 failed / 140 Not run),
with both restart setups failing on each display and clipboard/Files completing
on both. Do not relabel those old receipts. The third discovery batch remains
failed (14 passed / 30 failed / 152 Not run), with exact container removal:
/home/dev/aterm-candidates/core-baseline-batch3-2995b1b/.

- Verified-created uses a second copy of the same verified lifecycle script;
  it reproduced the same missing recovery answer. Apply the existing lifecycle
  adapter to both copies, retaining the separate job/receipt oracles.
- Activity exercise passed its clock/input/history/opt-in checks on each
  display; restart blocked before application.visible. Add an explicit
  --restore-workspace-fixture option, permitted only for restart and supplied
  only by the retained component restart driver. Its response is logged as API
  setup; this is not native WM-07 acceptance or an application behavior change.
- Native Wayland keys failed wheel.coalesced-up with no captured wheel events.
  Add actual VTE-relative pointer position, VTE allocation/origin and the old
  requested window-relative point to the failed-check diagnostics. Preserve
  actual seat input, coalescing/PTY/identity assertions and deadlines.
- Native Wayland viewer failed append.producer-wrote: its disk and clean buffer
  still contained the preceding replacement. Add private fixture byte/commit
  tracing to distinguish missing/wrong input from a producer or monitor error.
  Do not turn the earlier partial viewer checks into a passing viewer job.
- X11 keys/viewer, both feature-unit/key-policy/policy-unit jobs completed.
  The two Wayland failures remain unexplained until the diagnostic replay; a
  passing replay alone will not be called a causal fix.

After these fixture/diagnostic edits, the guarded materialization/controller/
summary/invariant suite passes 86 tests, zero skips, exit 0 and verified cleanup;
core-diagnostics-and-startup-focused.log in the Home evidence root. Lint and
whitespace checks pass. Native diagnostic replay and new exact-head CI remain
required. Full original release/comprehension, independent review and exact-
candidate publication gates stay open.

## Native diagnostic result and wheel target correction

The diagnostic replay at ebb0ccfaaa88809608615cdcab4c4edcb7d07d23 completes
activity and verified-created on both displays, including the explicit logged
startup responses and original persistence/crash/input assertions. Both viewer
jobs complete with three literal w bytes in the producer and VTE commit traces.
That does not reproduce or explain the earlier Wayland append failure; it stays
an unproven limitation, not a claimed fix. Hosted test/Wayland/launch CI is green
at ebb0ccf. The diagnostic group itself remains failed: 31 passed / eight failed /
157 Not run, controller exit 1 and exact container removal verified. Receipts:
/home/dev/aterm-candidates/core-diagnostics-ebb0ccf/.

The Wayland wheel failure reproduces with decisive geometry: requested window
point [682,384], VTE origin [235,98], VTE allocation [447,669], actual VTE-relative
pointer [447,286], no scroll events. x=447 is outside a 447-pixel-wide VTE.
Replace only the fixture's window-fraction target with the actual mapped VTE
center. Independently require the real pointer to enter that allocation before
injecting the unchanged three-wheel sequence. The TUI loop explicitly targets
each program VTE. Original coalescing, report-byte, no-input and identity checks
remain; no application code, timeout or expected result changes.

Post-edit guarded replay/controller/summary/invariant checks pass 86 tests,
zero skips, exit 0 and verified cleanup; core-native-wheel-target-focused.log.
Lint/whitespace pass. Actual corrected native keys replay remains required.

## Wheel completion and ownership restart setup

At 1b8a0fcc8154a7c91edd9daf4f0ddc6354368bb2, the corrected key/wheel job
completes on both displays, including original coalescing, TUI mouse-report,
history/input and identity checks. Its partial matrix has ten passed / zero
failed / 186 Not run, controller exit 0 and exact container removal verified:
/home/dev/aterm-candidates/core-wheel-1b8a0fc/. All three hosted CI jobs pass.

The next group completes switcher-targets (all sixty targets), contract and
lifecycle jobs on both displays, but ownership-created restart waits at the
new recovery prompt after its create/load/ordinary-quit checks passed. Its
original deadlines fail on both displays. The group remains failed overall:
two passed / four failed / 190 Not run, controller exit 1, exact container
removed; /home/dev/aterm-candidates/core-baseline-batch4-1b8a0fc/.
Composite release rows are not promoted from a subset of passing jobs.

The created-ownership, ownership-lifecycle and manual-mark retained restart
adaptations now explicitly activate through workspace_startup_fixture.py.
Continuity opts in only for restart with --saved-workspace-fixture. The helper
answers only the exact mapped WM-07 prompt during that activation, choosing
Keep Saved Workspace when available, otherwise Restore Latest. It removes its
timer on success/error and cannot answer later dialogs. Its JSON describes API
setup, not a passing recovery check: legacy direct-destroy phases need not have
finished a backup. No original assertion, deadline or native input was changed;
no normal launch, corrupt-config prompt or native WM-07 probe is intercepted.

Five real GTK dialog tests independently verify both choices, refusal to answer
different titles/text, no response to later decisions and timer cleanup when
activation raises. Combined guarded X11 replay/controller/summary/invariant/
isolation checks pass 112 tests, zero skips, exit 0 and verified cleanup;
/home/dev/temp/aterm-backlog-delivery-2026-12-08/core-owner-startup-real-dialogs.log.
Lint and whitespace pass. Actual adapted ownership/mark/continuity replays and
new exact-head CI remain required. Spec-010 preview selects zero claims for
these acceptance-only files (outside the pilot; no external send), recorded in
spec010-startup-fixture-scope.json in the same Home evidence root. This is not
a full spec or release acceptance claim.

## Ownership completion and remaining panel/continuity fixture contracts

At 86922e35dfd6ef4bda325d98862952c2a12ed6cb, created ownership, ownership
lifecycle, manual marks, their focused unit job and strict schema compatibility
complete on both displays. Actual dialog API setup is disclosed; original
failure/rollback/adoption/persist-before-attach, same-pane and input assertions
remain. Continuity fails separately: the X11 restart restores the deliberately
saved project choice, while its old assertion expected None; Wayland's pointer
drag targets a hidden tab. The partial group is 20 passed / four failed / 172
Not run, controller exit 1 and exact container removal verified:
/home/dev/aterm-candidates/core-owner-86922e3/. Hosted X11/Wayland/launch CI passes.

The panel group at the same pin completes overview/history-find on both
displays and terminal-menu on X11. Files-menu's old five-item-only assertion
fails on both because WM-02/03 intentionally add file operations. Wayland
terminal-menu fails labels.normal; retain its failure and add allocation/
visibility diagnostics. Group: five passed / three failed / 188 Not run, exit 1,
exact container removal; /home/dev/aterm-candidates/core-panels-86922e3/.

- The Files adapter preserves the exact original five clipboard actions/order
  and all ten native clipboard/selection/no-open checks. It separately requires
  the exact new file/directory operation group, separator and total count under
  the explicit WM-02/03 extension. No generic subset or extra-item waiver.
- Continuity records the accepted project selection before quitting. When the
  explicit startup fixture chooses Restore Latest, the strict no-background-
  focus oracle now requires that recorded selection to survive asynchronous
  restoration. Keep Saved/no recovery retains the old None expectation. This
  follows the WM-07 selected_project_id document contract, not the failed output.
- The failed Wayland drag screenshot shows the hidden terminal source's stale
  coordinate at the navigator splitter. Dragging it moved the splitter from
  x=233 to x=634 instead of a tab. The nested compositor default was 1024x768,
  despite its 1600x1000 Xvfb host. Make the baseline roomy output explicitly
  1600x1000, and require both tab labels to be mapped before calculating drag
  input. Do not change active-tab, reorder, persistence or pane assertions.
- Terminal-label acceptance now requires a real roomy width for its original
  short-name/inactive-rename checks, then explicitly switches to 920px and
  checks the selected long label, full tooltip, close/status controls and
  unchanged panes. Original assertions remain. The independent UI/D6
  scale/theme/constrained-width matrix remains required and separately pinned.

Post-edit guarded real-dialog/replay/controller/summary/isolation/invariant
checks pass 112 tests, zero skips, exit 0, cleanup verified; lint/whitespace
pass. Receipt: core-roomy-constrained-final-focused.log in the Home evidence
root. New native panel/continuity replays and exact-head CI are still required.
No application or installed owner code changed in this follow-up.

Sway's exact output-mode syntax was checked against its 1.9 manual:
https://raw.githubusercontent.com/swaywm/sway/1.9/sway/sway-output.5.scd .

## Retained panel, recovery and viewer follow-up

At 186a02da282e12dfe5f9f9a99c9cf9727edae1b2, all three hosted checks pass.
The panel replay completes Files-menu and continuity on both displays, and
terminal-menu on X11. Wayland's original roomy-label, inactive rename and pane
assertions pass, then its new constrained resize fails because swaymsg consumes
`--custom` as its own option. The adapter now terminates swaymsg option parsing
with `--`, keeping every 920px short/long/control assertion. Partial result:
seven passed / one failed / 188 Not run; controller exit 1, container removed;
/home/dev/aterm-candidates/core-panels-186a02d/.

The remaining group completes owner, navigator and containment jobs on both
displays. Scripted owner checks remain supporting, never human comprehension
evidence. Config recovery fails because its flat byte snapshot reads D30's
recovery directory as a file. Snapshot the whole bounded private tree instead:
all paths, entry types, modes, exact byte digests and literal symlink targets;
do not ignore nested backups. Limits are 256 entries, eight levels, 32 MiB per
file and 384 MiB total, with explicit fixture failure on overflow.

Viewer navigation passes find/go-to and edit-preservation checks on both
displays, then fails wrap reflow. The old divider operation adds 210px to what
is now the viewer's left-child allocation in the center/resources split. Assert
that child relationship and subtract 210px; retain the strict narrower-view
and increased-display-row predicate, with both measurements reported. Logical
lines, copy, save/reload and zero unintended terminal-input assertions remain.
Partial result: two passed / six failed / 188 Not run; exit 1, container removed;
/home/dev/aterm-candidates/core-remaining-186a02d/.

After these fixture-only edits, 132 focused tests pass on real private X11,
zero skips, exit 0; guarded cleanup, lint and whitespace checks pass. Receipt:
/home/dev/temp/aterm-backlog-delivery-2026-12-08/core-config-wrap-labels-focused.log.
Spec-010's free preview selects zero claims for the three changed acceptance
files, with no warnings or external send. Native corrected replays remain
required. No application, owner checkout, installed app or live session changed.

Native follow-up at 6842f71062af8d9cbe9148f694a265911c2485fd completes terminal
labels and viewer navigation/wrap on both displays. Actual 920px short/long
controls and unchanged panes pass; wrap narrows 882→672px/9→12 display rows on
X11, 1023→813px/9→11 rows on Wayland. Copy/save/reload, unchanged logical lines,
and zero viewer input followed by exact terminal Ctrl+F/Ctrl+G bytes all pass.
Config recovery gets past its directory snapshot, then fails its historical
hard-coded Version 4 preview. WM-06 intentionally writes schema 5. Derive the
expected displayed version from the fixture's backup JSON (independent of the
preview loader), preserving exact group/project/terminal/outside counts, path,
modification label and exclusion of the invalid copy. Report preview text on
failure. Partial group: six passed / two failed / 188 Not run; exit 1, exact
container removal; /home/dev/aterm-candidates/core-config-wrap-labels-6842f71/.
Corrected config native replay remains required, without rerunning the completed
label/viewer jobs merely for green output.

The e4c528914c82346972c006a14d1b04f2af2a881d config replay verifies preview,
cancelled startup, every config-tree entry (eight), and same panes on both
displays. Restore then reaches the unchanged 20-second child deadline after
its two native config confirmations: WM-07 is a separate subsequent decision.
Both failed receipts remain in /home/dev/aterm-candidates/core-config-e4c5289/;
the exact container was removed. No timeout increase or retry was added.

Scope the config responder to Cannot read configuration. Reuse the explicit
WM-07 component helper only after corrupt-config restore, labeling its API
choice separately from native input. A read-only checkpoint before that choice
asserts active bytes equal the restored backup; the parent also requires that
backup's bytes equal the original fixture plus its deliberately appended newline.
Both checks are mandatory for BL-P2 promotion. This preserves the original
exact-byte oracle before the distinct Restore Latest action may serialize config
again. Original unreadable bytes, refreshed-preview requirement and pane checks
remain. Helper checkpoint failures cancel setup and propagate, never become a
GTK callback log followed by apparent success. Real GTK tests verify checkpoint
ordering, failure propagation and absence of responses to unrelated/later dialogs.

After helper/actor edits: 133 guarded private-X11 checks pass, zero skips, exit 0,
cleanup verified; lint/whitespace pass. Receipt:
/home/dev/temp/aterm-backlog-delivery-2026-12-08/core-recovery-checkpoint-focused.log.
After adding the mandatory original-backup check to the catalogue, all 113
focused catalogue/controller/summary/isolation/invariant/helper checks pass,
zero skips, exit 0, cleanup verified; lint/whitespace pass. Receipt:
/home/dev/temp/aterm-backlog-delivery-2026-12-08/core-recovery-catalogue-focused.log.
The four changed acceptance/unit files select zero spec-010 claims in the free
preview, no warnings or external send. Corrected native config remains required.
