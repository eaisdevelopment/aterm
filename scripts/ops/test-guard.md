# Bounded tests and incident evidence

Use the guard for substantial local test runs. It creates one transient **user
service** in `aterm-tests.slice`, separately from the invoking operator or agent
pane. It does not install units, change manager defaults, stop slices, address
tmux servers, or alter owner configuration. A command that exceeds its bound is
failed rather than retried with a larger or missing limit.

```sh
/usr/bin/python3 scripts/ops/test_guard.py -- \
    /usr/bin/python3 -m pytest -q tests/unit
```

Run this from the checkout being tested. The executable must be an absolute
path; remaining arguments are literal argv, with no shell interpolation. Put a
private `dbus-run-session`, Xvfb, or other required test isolation **inside** the
command. This runner is noninteractive and supplies `/dev/null` on stdin.

Defaults are 1024 MiB memory, no swap, 128 tasks and 300 seconds of service
runtime. Overrides are finite and validated before service creation:

```sh
/usr/bin/python3 scripts/ops/test_guard.py \
    --memory-mib 2048 --tasks 256 --seconds 600 -- \
    /usr/bin/python3 -m pytest -q tests/unit
```

Allowed ranges are 64–4096 MiB, 8–512 tasks and 1–1800 seconds. These are
conservative operation limits, not measured requirements for every suite. An
exceeded limit requires investigation; do not increase it blindly. Startup is
limited to 15 seconds, stop to 3 seconds, and the client also has a finite wall
deadline (runtime plus 25 seconds), followed by bounded exact-unit cleanup.

The controller addresses only `/run/user/<current UID>/bus`, ignoring inherited
remote manager and private-session-bus overrides. It requires cgroup v2. The
service worker starts through `/usr/bin/python3 -I` and proves all of these
before starting the workload:

- The actual process cgroup is the generated service inside `aterm-tests.slice`,
  outside the invoking cgroup and outside any `tmux-spawn`/`vte-spawn` scope.
- The exact transient unit's ID, description nonce, main PID, invocation ID,
  slice, type, restart policy, runtime and stop limits match the request.
- The kernel's `memory.max` and `pids.max` are finite and at most the requested
  values, `memory.swap.max` is zero and `memory.oom.group` is one.
- The stop policy is `KillMode=control-group`, `SendSIGKILL=yes`,
  `OOMPolicy=kill`. systemd 255 documents that `OOMPolicy=kill` sets the kernel
  OOM-group attribute; the worker checks the actual attribute as well.
- Its private launch permit still exists and the invoking guard PID/start time
  and cgroup still match. Cancellation removes the permit before stopping the
  launcher or the exact generated service, preventing a queued late worker
  from starting the workload.

Missing support, unreadable limits, unexpected placement or manager responses
cause refusal. There is **no fallback** to running the command in the pane.
Cleanup queries, stops and resets failures only for the generated service after
checking its ownership. It never stops the slice or the caller. An unavailable
manager means cleanup is unverified and the guard fails; the configured service
runtime limit remains in force.
If a canceled launcher may have submitted a queued start and the unit is not yet
observed, the permit is revoked but cleanup remains explicitly unverified; a
single missing snapshot is not proof that the unit cannot appear later.

Each run gives the workload private mode-0700 HOME, XDG and tmux directories,
omits inherited `TMUX`, and sets `ATERM_NO_SCOPE=1` so ordinary ATerm test
processes remain in the service. The existing pytest isolation fixture remains
useful. Only explicitly requested safe environment names are copied, for
example `--inherit-env DISPLAY --inherit-env XAUTHORITY` for a deliberately
private display. `--inherit-env XDG_RUNTIME_DIR` is an explicit opt-in for a
private Wayland runtime; the operator must choose an isolated test display.
`ATERM_TELEMETRY_RUNTIME` always stays in the guard-owned runtime directory,
including when the compositor's runtime is inherited. Explicit display and
test settings such as `GDK_BACKEND`, `G_DEBUG` and the private clipboard/keyboard
fixture flags can also be inherited by name; credentials and manager-bus
overrides cannot.
Environment values and the workload argv are held in a private launch record,
not printed by the guard or placed in the unit description. The launch record
is removed on completion/cancellation. Workload stdout/stderr are streamed as
usual and are the workload's responsibility.

Parent cleanup removes only the known small launch/result files and empty
directories. It never recursively walks test-created files in the pane cgroup.
Nonempty private directories remain, and the summary reports
`retained_private_state`; they can contain sensitive test artifacts and require
deliberate cleanup in an appropriately bounded job. A hard kill of the controller
can leave its private directory. A delayed worker refuses to start if that
controller PID/start identity no longer exists; an already running workload
still has the service runtime and kernel resource limits.

The final JSON summary contains the generated unit, available result/resource
properties, raw workload return code (negative means signal), launcher return
code and cleanup status. Ordinary workload exit codes are preserved, including
signal exits as `128 + signal`. The wrapper uses a worker child wait rather
than relying on systemd's treatment of some terminating signals as clean exits.
No result record is reported as success. Guard safety/cleanup failure returns
125, controller wall timeout 124, cancellation `128 + signal`. These codes can
also be chosen by a test; use the summary to distinguish them. An OOM-killed
service can leave no workload result; the exact unit's `Result=oom-kill` and
systemd-run completion output are retained where available. Missing evidence is
reported as unknown, never inferred from a zero launcher exit.
An earlier zero child exit also cannot hide a later nonzero launcher or known
service failure; both observations remain visible in the summary.

This is resource containment for cooperative tests, not a security sandbox.
A command that explicitly launches a separate systemd scope/service, Docker
daemon workload or another D-Bus-activated service can move work outside this
service. Such commands need their own verified bounds in a disposable fixture;
do not nest the older `tests/acceptance/run_contained.py` under this guard and
assume its separately created scope inherits these limits. The existing runner
has useful exact-scope cleanup, but it does not impose this guard's memory,
task, or runtime limits. Do not use this tool to run destructive owner-state
tests or to reproduce host OOM.

## A narrow incident snapshot

```sh
/usr/bin/python3 scripts/ops/incident_evidence.py --pid 12345
/usr/bin/python3 scripts/ops/incident_evidence.py --unit aterm-test-EXACT_NONCE.service
```

Supply an already known PID and/or one literal `.service`/`.scope` name. The
tool does not discover targets, list units, follow parent processes, query tmux,
read profiles/configuration, or read journals, environment, command lines, file
descriptors, scrollback or terminal contents. Only the current UID's PID facts
are emitted. It reads a bounded allowlist of procfs identity, cgroup, state,
memory, task and OOM-score fields, rechecking PID start time. Unit evidence is a
single exact read-only `systemctl --user show` with an allowlist of lifecycle,
resource and exit properties. Responses are capped at 32 KiB and 3 seconds;
individual procfs reads also have byte limits. It does not stop/reset anything.

Unknown enum/numeric fields become null. Vanished, reused, inaccessible,
foreign-UID or malformed PID evidence is unavailable. A current PID and unit
can be correlated only to the current cgroup snapshot. `pane_attribution` and
`historical_oom_victim` remain explicitly unknown: a current PID, a scope name
or unit `Result=oom-kill` does not establish which historical test allocated
memory or which persisted ATerm terminal row was lost. A missing PID does not
by itself prove death. Historical journal review requires separate narrow
authorization; this tool deliberately does not retrieve free-form logs.

Validation for these scripts uses private files, fake manager responses and
small fake-manager client processes. It does not exercise a display or alter a
live user manager. An actual systemd/cgroup gate belongs in a disposable Ubuntu
fixture before operational adoption; unit tests alone do not establish that gate.
