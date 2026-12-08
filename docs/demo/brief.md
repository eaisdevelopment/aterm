# ATerm: project results for discussion

## The problem and the result

Work across several project folders tends to scatter terminals, long-running
commands and file navigation. ATerm puts that work in a project-oriented desktop
workspace. Its central result is continuity: a terminal process can keep running
while the operator switches project views, changes layouts or closes the GUI.

**A concise introduction:** “ATerm keeps your projects, terminals and files in
one workspace, and lets you return to the same running terminal sessions.”

## What is delivered

| Result | Demonstration | Boundary |
| --- | --- | --- |
| Project and group navigation | Atlas/Beacon, named launch target, terminal search and grid | A project is an existing directory; ATerm does not manage Git branches. |
| Persistent terminal sessions | Same heartbeat PID before and after normal GUI quit/reopen | The same tmux server/socket must survive. Reboot and explicit session closure end processes. |
| Named layouts and explicit recovery | Save/load a layout; recover an omitted owned terminal | A layout stores associations, not a checkpoint of process memory. |
| File browsing and editing | Find, edit, save, file info and path copying | Not a full IDE; some files are read-only for safety or encoding reasons. |
| User-controlled updates | Startup offer, manual check, separate install and restart choices | Versions before 1.3.1 need an initial upgrade. Internet is needed for release lookup/download, not ordinary terminal work. |
| Supervisor and resources | Start the right-panel shell; inspect host/process RAM, CPU, project indicators and events | RSS is not unique physical RAM; independent service attribution can be Unassigned. No automatic resource-warning input. |
| Optional local application telemetry | Separate read-only local consumer/service contract | Optional; provider balance monitoring remains deferred. |

## Evidence appropriate to cite

The [1.4.0 release](https://github.com/eaisdevelopment/aterm/releases/tag/v1.4.0)
records **1,607 tests passed on each of X11 and native Wayland**, launch and
reattachment checks, schema compatibility, lint and all seven documented
invariant mutations. Its attached report distinguishes native input injection,
manual observations, historical evidence and test limits.
Those numbers describe a pinned release. They are not proof of every possible
workflow, a performance guarantee or a substitute for the colleague's usability
feedback. Record the actual application version used in the presentation. The sample
workspace is optional; the normal updated application contains the same polish.

## What is not promised

No Windows/macOS release, persistence through reboot, automatic job recovery,
sandbox, provider account/balance/billing dashboard, or fleet/agent orchestration.
File/folder creation in the tree and copying files between project trees are
backlog items. Existing copy-path actions copy text, not file contents.

The product is **source-available under a personal-use licence, not open source**.
Organisational use and redistribution need separate written permission from
Essential AI Solutions LTD. Quote the [licence](../../LICENSE); do not describe
public source visibility as a general right to deploy it across a company.

## Feedback and next decisions

Ask colleagues which concrete multi-project task they would try, whether the
launch target and keyboard focus are clear, whether layout/recovery terminology
makes sense, and which missing operation blocks their workflow. Record issues
with a reproduction and desired outcome. Keep new requests separate from shipped
results; prioritisation and release commitments follow the review.
