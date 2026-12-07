# REL-BACKSTAFF — pane loss under host memory pressure

Evidence and design note, 2026-12-05. Owner of the item: DeepSeek (runtime), with Codex as
co-owner. This is a **read-only investigation**: no host OOM was reproduced, no live ATerm pane was
queried, and no production code was written. Where a statement is an inference rather than a
recorded fact, it says so.

Author checkpoint `bf22dd8c9311100d672ca363c241f6e580cac525`, branch
`rel/BACKSTAFF`. Codex independently re-read the narrow historical kernel
and scope journal windows below on 5 December before integration.

## 1. What the journal records

Both incidents follow the same shape: a global out-of-memory kill of one process inside an
interactive **tmux pane scope**, followed about 89 seconds later by systemd stopping that scope,
which SIGKILLs the pane shell and everything running with it.

### 3 December 2026

```
Dec 03 05:48:50 kernel: oom-kill:constraint=CONSTRAINT_NONE,...,global_oom,
  task_memcg=/user.slice/user-1000.slice/user@1000.service/app.slice/
             app-org.gnome.Terminal.slice/tmux-spawn-e493d076-....scope,
  task=python3,pid=3748509,uid=1000
Dec 03 05:48:50 kernel: Out of memory: Killed process 3748509 (python3)
  total-vm:32696900kB, anon-rss:32265888kB, ..., oom_score_adj:200
Dec 03 05:50:19 systemd[1632]: tmux-spawn-e493d076-....scope:
  Killing process 3747324 (bash) with signal SIGKILL.
Dec 03 05:50:19 systemd[1632]: tmux-spawn-e493d076-....scope: Failed with result 'oom-kill'.
```

### 5 December 2026

```
Dec 05 09:13:41 kernel: oom-kill:constraint=CONSTRAINT_NONE,...,global_oom,
  task_memcg=/user.slice/user-1000.slice/user@1000.service/app.slice/
             app-org.gnome.Terminal.slice/tmux-spawn-4e2ecf79-....scope,
  task=pytest,pid=924186,uid=1000
Dec 05 09:13:41 kernel: Out of memory: Killed process 924186 (pytest)
  total-vm:45008624kB, anon-rss:42558228kB, ..., oom_score_adj:200
Dec 05 09:15:10 systemd[1632]: tmux-spawn-4e2ecf79-....scope: Stopping timed out. Killing.
Dec 05 09:15:10 systemd[1632]: tmux-spawn-4e2ecf79-....scope:
  Killing process 3743766 (bash) with signal SIGKILL.
Dec 05 09:15:10 ... Killing process 2613467 (codex) ... 2616611 (uv) ...
                2616714 (python) ... 2298116 (codex-code-mode) with signal SIGKILL.
Dec 05 09:15:10 systemd[1632]: tmux-spawn-4e2ecf79-....scope: Failed with result 'oom-kill'.
Dec 05 09:15:10 systemd[1632]: tmux-spawn-4e2ecf79-....scope:
  Consumed 2w 1d 14h 2min 25.663s CPU time, 72.8G memory peak, 1.5G memory swap peak.
```

The 5 December scope journal reports a 72.8G memory peak and over two weeks
of accumulated CPU time. Accumulated CPU time does not establish elapsed
scope lifetime. The killed task's anonymous RSS was 42,558,228 KiB, about
40.6 GiB. The 3 December victim had 32,265,888 KiB, about 30.8 GiB.

## 2. Recorded failure mechanism

Everything a shell starts inherits that shell's cgroup. A shell inside a tmux pane lives in that
pane's `tmux-spawn-*.scope`, so a test run from an interactive pane is accounted to the pane.
Verified on this host:

```
/proc/self/cgroup (this session's shell):
  .../app.slice/app-org.gnome.Terminal.slice/vte-spawn-085f9842-....scope
```

