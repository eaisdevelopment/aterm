# Core release: spec 010 advisory review

The owner approved sending this project's 58 public terminal-ownership spec
sentences and paired source excerpts to TypeSafe on 7 December 2026. No runtime
state, terminal contents, credentials or private acceptance evidence was sent.

The full check on `e6b21560d94b50b8fefc2f6fb42b685521598015` answered all 58
claims: **0 DRIFT, 50 review, 0 unjudgeable, 8 ok**. The complete checker result
is retained in the core release artifact directory as
`spec010-check-e6b2156.json`. All 26 higher-probability review groups (30 claims)
were read against enforcing code and callers, the other 20 review claims were
read with those shared paths, and all eight ok claims were spot-checked. This
is static review of the existing pilot, not a pass for unmapped telemetry or
the integrated release matrix.

## Disposition of the 26 review groups

| Group | Enforcing path inspected | Finding |
| --- | --- | --- |
| 1 | LayoutsController.load, StateStore.outside_after_load, save_config/validate_config_data | Retain/prune is staged in the proposed layout. Capacity validation reports the actual count and 256 limit before rewriting; reset/install occurs only after persistence succeeds. |
| 2 | RecoveryDialog._choose_row/_update_action and RecoveryController._save_recovered_terminal | A missing original project leaves the destination unset; the action requires a selected existing project. The controller revalidates its stable ID. |
| 3 | RecoveryController listing/begin/finish/save, verify_recovery_session | Adopt requires a compatible derived ID and explicit destination; verification compares the discovered identity and creation timestamp before mutation. |
| 4 | Discovery.definitely_ended, StateStore.retained_ownership, recovery prune and layout load | Incomplete/error observations cannot establish absence. Failed writes retain the old configuration/association. |
| 5 | LayoutsController.load, Workspace.reset, AtermApplication._install_saved_layout | Persistence precedes client/widget reset, state replacement and reconciliation. Reset does not kill tmux sessions. |
| 6 | RecoveryController._begin_recovery/_finish_recovery and verify_recovery_session | The worker checks the exact session identity; current dialog/generation checks precede publication. |
| 7 | RecoveryController._show_recovery_listing | Durable outside records are listed as verified live or unverified; absence pruning is separate and requires complete discovery. |
| 8 | sets._write and serialize_groups | Named layouts serialize the visible hierarchy. Outside-layout ownership remains in config rather than the saved-set payload. |
| 9 | RecoveryController save, TerminalTab.attach/build_spawn_arguments, attach_session_argv | Recovery persists then attaches to an exact existing dedicated-server target. One old terminal line reference pointed at VTE setup; it was replaced with the actual attach and argv-builder symbols. |
| 10 | StateStore.outside_after_load | A session restored into the target visible set is excluded from retained outside records. |
| 11 | RecoveryDialog controls and controller listing | Known/unverified sections expose recovery/adopt, destination, add-project and refresh controls; no close/kill action is introduced there. |
| 12 | RecoveryController save, LayoutEditor.mutate_and_save/_commit, attachment failure/check callbacks | A failed save restores the checkpoint before returning; attachment follows success and routes failure through the existing reconciliation path. |
| 13 | StateStore.owned_session_names/exclude_unverified_load_records and layout install | A saved match restores an already owned terminal, or a freshly verified ended entry; an unowned live/unknown match is excluded pending adoption. |
| 14 | owned_terminals and BulkSessionClose inspection/confirmation | Bulk-close targets come from the visible hierarchy, are retained in a request and rechecked before execution. |
| 15 | RecoveryController.prune and save_config | Durable removal precedes the in-memory change. A failed cleanup write leaves the record available for retry. |
| 16 | RecoveryController._save_recovered_terminal and LayoutEditor._commit | Ownership mutation and persistence succeed before dialog destruction, attach and visible selection. A failed write restores the prior location. |
| 17 | RecoveryDialog._choose_row and controller destination checks | Show here selects the existing original project; a missing original requires an explicit replacement destination. |
| 18 | CONFIG_VERSION, migration chain and _prepare_rewrite | Schema 4 has the empty-list migration default, original-byte pre-migration copy and rejection of unknown/newer data before replacement. |
| 19 | BulkSessionClose._finish_inspection and owned_terminals | Confirmation labels and the executed target set are tied to the current visible layout and request generation. |
| 20 | RecoveryDialog empty-project controls, controller add-project callback and app wiring | An empty destination set exposes Add Project and disables recovery until a valid destination exists. |
| 21 | validate_config_data/read_terminal | Shared terminal-ID and session-name sets validate visible and outside collections together; duplicates fail validation. |
| 22 | serialize_config/_serialize_terminal and outside validator | Outside records preserve terminal identity, session/name, original project ID/name and validated preferences. |
| 23 | StateStore.outside_after_load, LayoutsController.load and atomic save | Existing and newly omitted live/unknown records travel in the same validated configuration replacement. |
| 24 | BackgroundWork._submit, recovery current checks and load-discovery completion | Work returns through GLib idle dispatch; relevant callbacks check dialog/layout generation before applying results. |
| 25 | RecoveryDialog construction/listing | The two section labels remain Outside this layout and Sessions without a tab. The separate View → Recover Terminals route matches the already approved FR-004 wording. |
| 26 | _serialize_terminal, serialize_config and StateStore.outside_after_load | Existing activity/mark preferences travel with retained terminal records; observed liveness stays in StateStore rather than the config payload. |

No new product/spec conflict was confirmed in these paths. The two historical
FR-004 wording findings were already resolved in the approved pilot baseline;
they were not reopened as implementation requests. No requirement, exclusion
or checker threshold was changed to obtain this result.

## Mapping corrections and remaining gates

Four app references were re-anchored after telemetry additions moved the
recovery wiring and View menu. The terminal attach reference was then changed
from stale lines to `TerminalTab.attach` plus `build_spawn_arguments` after
checking the actual spawn route. Requirements and all 26 exclusions are intact.
Validate the map after these edits and retain any subsequent checker result
with its exact source. The native application-ID fix is outside this pilot's
ownership requirements and has its own real launcher regression.

Final-candidate X11/native Wayland scenarios, physical/owner comprehension
conditions, optional telemetry acceptance and publication approval remain
separate requirements. This review does not waive or relabel any of them.
