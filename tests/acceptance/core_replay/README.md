# Fresh integrated candidate replay — first runnable checkpoint

This directory adapts retained source-only probes, not old results. No log,
screenshot, credential, owner answer or historical acceptance JSON is copied.
`source-provenance.json` pins 44 original Python inputs and names the retained
1.2 adapter/catalog references. Materialization verifies those hashes, compiles
the adaptations, and records their new hashes. Agent probes are omitted.

`plan` is pure source inspection and does not run an application or a manager:

```sh
/usr/bin/python3 tests/acceptance/core_replay/replay.py plan
```

It enumerates exactly 74 inherited, 12 newer and 12 workspace/readability IDs
per display, all 196 pairs, 36 runnable/conditional jobs per display, and
conditions which this checkpoint cannot satisfy. The twelve workspace/readability
rows remain Not run here: retained core jobs do not establish their separate
exact-candidate feature, installed-app or owner-reading evidence.
Preparing files or passing the pure tests supplies no application acceptance.

## External fixture prerequisites

The integration owner must supply and clean up the disposable container. This
checkpoint deliberately adds no host Docker controller and performs no installs.
Use an independently capped Ubuntu 24.04 systemd Docker container, private
cgroup namespace, at most 2 GiB memory **including swap**, swap disabled, two
CPUs and 512 tasks. No owner profiles, display sockets, buses, tmux sockets or
host paths may be mounted. Disconnect all external networks before replay.
The guard requires exactly the loopback interface, finite kernel container
limits, `/.dockerenv`, systemd PID 1, and UID/GID 12345.

Required packages/tools inside that fixture: Python 3/PyGObject, GTK3/VTE,
pytest, tmux, Xvfb/xauth/XTEST, xdotool, xwininfo/xprop (x11-utils), dbus-run-session,
Sway/swaymsg, wtype, grim, scrot, xclip/wl-clipboard, vim, htop, mc and Git.
Only the integration owner may install them in disposable preparation. The
default Sway prefix is `/usr`; a different **fixture-local** prefix must have
`bin/sway`, `bin/swaymsg`, `bin/wtype` and its matching libraries. Sway runs
nested in its own private Xvfb; GTK must actually be GdkWayland on the Wayland
path. Keyboard injection uses wtype; pointer gestures use XTEST into that
private compositor. These are synthetic native display-path events, not
physical input. Controlled clock/state hooks and direct GTK calls in specific
retained scripts remain supporting methods, as disclosed in the matrix.

The retained workspace restart predates WM-07's startup recovery choice. Its
adapter explicitly answers only the actual mapped "Recover last workspace?"
dialog with Restore Latest through Gtk.Dialog.response, then retains all layout,
navigator and ordinary-session identity assertions. This setup is logged as
fixture.restore-latest.api; it is not native D30 acceptance. Normal entry-point
launches, corrupt-config recovery and other dialogs are not intercepted. The
separate workspace recovery native probe remains required for 019/WM-07.

The retained lifecycle child restarts likewise answer that exact dialog through
fixture API. They choose Keep Saved Workspace when available, otherwise Restore
Latest when config and backup agree. A SIGKILL can follow durable config before
its automatic backup: restoring an older snapshot would invalidate the original
persisted-created-pane crash scenario. The existing crash, original identity,
input-after-restart, and no-recreation assertions remain unchanged. This setup
is logged as fixture.keep-saved-workspace.api, with its actual response value.

The activity component's restart has an explicit --restore-workspace-fixture
option for the same setup. Only its retained restart driver supplies it; the
exercise, normal launch and separate native recovery probe do not. Both retained
copies of the verified lifecycle driver use the same lifecycle adapter.

The retained wheel fixture targets the mapped VTE's actual center and waits for
the native pointer to be inside its allocation before injecting its original
wheel sequence. Each TUI target uses its own VTE. A window-fraction coordinate
can land outside the terminal when native window sizes/sidebar allocations
differ. Coalescing, actual mouse-report bytes, program/history behavior, pane
identity and unintended-input assertions remain mandatory.

