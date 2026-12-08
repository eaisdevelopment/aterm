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


D27/D28 grounding: reuse the model's stored group.projects order, StateStore's
checkpoint/persist-before-publish transaction and existing LayoutEditor moves.
Full saved-sets and ownership specifications read; no configured knowledge vault.
Use config schema v5 for project_order (alphabetical/manual), defaulting v4
migration to the previous alphabetical view. Preserve the original v4 bytes for
rollback through the existing migration path. Keep manual order in arrays;
alphabetical view sorts a copy. Named layouts persist the mode and stored order.
Header actions select the mode, row selection remains selection; DND uses stable
IDs and only within-group before/after targets. Boundary moves stay disabled.
Unknown/outdated data and failed writes must leave prior state/selection intact.

Ordering backend checkpoint: 98 config/model/saved-layout checks passed, and
31 editor/navigator checks passed. New cases verify alphabetical presentation
without mutating manual arrays; same-group stable-ID placement; config/layout
round trips; exact original-byte v4 rollback copy; preservation on failed writes;
and unchanged selected-project identity. Existing exact schema assertions were
updated for v5/project_order without removing privacy, ownership or failure
assertions. Config contract now reflects the already-present ownership/marks as
well as the new mode. Header/menu/drag UI and native acceptance remain unfinished.

GTK DND API gap researched in primary GTK3 documentation:
https://docs.gtk.org/gtk3/method.Widget.drag_begin_with_coordinates.html
https://docs.gtk.org/gtk3/method.TreeView.get_dest_row_at_pos.html
https://docs.gtk.org/gtk3/signal.Widget.drag-data-received.html
The source event must be real; hit-test drop coordinates in widget space; finish
only a committed drop, not a hover query. Use an explicit handle in manual mode
so dragging an inactive project cannot select it on button press. Preserve native
project-label click/double-click behavior. Do not use automatic TreeStore row
reordering: persistence must succeed before the navigator is rebuilt. Keep
within-group validation in the model/controller, with Move Up/Down as keyboard
alternatives. Header mode choices and boundary sensitivity remain to implement.
