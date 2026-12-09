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

D29 next implementation grounding: the chosen-path session-file prerequisite
is frozen at 38d92ed3356ac16a5b93374f07b89f5f56da4e0f (draft PR193), with
all hosted required checks successful. Its final receipt is under the existing
owner-accessible evidence directory as session-files-final-checkpoint.json.
This management-action worktree is separate and starts from that exact head.

No configured knowledge vault. Reused the unchanged full WM-01/ownership
requirements and runbook; read current management inventory/window, sessions,
terminal-close/process-close, attachment/VTE teardown and Supervisor contracts.
No profile, credential or live session content is required. Reads remain on
the dedicated -N -L aterm server and existing bounded workers.

The remaining action implementation must keep these enforcing boundaries:
- Unknown or stale/partial inventory is inspect-only. Recheck server PID/start
  ticks, native session identity and current durable ownership after a dialog.
- Detach removes only this app's VTE attachment client, preserving its tab,
  identity, ownership and reattach path. Never detach unrelated tmux clients.
  Reuse TerminalTab's handler-disconnecting VTE teardown and the attachment
  controller's verified retry path. Late earlier checks must not replace the
  operator's detached state.
- Route visible confirmed close through the existing TerminalClose /
  close_verified identity and pidfd boundary. Retained ownership remains
  explicit; it must not silently expand a layout's bulk-close scope.
- Diagnostics export is an explicit bounded allowlist of inventory/event
  metadata after showing its scope; never collect terminal contents, argv,
  environment, clipboard or credentials.
- History controls must state their pane scope. create_session_argv currently
  sets 10000 before every new session, so changing a server option alone would
  be misleading. Reuse that creation boundary when applying a future-pane
  preference; existing panes do not acquire a new history capacity retroactively.
- Advanced stop/restart must enumerate the complete owned visible/retained
  scope, refuse unknown sessions and incomplete identities, and guard the
  destructive command inside tmux's queue as well as on the worker. Unknown
  sessions appearing after a prompt must not be swept into a server-wide kill.
  Existing process-close native identity checks are the model for this guard.
  Restart must truthfully mean an empty server, never restoration of processes.

Feature actions, diagnostics/history settings, advanced controls and their real
X11/native-Wayland acceptance are not implemented by these grounding notes.

D29 implementation decisions grounded in tmux 3.4's own manual and source:
https://github.com/tmux/tmux/blob/3.4/tmux.1
https://github.com/tmux/tmux/blob/3.4/options-table.c
History has the native 0..INT_MAX range. Store the explicit choice in tmux.json
beside config.json, with strict version/fields, mode-0600 atomic writes and
compare-before-replace. Read on terminal/Supervisor creation workers, so the
existing before-new-session option order applies the chosen limit. Existing
panes show their actual history capacities and are never resized by this setting.

Use one native format expansion with R/S/P/C records and an explicit end marker
for coherent server/session/pane/client metadata, including a running empty
server. Client loops include the inspection client; filter on client_session
and associate attached clients by that actual session name, not inherited
format target context. A bounded private probe established these native details.

Server confirmation enumerates every live known visible/retained session,
including Supervisor, with no unknown sessions. Inspect CloseTargets using the
existing process-close boundary. Revalidate the complete native scope both on
the worker and inside the tmux command queue. The fingerprint covers all
session IDs/names/creation times and pane IDs/PIDs/dead/shared states. Reuse
pidfd-pinned verified ancestry cleanup and report unverified survivors. Restart
uses a one-use private startup configuration and nonce: only a newly created
server can apply it; an intervening server is preserved and reported. Restart
starts an empty server and does not recreate terminal identities or programs.

WM-01 explicitly supersedes the old absolute no-server-stop test policy. Keep
that guard for every widget/shutdown path and allow only the one guarded
server_control command constructor; real private-server tests exercise the
refusal of unknown, stale, replaced and last-moment-added session scopes.
This is the approved management exception, not an exception for ordinary Quit
or a layout's visible-only bulk-close scope.

D29 verification resumption: rechecked the current worktree, stopped process
handles and their retained logs before continuing. No configured knowledge vault
was found; reused unchanged full 019/010 and the current constitution, operations
runbook and configuration/ownership paths. The final production-source display
suites passed 1,787 tests each with zero skips. Adding one last-moment pane-scope
race test does not alter production code; its guarded private-server replay
passes all six server-control tests. Expanded full display suites are recorded
in tasks.md after completion. Failed historical native probes remain evidence,
not passing acceptance or a diagnosed product fix.

D7 package preparation grounding (9 December): no knowledge vault is configured.
Reused the full unchanged WM-11 requirement, Debian pilot guide/decision and
release checklist, and read the existing builder, packaged launcher, package
tests and prepare-release candidate workflow. Configuration/credentials are N/A:
this step consumes committed public source in isolated fixtures, not user data.

The builder extracted app/desktop/icon files from the pin but took the launcher
from the working checkout. A dirty-launcher reproduction under umask 022 proved
the mismatch. The initial guarded run under umask 077 separately failed because
the DEBIAN directory became 0700. Both failures are retained. Read the primary
dpkg-deb manual and Debian file-policy permissions section:
https://manpages.debian.org/bookworm/dpkg/dpkg-deb.1.en.html
https://www.debian.org/doc/debian-policy/ch-files.html#permissions-and-owners
Use the extracted pinned launcher and normalize only owned package-staging
directories to 0755; never change the caller's output directory permissions.

