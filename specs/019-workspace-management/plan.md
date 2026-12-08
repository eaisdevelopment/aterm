# Implementation and acceptance plan

Baseline: freshly fetched origin/main 3fc5c1919b96bd27a41a161717b1787fa999133d.
Owner checkout remains untouched. Current integration branch is
feat/backlog-delivery-2026-12-08. Separate provider candidate is preserved and
not used as a dependency.

Constitution check: owner goal authorizes narrowly scoped file-tree writes,
management, recovery and settings. Existing invariants remain. Constitution I,
II and IV need recorded narrow exceptions; no unrelated exclusions change.
Recheck after design and implementation. No configured knowledge vault was
found (memory and knowledge-vault absent); use full applicable specifications,
existing code and approved readability research. Config uses existing XDG
loaders; live profiles and credentials are not needed or read.

Reuse resource_monitor/resource_view, activity model, session/recovery/close
controllers, lazy Files worker, LayoutEditor, named-layout validation and atomic
JSON writers. Keep one writer for shared wiring. Standalone UI styling is a
separate task/change from feature behavior. Do not change owner live sessions.

Order: establish management inventory and action validation; implement display
sorting/events/status indicators; Files operations; navigation ordering;
recovery/export; standalone UI/size; integrated management actions; Debian and
full native acceptance. D29 remains the selected next general feature; dependent
observations can land first without treating inventory alone as completion.

Use scripts/ops/new-worktree.sh for isolation, test_guard.py with private D-Bus,
X11/Wayland for substantial tests, and ship-branch/QA/merge/release helpers for
review and delivery. Do not publish before preparing a concrete candidate and
owner decision. Use existing images only; no new Docker build/pull for routine
UI tests. Full spec-010 advisory review required where mapped files change and
on the final release candidate, under the already approved public-source scope.

Evidence and status live in tasks.md; all rows begin NOT VERIFIED. Track exact
commits, commands and receipts; never count plans/unit tests as native delivery.


D6 implementation grounding (8 December): no knowledge vault is configured;
reuse unchanged WM-10 and the approved interface-only boundary, atomicfile's
mode-0600 replacement and BackgroundWork's existing file pool. A separate
interface.json v1 holds a bounded validated percentage (80/90/100/110/125/150/
175/200); 100 inherits the desktop default. It contains no terminal setting or
ownership. Unsupported/corrupt settings are preserved and reported. Immutable
compare-before-replace snapshots reject a stale writer. The View menu uses
explicit choices, so no existing terminal keyboard shortcut is intercepted.
Apply size only to tagged chrome leaves/lists from the desktop baseline to avoid
compounding on nested table headers. Follow system font/DPI changes; leave VTE
and TextView content outside this provider. Native scaling images identified
fixed process-column widths as needing font-aware minimums in this task.