The retained wheel fixture's server-option oracle is adapted from mouse-off to
mouse-on under the owner's 23 December 2026 policy correction. Its immutable
input and hash remain unchanged. History navigation for non-reporting programs,
actual child mouse reports, coalescing, input-byte and pane-identity assertions
are retained; the policy change does not waive any wheel or clipboard check.

Created-terminal ownership, ownership lifecycle and manual-mark restart
adaptations use workspace_startup_fixture.activate_saved_workspace_fixture.
Continuity's restart opts in with --saved-workspace-fixture. Only during those
explicit activations does setup answer the exact WM-07 dialog (Keep Saved when
available, otherwise Restore Latest). Its JSON is descriptive setup, not a
passing recovery check: directly destroyed legacy GUI fixtures may not have
finished a backup. All original persistence, input, identity and action checks
remain. The timer is removed after activation and cannot answer later dialogs.
Normal launch and the separate native WM-07 probe do not use this helper.

The retained Files-menu adapter accounts for the explicit WM-02/03 addition:
Copy on files, plus Paste/Add new folder/Add new file on directories, followed
by a separator and the original five clipboard actions in their original order.
Both groups and the total count are exact. All ten native clipboard-value,
selection-preservation and no-open/expand checks remain. Presence of the new
group does not establish creation/copy behavior; native WM-02/03 probes are
separate requirements.

The nested Sway baseline output explicitly uses 1600x1000, matching its private
Xvfb host. Its default 1024x768 mode is not evidence of a roomy window. Before
a continuity drag, both actual tab labels must be mapped; stale hidden-label
coordinates can instead drag a pane splitter. Terminal-menu retains its original
roomy/inactive-rename assertions and additionally checks a real 920px window
(private output resize on Wayland), selected short/long-label controls/tooltip and
same panes. Separate UI/D6 constrained/scaling evidence remains required.

Continuity's explicit Restore Latest setup includes the project choice recorded
before ordinary Quit. Its strict no-background-focus assertion compares against
that independent fixture record. Keep Saved/no recovery retains None, and
background tab loading cannot change either expected choice. No runtime app
state is used to manufacture the expected restart selection.

Supply a clean full-history candidate checkout owned/readable by UID 12345,
with all schema tags at their pinned commits. Run these tools **from that exact
checkout**; no other installed ATerm import is accepted. Start the fixture's
private `user@12345.service` so `/run/user/12345/bus` exists. Give each command
a bounded transient **system** service named
`aterm-core-replay-NONCE.service`, running as UID 12345, with MemoryMax=1792M,
MemorySwapMax=0, TasksMax=448, RuntimeMaxSec=900, OOMPolicy=kill,
KillMode=control-group and SendSIGKILL=yes. The command must live in that
cgroup, outside init.scope. Use a fresh instance of that service per command;
do not attempt all 72 jobs under one 900-second lifetime.

Root must create `/opt/aterm-core-replay/fixture.json`, root-owned regular mode
0444, with exactly:

```json
{"version":1,"kind":"core-integrated-replay","nonce":"32-lowercase-hex","revision":"40-lowercase-hex","uid":12345}
```

Use real valid hex values. This marker grants no host authorization. It binds
the independent container/cgroup/network checks to the chosen SHA. Do not
create it on a workstation to bypass refusal. All commands below belong
inside the validated bounded service, not an operator or agent pane.

## Prepare and run

```sh
/usr/bin/python3 tests/acceptance/core_replay/replay.py prepare \
  --checkout /absolute/frozen/candidate --sha FULL_CANDIDATE_SHA --version 1.3.0 \
  --nonce FIXTURE_NONCE --output /absolute/new/private/replay --sway-prefix /usr

/usr/bin/python3 tests/acceptance/core_replay/replay.py run \
  --output /absolute/new/private/replay x11 --job normal-launch
/usr/bin/python3 tests/acceptance/core_replay/replay.py run \
  --output /absolute/new/private/replay wayland --job normal-launch
```