The kernel's line says `global_oom` with `constraint=CONSTRAINT_NONE`: the host ran out of memory
as a whole, rather than this task hitting its own cgroup limit. The recorded
victims are `pytest` at about 40.6 GiB anonymous RSS and `python3` at about
30.8 GiB on 3 December. These excerpts do not prove either was the largest
allocation on the host. Systemd marks the unit that
contained the victim as failed with `Result=oom-kill`; on the stop path its remaining processes are
SIGKILLed, and the pane shell dies with them. The dedicated ATerm tmux **server** survived both
times because it does not live in that pane's scope.

So the loss is not "tmux killed the pane": it is *memory pressure plus scope inheritance*. Any long
test started from a pane puts both its memory and its failure into the pane's fate.

## 3. The control, reproduced in a bounded disposable scope

Two probes, both bounded and disposable, neither touching a live pane or reproducing host OOM.

Placement — a transient scope in ATerm's own slice:

```
$ systemd-run --user --scope --slice=aterm-tests.slice --unit=rel-backstaff-probe \
    -p MemoryMax=32M -- bash -c 'cat /proc/self/cgroup'
Running as unit: rel-backstaff-probe.scope
0::/user.slice/user-1000.slice/user@1000.service/aterm.slice/aterm-tests.slice/rel-backstaff-probe.scope
```

Behaviour under a limit — a 300 MiB allocation attempted in a 64 MiB scope:

```
$ systemd-run --user --scope --slice=aterm-tests.slice --unit=rel-backstaff-mem \
    -p MemoryMax=64M -- python3 -c 'bytearray(300*1024*1024)'
journal:
  rel-backstaff-mem.scope: A process of this unit has been killed by the OOM killer.
  rel-backstaff-mem.scope: Failed with result 'oom-kill'.
  aterm-tests.slice: A process of this unit has been killed by the OOM killer.
  aterm.slice: A process of this unit has been killed by the OOM killer.
```

The agent's bounded-probe excerpt attributes failure to `rel-backstaff-mem.scope`, then to its parents `aterm-tests.slice` and
`aterm.slice`. No pane scope is mentioned anywhere. That is the whole design in one experiment: a
bounded slice turns a host-wide hazard into a contained, recorded event.

## 4. Keeping heavy tests out of interactive pane scopes

Three independent layers; each is useful alone, and the first is the only one that must be
policy rather than code.

1. **Policy (already true in the ops scripts).** Acceptance and heavy suites are launched from
   `scripts/ops/*` in disposable worktrees, not typed into an agent pane. This note exists partly
   because that policy was not followed on 3 and 5 December.
2. **A wrapper that moves the run into a bounded slice.** The ops runner would invoke the suite as
   `systemd-run --user --scope --slice=<app>.slice --unit=aterm-tests-<n> -p MemoryMax=… -p
   MemorySwapMax=0 -- python3 -m pytest …`. Consequence to state plainly: a suite that exceeds the
   limit is killed at the limit instead of taking the machine down — desirable, but it means the
   bound must be generous enough for the real acceptance runs, and a killed run must be reported as
   such, not retried blindly.
3. **A refusal check inside the test harness.** `/proc/self/cgroup` names the scope; if it matches
   `tmux-spawn-*` or `vte-spawn-*` and the run is a heavy suite (acceptance, soak, schema
   compatibility), refuse and say how to run it properly. This is the fail-closed mirror of what
   the acceptance isolation guard already does for `TMUX_TMPDIR`, and it would have caught both
   incidents.

## 5. Dead-pane and telemetry evidence that is feasible

Recorded, reproducible, and available without touching live panes:

| Signal | Source | Proves |
|---|---|---|
| `Result=oom-kill` on a scope | `systemctl --user show <unit> -p Result` / journal | the unit died of memory, not of a signal from ATerm |
| `MemoryPeak`, `CPUUsageNSec`, lifetime | the same unit properties / journal "Consumed …" line | which unit carried the pressure, and for how long |
| OOM victim PID and its `task_memcg` | kernel journal line | the exact scope a victim belonged to |
| scope → pane attribution | `tmux-spawn-*` unit name and "tmux child pane <pid> launched by process <ppid>" | which pane was lost, and when it started |
| ATerm's own view | existing observation code (TEL-02 contract, TEL-01) | what the app shows the operator after the fact: Ended, not "recovered" |

