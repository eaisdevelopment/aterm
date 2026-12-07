# Disposable BACKSTAFF guard acceptance

`test_guard_live.py` is a manual real-systemd acceptance probe. It must not be
run against an operator session. It refuses unless it sees Docker markers,
PID1 systemd, ordinary UID 12345, its owned private mode-0700 HOME at
`/home/runtime/guard-live-home`, `ATERM_GUARD_LIVE_FIXTURE=1`, and that UID's
private local user-manager bus. Its evidence subdirectory must be absent.

Root's disposable-container controller must integrate the exact reviewed
`scripts/ops/test_guard.py`, `_test_safety.py` and `incident_evidence.py`, install
the frozen source, create/chown the private fixture HOME, and start the
container's user@12345 manager. Invoke the harness as UID12345 **inside a
bounded controller service**, or another non-root cgroup outside the generated
user test services. Do not run it under the guard being tested, or from cgroup
`/`: those are ancestor/shared placements which the guard must refuse.

The container-level controller owns all container creation/removal and must
bound total runtime (180 seconds is sufficient), memory, swap and tasks.
The retained image override may be used only after the integration owner reviews
it. This probe never invokes Docker, installs units, starts tmux or displays,
queries operator/agent panes, or changes host services. No image build/pull is
required by this implementation.

Root alone runs this command in the prepared disposable container:

```sh
HOME=/home/runtime/guard-live-home ATERM_GUARD_LIVE_FIXTURE=1 \
  /usr/bin/python3 -I /opt/aterm-desktop/tests/acceptance/test_guard_live.py
```

The guard requests are 128 MiB, zero swap, 32 tasks and 12 seconds for the
success/child-failure cases, or eight seconds for the deadline case. Kernel
memory/task/swap/OOM limits and exact manager runtime/stop policies are checked
independently while each workload is live, against the guard's private verified
record. A sentinel remains in the invoking cgroup while guarded jobs run in
`aterm-tests.slice`. Success must return zero, child exit seven must remain
seven, and a real evidenced deadline must fail and clean the workload plus its
TERM-ignoring owned descendant. PID/start-time rechecks and pidfds prevent PID
reuse from becoming a false cleanup proof. Invalid limits must return 125
without starting the marker-writing child.

The deadline check accepts the guard's documented controller timeout (124) or
a nonzero systemd runtime outcome with exact `Result=timeout` evidence; it does
not reinterpret an unknown/safety failure as a deadline pass. The incident tool
receives only the known live fixture PID and generated exact unit. Historical
OOM victim and terminal attribution must remain unknown. No process/unit
enumeration, arguments, environment, terminal contents or journals are read.

Evidence is private under the fixture HOME's `evidence/` directory. It includes
the sanitized final `result.json`, per-case observed metadata, exact incident
snapshot, and the fixture guard's own private stdout/stderr. Artifacts are not
recursively removed; the disposable-container owner owns their retention and
container cleanup. Failed probes are not retried with weaker limits.

The optional allocating OOM probe is deliberately **not run**: actual finite
`memory.max`, `memory.swap.max=0`, `pids.max` and `memory.oom.group=1` are verified
instead. This acceptance does not reproduce or attribute a historical host OOM.
Implementation validation is syntax and pure private-fixture checks only;
real systemd acceptance remains **Not run** until the root-owned disposable
runner records an exact candidate result.

The implementation's focused validation command was run with a private HOME,
XDG roots and reused pytest-isolation root; installed pytest package code was
explicitly exposed with plugin autoload disabled, without reading owner profiles:

```sh
/usr/bin/timeout 60s /usr/bin/python3 -m pytest -q tests/unit/test_guard_live_validation.py
```

Result: **39 passed in 0.49s**. Both Python files also compiled without executing
acceptance entry points. This result covers pure refusal/validation and private
fixture IO only, with process and manager execution forbidden in those tests.