Start with normal-launch. It launches **actual `python3 -m aterm` and source
`bin/aterm`**, queries only their explicit live child PID/start identity and
private display, and requires their own main window: X11 visible window with
matching `_NET_WM_PID`, `_GTK_APPLICATION_ID` and title, or native Sway IPC with
matching PID/app_id, xdg_shell, focus and positive geometry. It never calls
create_application, build_window or do_activate. An alive stalled process is a
failed normal-launch attempt. API-driven mapping elsewhere is separate. An
actual failure here is retained for investigation, not suppressed to continue
claiming that the ordinary launcher maps. Installed normal-launch mapping is
not claimed by this source-only job.

Run the other job names shown by `plan`, individually on each display. Pair
workspace/continuity/ownership/activity/marks exercise and restart phases by
using the single corresponding job; its private state is shared only between
those phases. Every job gets fresh HOME/config/runtime/tmux/cache/data/state
and bus/display resources. Short `/tmp/r-*` runtime roots avoid AF_UNIX length
overflow. App imports are proven to come from the frozen candidate, and each
script log gets an actual Gdk display + source/SHA/version/job/attempt header.

Each attempt uses a real `aterm-accept-UUID.scope` in `aterm-replay.slice` with
1536 MiB, zero swap, 384 tasks, 750-second runtime, 3-second stop and OOM group
kill. The child verifies effective kernel and manager limits before any driver
runs. The parent revokes a private PID/start-bound permit before cancellation;
cleanup queries/stops only that generated scope and records actual emptiness.
Failed scopes remain observable until cleanup, and a known OOM/resource failure
invalidates a job even if its driver exited zero. If an interrupted launcher
has not settled, one absent-unit query is recorded as unverified cleanup;
permit revocation alone does not count as an empty-scope receipt.
The container ceiling independently covers sibling user-manager work. There is
no inline fallback. Only one attempt per backend/job is allowed in an output;
use a new output after failure rather than overwriting evidence. Interrupted or
failed runs retain logs and a failing receipt where the controller survives;
an absent receipt stays Not run. Preserve outputs before exact container cleanup.

No provider CLI can be invoked through the blocked agents job. Do not add
credentials, old HOME, tokens or automatic sign-in to make it runnable.

## Assemble and interpret

```sh
/usr/bin/python3 tests/acceptance/core_replay/replay.py assemble \
  --output /absolute/new/private/replay --gate
```

This writes `candidate-matrix.json`, all 196 rows, and separate
`normal-launcher.json`. It verifies artifact/driver hashes, actual script
headers, the matching real scope cleanup record, explicit per-row checks,
targeted JUnit with no skips/failures, all 60 switcher targets, 10 file/folder
clipboard combinations and the full pinned historical schema rows. A failed
or missing check cannot be replaced by a generic job exit 0. Old empty-scope
text alone cannot satisfy the new cleanup receipt. Candidate/version changes,
modified sources or modified logs are refused. Normal-launch is an additional
gate prerequisite, separate from the 196 required display rows. `--gate` also invokes
the candidate's real summariser; any open row or missing/failed normal-launch
returns nonzero. Without `--gate`, zero means an informational matrix was
assembled without failed cases, **not** release acceptance. No final
`acceptance.json` or release approval is published by this checkpoint.

Always manual/conditional **Not run** here: C-01–C-04 and 008/SC-005 need fresh
uncoached people, verbatim answers/demonstrations and owner observations; B4,
D8 and 008/SC-002 lack the required authenticated live-agent cases. Screenshots,
raw PTY recordings, mocks and programmatic labels do not fulfill those parts.
016/SC-005 still needs an actual comparable 1.0 teardown scenario;
016/SC-006 needs exact-candidate installed/new-feature evidence plus actual
pinned 1.0 rollback. The integration owner's separate 1.0/1.2 lifecycle and
interrupted-install receipts can be integrated later under a new explicit
policy; none is imported or relabelled here. The tools do not waive rows or
accept historical release-specific exceptions.

The 1.5.0 inventory adds 019/WM-01–WM-11 and 020/UI-01 without borrowing older
core receipts. Record their separate native/installed-app and human evidence
under the same exact-revision release gate. The catalogue leaves them Not run
until that evidence is integrated; no successful retained job waives them.