What is **not** feasible, and should not be promised: reconstructing the dead pane's scrollback or
its last command from systemd data. The journal records lifecycle and resource facts, not terminal
contents — which is also what TEL-01 requires the boundary to exclude.

## 6. Clean Ubuntu packaging feasibility (KT03 / TEL-02), design level

This section records the initial design assessment. Owner authorization and
KT02 were subsequently approved. Current implementation and acceptance are
recorded in the [core readiness register](core-release-readiness.md). The
original provider/component verification remains preserved on
`codex/kt08-quota-reader` at `e25581336ceaa33251c5b018b63ff00bbc1f76f7`.
The suggestions below are historical and do not supersede TEL-01's selected
Unix socket contract or KT03's implemented private storage layout.

- A user service is the natural shape: `systemd --user`, Type=simple or notify, `Restart=on-failure`,
  its own `Slice=` so a crash or OOM in the collector cannot take a pane with it, `MemoryMax=` for
  the bounded-overhead promise, and a socket-activated local endpoint for the TEL-01 read contract
  instead of a port chosen at install time.
- Storage, credentials and the socket all belong under `$XDG_STATE_HOME/aterm`, `$XDG_CONFIG_HOME`,
  and `$XDG_RUNTIME_DIR` respectively; that is what makes a `.deb` removal clean and keeps the
  service out of the user's tmux server.
- The install path must start ATerm with monitoring disabled, absent and offline, and the runtime
  with the GUI absent — the KT03 exit criteria. Each of those is testable in a disposable
  `ubuntu:24.04` container, as the 1.2 packaging probe has already shown.
- Honest limit: the packaging prototype so far proved install/upgrade/desktop-file validity, not a
  long-running service under real load. KT03 must measure that, and TEL-02 needs the TEL-01 contract
  first.

## 7. What this note does not claim

- It does not claim the cause of the 3 and 5 December kills beyond the journal: a **global** OOM
  picked those tasks. Why those workloads grew to about 31–41 GiB is not established here.
- It does not claim ATerm caused anything. ATerm's server survived; the panes lost were terminal
  panes in which heavy processes ran.
- It does not reproduce host OOM, and deliberately did not: the bounded probes show the same
  mechanics at 64 MiB.
- The ~89-second gap between the OOM kill and the scope stop is consistent across both incidents;
  that it is a fixed systemd timeout is an **inference**, not something measured here.

## 8. Suggested next steps, for coordination

1. Adopt a bounded test slice as the only way heavy suites are run (ops script change), with the
   limit chosen from measured acceptance runs rather than guessed.
2. Add the fail-closed refusal to the test harness for heavy suites started in a pane scope.
3. Let TEL-02 record exit reason and scope for dead panes, within the TEL-01 boundary.
4. Keep product remedies (e.g. warnings in the UI, pane restart affordances) as a **separate
   owner decision**, as the plan requires.

## Independent journal verification

The following read-only queries reproduced the kernel victim PID, anonymous
RSS, global-OOM marker and exact pane scope, then the shell SIGKILL and
`Result=oom-kill` 89 seconds later in both incidents. No live pane was queried.
The bounded OOM probe above was retained from DeepSeek's evidence and was
not repeated during integration.

```sh
journalctl -k --since '2026-12-03 05:48:40' --until '2026-12-03 05:49:05' --no-pager -g 'oom-kill|Out of memory:'
journalctl --since '2026-12-03 05:50:10' --until '2026-12-03 05:50:25' --no-pager -g '3747324|tmux-spawn-e493d076'
journalctl -k --since '2026-12-05 09:13:30' --until '2026-12-05 09:13:55' --no-pager -g 'oom-kill|Out of memory:'
journalctl --since '2026-12-05 09:15:00' --until '2026-12-05 09:15:20' --no-pager -g '3743766|tmux-spawn-4e2ecf79|72.8G'
```

The journal establishes the killed process scope and shell PID. It does not
contain the persisted ATerm group/project/terminal ID mapping. Exact linkage
to the reported BACKSTAFF / test row remains unverified by this evidence.
The records do not establish which test allocated the memory or rule out
other causes for other session-loss reports. Keep those limits explicit.
