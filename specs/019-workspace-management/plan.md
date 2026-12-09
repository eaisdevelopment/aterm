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

WM-07/08 implementation grounding (9 December): no configured knowledge vault.
Read full 019, saved-sets 002 and ownership 010; reuse configuration validation,
the existing atomic writer and workspace tab-reference shape. No credentials,
live profile or terminal content is needed. Freeze allowlisted metadata as
immutable bytes before submitting background writes. A versioned document holds
configuration metadata, selected project and file/terminal references only;
unknown fields/versions and references outside the document are refused.
Decoding is inert: it must not be used as ownership/adoption authority.

Recovery storage lives beside config.json in an owned mode-0700 recovery
directory. Individual snapshots are mode 0600, bounded to 10 MiB. A single
WorkspaceHistory instance receives increasing UI-thread sequence numbers; its
serialized writes reject late lower sequences. Keep the latest thirty distinct
valid states, treating a return to an older state as a new latest point. Preserve
corrupt/unknown files and report their names; never prune before a replacement
is durable. Pinned directories and no-follow regular-file reads keep operations
within that selected history directory. Cap directory scans at 256 entries and
report overflow without deleting unknown files. Clock rollback must not reorder
accepted snapshots. A post-publication cleanup failure cannot make older work
current again.

Remaining integration: start the controller only in the application activation
lifecycle; freeze each accepted structural/tab change and serialize one writer
through the existing file pool. Await startup inspection before snapshotting
the initial workspace. Offer Restore latest / Start fresh for valid prior state;
Fresh retains ownership/history and preserves running processes. External Load
must resolve dirty buffers and filter unverified ownership through the existing
load transaction before durable replacement, reset and reconciliation. Native
Save/Load choosers, explicit overwrite decisions and truthful paths remain part
of WM-08. No startup flow or chooser is implemented by the storage checkpoint.

WM-07 activation wiring: construction remains inert. Activation inspects history
on the file pool, offers recovery before any terminal reconciliation, and only
then enables accepted-state capture. Successful configuration writes and
workspace tab changes freeze allowlisted metadata immediately on GTK. A single
in-flight worker drains at most thirty pending distinct states; ordinary Quit
flushes accepted work before destroying the window. Failed backup writes show
a retryable notice without rolling back an already accepted configuration write.
Window destruction invalidates late completions; closing during startup discovery
cannot install or persist a late candidate.

Restore Latest and Start Fresh use the existing ownership filter/retention rules;
outside ownership supplied by a snapshot never grants ownership. Fresh refuses
capacity overflow and preserves the current configuration on failure. Cancel
leaves configuration/history unchanged. A canonical configuration may be newer
than its completed backup after a crash. If their metadata differs, also offer
Keep Saved Workspace, defaulting to that preservation choice. It retains the
canonical configuration and only matching saved tab references. Restore Latest
remains an explicit choice. No date comparison is used as ownership or ordering
authority. This addition prevents recovery from silently replacing newer saved
groups/projects with an older snapshot.

WM-08 next integration reuses this document/ownership path. Native Save Session
As / Load Session choosers start in the home folder, then may retain the chosen
folder for the app lifetime. Freeze metadata before export work; require explicit
replacement confirmation and revalidate the destination before atomic publication.
New-file publication must refuse a racing collision. A loaded external document
must never enable automatic terminal input: carry currently owned terminals'
activity/driver choices and default new/unverified entries to disabled. Keep the
dirty-viewer and generation/lifecycle checks before replacing visible state;
persist before reset/attach and continue automatic backup capture. Existing app
configuration/ownership remains the authority, not session-file names or records.

WM-08 chosen-file implementation: reuse the atomic writer with an explicit
no-replacement publication option. A hard link of the complete staged regular
file publishes a new target atomically and refuses even a racing collision;
existing files use the prior atomic replacement path after revision checks.
Inspect and validate an existing document before its separate Replace prompt;
unknown/corrupt/future files stay untouched. Pin the selected parent inode and
revalidate both directory and file revisions before publication. No credentials
are required. No knowledge vault is configured; full 019/002/010 and current
configuration, viewer, lifecycle, atomic writer and ownership code were read.
Native FileChooserNative dialogs start at Home, then remember the folder for
this app instance. Loading uses the existing worker pools and lifecycle slot,
validates before dirty prompts, preserves current input preferences/ownership,
persists before reset and restores selection/tab references through the existing
app installation/reconciliation path. Managed settings/history files cannot be
selected as session export destinations. Native acceptance remains open.
