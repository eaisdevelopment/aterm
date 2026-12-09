# Delivery tasks

| Task | Status | Evidence / next action |
| --- | --- | --- |
| WM-01 D29 management | Partially implemented; full native acceptance pending | On-demand inventory window, bounded read-only metadata, PID/start/session identity, Open existing terminal, recovery link and diagnostic events. Close/detach/advanced controls/export remain unfinished. |
| WM-02 D23 creation | Implemented; integrated/native acceptance pending | Exclusive folder/empty-file creation and folder/root context menus. Logic and GTK component checks pass. |
| WM-03 D24 copy | Implemented; integrated/native acceptance pending | Local Copy selection, cross-project Paste, bounded staged recursive copy, no-overwrite publication and cancellation/failure checks. |
| WM-04 D25 indicators | Implemented; integrated/native acceptance pending | Each tab uses its own ActivityStatus color; explicit neutral reset and unchanged attachment text. |
| WM-05 D26 process sorting | Implemented; integrated/native acceptance pending | Ascending-first/reverse column clicks; stable numeric sorting before display limit; unknown CPU last. |
| WM-06 D27/28 ordering | Not implemented | Persist choice and enable manual moves/drag |
| WM-07 D30 recovery | Not implemented | Atomic retained snapshots and startup flow |
| WM-08 D31 session files | Not implemented | File chooser export/import and ownership |
| WM-09 D32 event names | Implemented; integrated/native acceptance pending | Structured bounded events, observed labels retained, truthful detection wording and explicit raw-ID diagnostics. |
| WM-10 D6 UI text sizing | Not implemented | Respect terminal exclusion |
| WM-11 D7 Debian distribution | Not implemented | Exact tested artifact and publication decision |
| UI-01 approved readability | Design approved; app not implemented | Standalone styling task |
| Integrated/native/regression acceptance | Not run | Exact candidate on X11 and native Wayland |
| Release documentation/publication | Not prepared | Final owner decision after complete candidate |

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