The runbook requires a concrete candidate before publication/tagging. Extend
the existing builder with an explicit --candidate option matching the source
exporter's preparation boundary: no tag creation or publication, full SHA and
declared-version validation still required, any existing conflicting tag still
refused. The bytes must match a later tagged build of that exact commit, not
a special candidate payload that changes after approval. Packaging fixes alone
do not provide a versioned combined candidate or installed-GUI acceptance.

The reusable lifecycle probe runs apt only in an explicitly opted-in, network-
disabled disposable container, with read-only source/packages and private data.
Pass expected full pins independently from package metadata. Require actual
installed CLI/dpkg versions and source markers, valid config/named-layout byte
preservation, installed file removal and unchanged raw-reader process identities.
The existing Ubuntu image's /etc/dpkg/dpkg.cfg.d/excludes omits documentation;
re-include only /usr/share/doc/aterm and its contents for the install/removal
oracle, using the documented ordered filters rather than skipping that check:
https://manpages.debian.org/bookworm/dpkg/dpkg.1.en.html
Docker --network none remains the network boundary; apt --no-download also
prevents local-file acquisition and is not used as a substitute for isolation.

Combined acceptance grounding: no configured knowledge vault. Reused unchanged
full 019/020/010 and runbook, and inspected current FileTree/menu/write/scan,
name dialogs, project selection, copy cleanup and native input probes. Private
XDG/tmux/runtime fixtures are explicit; no credentials or live profiles are read.
The draft 1.5.0 candidate combines the cleanup branch without merging any source
PR. Prepare assets from a committed full pin before owner review. Preserve the
exporter's secure-ancestor check: /home/dev/temp is group-writable, so publish
local review bytes only under the new private /home/dev/aterm-candidates parent.

Native Files acceptance keeps native menu and dialog input separate from read-
only widget queries and fixture setup. Await painted, expanded fixture rows and
the completed post-write directory scan before calculating pointer positions.
Use original server/reader start ticks as well as session/pane IDs, and a raw
reader plus private clipboard sentinel for every action. Do not treat a passing
unit suite, API activation or wrong-mounted older worktree as native acceptance.
The final source/runtime and remaining independent gates are recorded in tasks.

Combined monitoring acceptance grounding: no configured knowledge vault; full
019 and 015 reread, with existing 018 resource/event implementation and unchanged
configuration loaders inspected. Spec 015 explicitly permits a controlled clock
for threshold tests. Rebind only the two activity consumers, leaving resource
sampling, native input and process deadlines on real time. Actual reader output
proves the reset path. Use more than twenty real private worker processes and an
independent comparison oracle over the complete sample before the display limit.
Native project-menu targeting awaits the post-rebuild painted row and verifies
its hit identity; no application behavior changes were needed for this probe.

UI/D6 final-native grounding: no configured knowledge vault. Reused unchanged
full 019/020 and inspected the existing GTK role provider, interface controller,
preference loader and native render probe. Read full 018 and the release
checklist. Installed Weston 13 --help confirms actual output --scale support;
private xfwm4 supplies X11 active/backdrop states absent from plain Xvfb.
Resolved GTK contrast exposed native HighContrast muted enabled headings and
inactive text below the required threshold. Use the theme's own semantic
foreground/disabled/selected colors on tagged chrome only; preserve its native
background and all content exclusions. Keep the 4.5:1 oracle and distinguish
actual native input/state/screenshots from direct widget activation, DPI-only
scaling, occluded compositor captures and the still-required owner reading trial.


Installed-GUI acceptance grounding (9 December): no knowledge vault is configured.
Reused full WM-11, Debian lifecycle/install guide, release checklist, actual
config/model/save-set loaders and entry points. Use the actual exported 5653f32
artifacts with independent full pins. Root is confined to disposable apt; installed
GUI/source installer/readers use the normal UID and private state. Native save/Quit
controls, explicit fixture startup decisions and unmodified launcher forced exits
are reported separately. Pin process births and verify zero bytes at each phase.
Keep source desktop/data bytes across package removal and check GIO precedence.

The private Weston Pixman backend requires its outer Xvfb to share the GUI UID
for MIT-SHM. Startup diagnostics established the cross-UID failure before ATerm;
start only that disposable outer display as the GUI user. Retain startup logs
outside the temporary fixture so future failures remain inspectable. Offline apt
removal may unregister a package completely; reinstall before exercising purge,
retaining all package-path and user-data preservation assertions. No credential,
provider account, host profile or host package operation is involved.

Packaged UI follow-up grounding: no knowledge vault is configured. Reread full
019/020 requirements, operations/test containment runbooks and the native UI
probe; reused unchanged chrome/font ownership code. Configuration/credentials
are N/A beyond explicit private test roots. Preserve all 32 actual ANSI samples,
font/byte/process/input assertions and deadlines. VTE 0.76 HTML export uses
absolute buffer rows; locate the fixed silent reader sample from its cursor,
not a guessed viewport origin. Native submenu input holds its triggering key
until the popup paints, preserving Weston 13's grab serial. Failed diagnostics
remain separate from final native matrix receipts in the task records.

Retained component restart grounding: no knowledge vault is configured. Reused
unchanged full WM-07/010/016 rules and read the complete pinned created-recovery,
ownership and mark actors plus current continuity actor. Their restart assertions
require the saved layout/ownership/marks; explicit Keep Saved (or the matching
backup when config agrees) preserves that scenario while respecting the new
startup decision. Actual native WM-07 remains separate. A shared test-only
activation helper avoids a global dialog interception; real GTK negative tests
prove it cannot consume unrelated or later decisions. Private fixture roots,
bounded services and the existing exact-image controller remain mandatory;
configuration/credentials outside those roots are N/A. Source-only spec-010
preview selects no claims for this test scope, not a zero-drift full review.
