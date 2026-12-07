# Core + independent telemetry acceptance coverage audit

Audit date: 7 December 2026. Source examined: clean
`aa2b3741a6bbbed17624e46e123a8e78e774c85e`, ATerm `1.3.0`.
This is a source/evidence audit, not an execution report or publication approval.
Only this document was created. No GUI, Docker, manager, tmux, external-agent,
profile or lifecycle operation was run for the audit.

## Release decision supported by the evidence

The repository gate requires **86 IDs on each of X11 and native Wayland: 172
candidate passes**. All require fresh evidence on the exact release SHA and
version. The published 1.2.0 record is useful for scenario selection and driver
discovery; none of its 172 passes can be renamed into a new-candidate pass.
There is no unchanged-code inheritance exemption in `summarise.py --gate`.

The installed telemetry, whole-application upgrade/rollback and BACKSTAFF
rehearsals provide substantial development evidence. They do not yet supply the
complete candidate release matrix. The full pytest/schema/session-smoke/lint
fixture had not passed at this audit's evidence snapshot: its first attempt
refused the root-marker UID before tests. That refusal is neither a suite pass
nor an established product failure. The root integration owner is repairing
and rerunning that fixture independently.

The active goal says “applicable 1.2 regressions”, but the current release gate
and checklist require every retained release row. No narrower interpretation
or waiver is introduced here. Required but unavailable checks remain open until
performed or covered by an explicit release decision represented in the gate.

## Authority and reproducible historical comparison

The requirement sources are:

- `docs/specification/ATerm_MVP_Specification.md`, section 10: 37 A–F IDs.
- `tests/acceptance/comprehension.md`: four release-blocking C-01–C-04 questions.
- `tests/acceptance/release-rows.json`: 45 additional IDs.
- `tests/acceptance/README.md`, Recording; `docs/release-checklist.md`; and
  `.specify/memory/constitution.md`, integrated display/input requirements.
- `docs/product/plan/non-provider-delivery.md`: active A0–A7 work and provider
  deferral. Its final-candidate status remains Not run; component results do
  not update those boxes automatically.

`tests/acceptance/summarise.py` derives IDs from the candidate's own tree. Its
`release_gaps` requires `pass`, exact target commit and target version for each
`(id, display)` pair. Separately, `stale_reasons` detects changed covered paths
or evidence outside the target's ancestry. The accepted results are `pass`,
`fail`, `assumed`, `not-run`; there is no N/A or exception parser.

Historical record:
`/media/dev/14tb/Nextcloud/Code/AI/ATerm/temp/aterm-1.2-release/final/published/acceptance.json`.
All 172 records are passes on
`0c25ee9b20a51b90a9846e04091edb89e7cfd514`, version `1.2.0`.
Against the audited candidate, the pure summariser found:

| Comparison | Result |
| --- | --- |
| Required unique IDs / display pairs | 86 / 172 |
| Historical rows with changed covered paths | 124 |
| Changed-path reasons | 100 at `aa424654849c`; 24 at `aa2b3741a6bb` |
| Historical rows without a changed-path reason | 48; still fail exact-candidate gate |
| Exact revision/version gate gaps | 172 |

The read-only check can be reproduced from the audited checkout; it uses only
source reading and bounded Git reads, and writes no report:

```sh
/usr/bin/timeout 60s /usr/bin/python3 -I - <<'PY'
from collections import Counter
from pathlib import Path
import re
import runpy
repo = Path('/tmp/worktrees/aterm-codex-core-acceptance-audit')
target = 'aa2b3741a6bbbed17624e46e123a8e78e774c85e'
source = Path('/media/dev/14tb/Nextcloud/Code/AI/ATerm/temp/aterm-1.2-release/final/published/acceptance.json')
module = runpy.run_path(str(repo / 'tests/acceptance/summarise.py'))
rows = module['read_evidence'](source)
stale = module['stale_reasons'](repo, rows, target)
gaps = module['release_gaps'](repo, rows, target)
print({'rows': len(rows), 'ids': len({r.row_id for r in rows}),
       'stale': len(stale), 'gate_gaps': len(gaps),
       'reasons': dict(Counter(reason for _, reason in stale))})
text = (repo / 'docs/product/plan/core-acceptance-gap-audit.md').read_text()
table = text.split('## Complete required-row execution map')[1].split('## Input fidelity')[0]
covered = set(re.findall(r'`([^`\n]+)`', table))
required = {row.row_id for row in rows}
missing = sorted(required - covered)
print({'mapped_required_ids': len(required & covered), 'missing_ids': missing})
assert len(rows) == 172 and len(required) == 86
assert len(stale) == 124 and len(gaps) == 172 and not missing
PY
```

Audit execution: exit 0; 86/86 IDs appear in the execution tables, no missing
IDs; comparison counts above matched. This is documentation/source validation,
not a product test.

The normal final verifier is:

```sh
/usr/bin/python3 tests/acceptance/summarise.py /absolute/new/acceptance.json \
  --repo /absolute/frozen/candidate --release FULL_CANDIDATE_SHA --gate
```

Also submit that same SHA and JSON to `.github/workflows/release-evidence.yml`.
The workflow validates the record, not the truth of linked artifacts, display
input or owner answers. Those need review. A later candidate SHA requires new
exact-SHA records; do not mechanically rewrite `commit` after an integration
change.

## Candidate-specific evidence available at the snapshot

Evidence root:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07`.
These are local evidence paths, not instructions to mutate them.

| Existing evidence | Established scope | Remaining limitation |
| --- | --- | --- |
| `installed-cf2aebd-summary.json` and matching log/archive | Installed telemetry and application lifecycle rehearsal on X11/native Wayland, including upgrade/restart/rollback | Earlier integration SHA, not the audited/final SHA and not the 172-row record |
| `installed-3cb552f-summary.json` and matching log/archive | Exit 0; both displays, baseline/candidate/restart/rollback; private server/session/window/pane and foreground PID/start ticks preserved; foreground input remained zero | Summary explicitly calls itself an installed development rehearsal, not final acceptance; target is `3cb552f2c9bbdaa5afd5de718ff90010d735c104` |
| `guard-3cb552f/` and installed summary | Real success exit 0, preserved child failure 7, deadline cleanup/owned descendants dead, invalid limits refused, parent sentinel survived; kernel memory/pid/swap/runtime bounds and cgroup separation recorded | A5 component evidence on earlier SHA; optional allocating OOM probe was Not run and must stay so |
| `core-guard-unit.log`, `integrated-guard-unit.log`, invariant logs | Focused supporting guard/invariant checks | Do not substitute for real lifecycle or full suite |
| `core-aa2b374.bundle`, bundle verification, `regression-controller-unit.log`, `release-archive-unit.log` | Frozen input/tooling and focused controller/archive validation | Creating a bundle or testing its controller is not an application gate pass |
| `regression-aa2b374-launch.log` | `passed: false`, exact fixture CID/output identified | Root reports pre-test marker UID refusal; no completed pytest/schema/session-smoke/lint result yet |

The installed lifecycle result must not be paraphrased as “same attached client
across every GUI restart”: clients are expected to change with a GUI restart.
Use the exact client comparisons for operations which retain an attachment;
the durable same-pane/foreground-process comparisons cover the whole cycle.
Historical 300-second telemetry measurements retained in the delivery plan are
component evidence, not automatically new-candidate sustained measurements.

## Runnable execution surfaces and prerequisites

Commands below are a plan for the integration owner. They were **not run** for
this audit. Run destructive/interactive cases only in the bounded disposable
fixture, never against the owner's GUI, profiles, clipboard, bus, tmux server or
user manager. Use the system Python; no pip/venv or host service changes.

### P1: full regression controller, then separate mutation check

The new `tests/acceptance/core_regression_ci.py` owns an exact labelled CID,
freezes a supplied Git bundle and its probe/controller, verifies caps, prepares
Ubuntu dependencies, disconnects the preparation network, and runs both display
workers as private UID 12345 outside `init.scope`. Preparation uses the network
for apt inside the disposable container; measured test workers require only
loopback. It does not build or pull an image. Prerequisites are an existing exact
image ID with Ubuntu 24.04/systemd/GTK/VTE/tmux/Xvfb/Weston/compiler base,
container cgroup delegation, Docker access, a full-history bundle including all
eight pinned schema tags, and a NEW private output under safe existing parents.

```sh
/usr/bin/timeout 1800s /usr/bin/python3 tests/acceptance/core_regression_ci.py \
  --image sha256:EXACT_EXISTING_IMAGE_ID \
  --bundle /absolute/frozen/candidate.bundle \
  --revision FULL_CANDIDATE_SHA --output /absolute/private/new-regression-output
```

Use a fresh output for retry; inspect `result.json`, copied `container/summary.json`,
per-display results/logs and JUnit, plus exact-CID cleanup. Success requires all
seven steps on both displays: actual display type, normal entry point alive and
silent, mapped window, full pytest, schema compatibility, session smoke and
pyflakes. JUnit must be nonempty with zero skips/failures/errors and must include
the real VTE/tmux clipboard test. Schema output must cover every pinned old
release plus the current revision; the fixture validates those tags. Preserve
the distinction between the entry point merely staying alive and a mapped GUI.

The underlying worker commands, already bounded by that fixture, are:

```sh
/usr/bin/python3 -m pytest -q -p no:cacheprovider --basetemp=PRIVATE_PATH --junitxml=PRIVATE_REPORT
/usr/bin/python3 tests/acceptance/schema_compatibility.py
/usr/bin/python3 tests/acceptance/session_smoke.py
/usr/bin/python3 -m pyflakes aterm
```

The worker adds the private display, XDG/HOME/TMUX/telemetry roots and private
session bus where needed; these bare commands are not safe host-run recipes.
X11 uses Xvfb with XTEST; native Wayland uses private headless Weston and the
compiled `weston_keyboard.c` input module. Check `GdkX11Display` versus
`GdkWaylandDisplay`, not just an environment variable.

`docs/release-checklist.md` additionally requires the mutation check. It is not
one of this controller's seven steps. In a separate expendable candidate clone
inside the private fixture, under the new bounded guard, run:

```sh
/usr/bin/python3 scripts/ops/test_guard.py --memory-mib 1024 --tasks 128 --seconds 300 \
  -- /usr/bin/python3 scripts/mutation_check.py
```

Require exit 0 and **7/7 documented mutations caught**, then verify the clone's
source is restored. The script deliberately edits/restores sources; never use
the evidence input or owner's checkout for it. This was not run by the audit.
Passing P1 supports many assertions below but does not execute all 86 integrated
scenario IDs or obtain owner comprehension answers.

### P2: inherited matrix replay sources

Let `H` denote
`/media/dev/14tb/Nextcloud/Code/AI/ATerm/temp/aterm-1.2-release`.
`H/runner/replay.py` and `templates.py` are the historical receipt-aware replay
sources. They distinguish 74 inherited IDs and 12 newer IDs per display, giving
148 + 24 = 172 records. The newer set is all six 016 rows, 008/SC-006,
009/SC-006 and the four BL rows. Do not mistake its `--spec016` name/help for
only six IDs or only 12 display records: assembly requires the full 24 pairs.

The replay CLI shape is:

```sh
/usr/bin/python3 H/runner/replay.py prepare --checkout /absolute/clean/candidate \
  --sha FULL_CANDIDATE_SHA --version 1.3.0 --output /absolute/new/replay \
  --sway-prefix /absolute/fixture/sway-prefix
/usr/bin/python3 H/runner/replay.py run --output /absolute/new/replay x11
/usr/bin/python3 H/runner/replay.py run --output /absolute/new/replay wayland
/usr/bin/python3 H/runner/replay.py assemble --output /absolute/new/replay \
  --spec016 /absolute/new/24-feature-pairs.json
```

Here `H/` is notation to expand to the absolute path above, not a literal
installed command. These are **adaptation inputs, not approved host commands**.
The default template points to the preserved 1.0 release tree and the default
Sway prefix is a historical temporary path. Validate/materialize a frozen copy
with current candidate paths/version, no inherited logs, and correct native
input tools inside the disposable fixture before running. The runner checks a
clean exact checkout and hashes fresh job logs/screenshots/receipts, then
assembles the inherited matrix. Preserve those safeguards when adapting it.

Its jobs are `workspace`, `lifecycle`, `clipboard`, `files`, `config-error`,
`f4b`, `grid`, `pointer`, `programs`, `owner`, `agents`, `features-keys`,
`features-viewer`, `features-activity`, `features-unit`, `verified-created`,
`key-policy`, `policy-unit`, `switcher-targets`, `switcher-contract`,
`switcher-lifecycle`, `ownership-created`, `ownership-lifecycle`, `manual-marks`,
`ownership-unit`, `strict-compatibility`. `run ... --job NAME` selects a job.
The table below maps every required ID to these sources or to newer drivers.

Important prerequisites/porting gaps:

- Historical runners create `aterm-accept-*.scope` via `run_contained.py` and
  their assembler checks its empty-scope receipt. That older scope has no new
  MemoryMax/TasksMax/RuntimeMax bounds. The new guard documentation explicitly
  warns that a separately created sibling scope does not inherit its invoking
  guard service's limits. Retain an independently capped container and verify
  each scope or port jobs to the bounded service and update receipt validation.
  Do not forge the old cleanup breadcrumb to make assembly pass.
- Supply private HOME/config/data/state/cache/runtime/TMUX roots, a private
  D-Bus session, compositor/socket, telemetry runtime and fresh files for each
  case. Stateful exercise/restart phases must share their own fixture state.
  Respect `isolation.py` and `require_process_scope` checks rather than bypassing
  them by setting a claimed scope name.
- Several historical probes hardcode temporary Sway paths or `xdotool`; the
  replay uses Sway/wtype and sometimes XTEST through its private outer X server.
  The new P1 Weston keyboard FIFO is not a drop-in implementation of the old
  `--keys` argv. Test adapters/pointer delivery before crediting any row.
- Agent jobs can depend on authenticated external CLIs. Never transplant old
  credential paths, tokens, HOME or command lines. Resolve their explicit
  availability/consent conditions independently; do not run them automatically
  merely because a historical driver exists.
- `H/final/assemble_candidate.py` contains hardcoded historical checkout/version
  paths and reads old artifacts. It must not be used to stamp current Git HEAD
  onto historical results. The receipt-aware replay is the useful starting
  point, not a license to relabel artifacts.

### P3: newer retained feature and lifecycle drivers

These are exact current-repository CLI shapes, to run inside the validated
per-display fixture with its own private environment and bounds. `KEY_ARGV` is
one quoted argument containing the verified display injector's command argv;
`PRIVATE_CASE` is the new case's own directory. Keep paired phases together.

```sh
/usr/bin/python3 tests/acceptance/workspace_continuity_live.py initial PRIVATE_CASE --pointer-evidence PRIVATE_SCREENSHOTS
/usr/bin/python3 tests/acceptance/workspace_continuity_live.py restart PRIVATE_CASE --pointer-evidence PRIVATE_SCREENSHOTS
/usr/bin/python3 tests/acceptance/keyboard_chrome_live.py --keys 'KEY_ARGV'
/usr/bin/python3 tests/acceptance/viewer_reload_live.py --keys 'KEY_ARGV'
/usr/bin/python3 tests/acceptance/activity_dashboard_live.py exercise PRIVATE_CASE --keys 'KEY_ARGV'
/usr/bin/python3 tests/acceptance/activity_dashboard_live.py restart PRIVATE_CASE --keys 'KEY_ARGV'
/usr/bin/python3 tests/acceptance/terminal_switcher_live.py --keys 'KEY_ARGV'
/usr/bin/python3 tests/acceptance/ownership_live.py load PRIVATE_CASE --keys 'KEY_ARGV'
/usr/bin/python3 tests/acceptance/ownership_live.py restart PRIVATE_CASE --keys 'KEY_ARGV'
/usr/bin/python3 tests/acceptance/marked_terminals_live.py exercise PRIVATE_CASE --keys 'KEY_ARGV'
/usr/bin/python3 tests/acceptance/marked_terminals_live.py restart PRIVATE_CASE --keys 'KEY_ARGV'
/usr/bin/python3 tests/acceptance/navigator_search_live.py --keys 'KEY_ARGV' --screenshot PRIVATE_SCREENSHOT
/usr/bin/python3 tests/acceptance/viewer_navigation_live.py --keys 'KEY_ARGV' --with-wrap --evidence PRIVATE_EVIDENCE
/usr/bin/python3 tests/acceptance/all_terminals_live.py --screenshot PRIVATE_SCREENSHOT
/usr/bin/python3 tests/acceptance/history_find_live.py --screenshot PRIVATE_SCREENSHOT
/usr/bin/python3 tests/acceptance/config_recovery_live.py
/usr/bin/python3 tests/acceptance/containment_live.py
```

Some probes use synthetic state/failure/clock hooks while still driving the
real integrated app; label those precisely. `all_terminals_live.py` also has
Sway IPC/pointer assumptions, and history/config/containment require the
verified process scope. P1 does not automatically run these scripts.
`H/final/new_features_replay.py` groups overview/history-find/config-recovery;
`H/final/viewer_navigation_replay.py` groups navigator type-ahead/viewer
navigation/wrap. Both need adaptation to the new bounded display fixture.
`H/final/workspace/run.py` and `H/final/menus/run.py` retain the 016 continuity,
tab-menu and file/folder clipboard probes. Their current purpose here is source
discovery, not fresh evidence.

## Complete required-row execution map

Every ID below needs two fresh records. **All remain open for the final SHA at
this audit snapshot.** “Replay job” means the P2 job/source, and “live driver”
means P3. Unit checks supplement the integrated scenario where the spec calls
for both. Broadly similar lifecycle evidence is a lead, not an automatic pass.

### MVP: 37 IDs

| Required IDs | Fresh observation and existing execution source |
| --- | --- |
| `A1`, `A2`, `A4`, `A5` | Replay `workspace`: groups/projects, reorder/rename/move preserving identities and paths, remove without deleting files, unavailable project isolated from others |
| `A3` | Replay `workspace` exercise + restart: persisted organization/terminals; P1 session smoke alone does not cover the organization matrix |
| `B1`, `B2`, `B3`, `B6`, `B7` | Replay `workspace`: nine terminals across three projects, root cwd/independent commands, switching under output, unrelated default tmux unaffected |
| `B4` | Replay `agents` (X11 `agents-recheck`, Wayland inherited agents): two Claude Code + one Codex interactive in the same project **if installed/authenticated**; report each unavailable case |
| `B5` | Replay `programs`: real interactive TUI resize/redraw/PTY dimensions, not just a shell or mocked widget |
| `C1`, `C2`, `C3` | Replay `lifecycle`: normal quit, GUI SIGKILL, input-waiting CLI resume; compare exact sessions and foreground processes. P1 smoke/installed rehearsal supply narrower supporting scenarios |
| `C4`, `C5` | Replay `workspace`: cancel close preserves all, confirm closes only intended terminal |
| `C6`, `C7` | Replay `lifecycle`: externally ended session is not falsely restored; killing only the dedicated private server preserves metadata and does not silently recover lost processes |
| `D1`, `D2`, `D3`, `D4`, `D5`, `D6` | Replay `clipboard`: external clipboard ownership, native paste/no extra LF, selection-copy vs interrupt, actual VTE context menu, multiline Unicode, viewer/terminal exchange; inspect actual selection and input bytes |
| `D7` | Replay `features-keys` plus normal Add Group entry: ordinary GTK field shortcuts stay ordinary |
| `E1` | Replay `clipboard`/`files`: multiple visible source viewers; apply the later editing spec rather than treating original readonly wording as a regression |
| `E2`, `E6`, `E7`, `F3` | Replay `files`: new file discovery, inaccessible/deleted/binary handling, no recursive scan/watch of unopened large tree; usable active projects/terminals/files |
| `E3`, `E4`, `E5` | Replay `features-viewer` / `viewer_reload_live.py`: external edit, atomic replace and later writes, released monitors on close |
| `F1` | Replay `verified-created` (`inherited/lifecycle-live-verified`): forced GUI exit immediately after creation preserves durable association with the existing live session |
| `F2` | Replay `config-error`: malformed original preserved and visible error |
| `F4` | Replay `f4b`: real missing dependency produces visible actionable failure; P1 dependency-present success cannot prove this |

### Retained additions: 45 IDs

| Required IDs | Fresh observation and existing execution source |
| --- | --- |
| `D8` | Replay `key-policy`, `features-keys`, `programs`, `agents`: full focused-VTE key-routing matrix and individual actual program/backend cases; raw PTY recorder supports routing assertions |
| `E8`, `Undo after reload`, `Save safety` | Replay `features-viewer` / viewer reload: dirty reload consent, undo isolation after reload, atomic save/preservation and failure cases |
| `E9` | Replay `grid`: group grid visible targets/layout/focus behavior |
| `F4b` | Replay `f4b`: dependency bootstrap/error variants, separate from normal successful startup |
| `008/SC-001` | Replay `policy-unit` + `key-policy`: accelerator/handler inventory, allowed policy/named exception, F10 outside/inside VTE and contract amendment |
| `008/SC-002` | Replay `key-policy`, `features-keys`, `programs`, `agents`: cat -v, vim, htop, mc, Claude Code and Codex, raw bytes, Ctrl+B prefix/double-prefix, D7 normal field. Record each backend/program individually |
| `008/SC-003` | Replay `switcher-targets` / switcher live: all 60 seeded terminals across six similar-named projects, no more than four counted non-filter keystrokes each; Escape restores original widget |
| `008/SC-004` | Replay `switcher-contract`, `switcher-lifecycle`, `key-policy`: no blocking result-build/filter IO, keyboard/pointer/empty/unavailable/race cases, zero PTY input on activation/cancel |
| `008/SC-005` | Fresh C-01–C-04 and owner observation; conditional 3–5 operator/24-terminal trial if people can participate; zero wrong-target action. Old signed answers do not carry forward |
| `009/SC-001`, `009/SC-002`, `009/SC-003` | Replay `features-keys`: actual Shift+PageUp/Down, real GTK wheel, history bottom, raw input; htop and vim mouse=a reporting/responding without accidental history entry |
| `009/SC-004` | Replay `features-unit` plus live history trace: exact targets/argv, coalescing, fresh flags, stale generation and entry/exit; no main-thread command execution |
| `009/SC-005` | Replay `features-keys`/activity: mouse-off policy, Shift+drag clipboard under child mouse reporting, timer continuity and same pane |
| `015/Opt in and restart`, `015/Thresholds and reset`, `015/Genuine text changes`, `015/Enter timing`, `015/Attach lifecycle`, `015/Keyboard and priority`, `015/Slave driver` | Replay `features-activity` exercise/restart + `features-unit`, current activity live driver. Per-terminal saved opt-in, controlled thresholds, genuine/ignored rendered changes, plain Enter bytes/timestamp, same-pane reattach, accessible labels/keyboard and intended-pane optional prompt timing. Controlled clock is not a 600-second elapsed measurement |
| `010/SC-001`, `010/SC-002`, `010/SC-003` | Replay `ownership-created` and `ownership-lifecycle`: created terminal omitted by layout, identity preserved through restart/Show here; unverified/outside session excluded from bulk close; definitive probe → persisted ownership → attach, failed write preservation and no create/kill |
| `010/SC-004` | Replay `strict-compatibility` plus current schema driver: v3 migration backup/atomic reload, older readers refusal/preservation and supported readable-copy rollback with live pane |
| `010/SC-005` | Replay `ownership-unit`: prune only confirmed ended, timeout retention, failed-save retry, duplicate/capacity rejection, stale generation discovery discard; supplement relevant real ownership path |
| `007/SC-001`, `007/SC-002`, `007/SC-003`, `007/SC-005` | Replay `manual-marks` / marked live exercise + restart: real menu mark/clear/refused save, group counts, ordered keyboard list/jump/wrap, persist/load/recover same pane, labels understandable without colour |
| `007/SC-004` | Replay `ownership-unit` + marks trace: marks/jump read no terminal text, make no tmux/process operation and send zero PTY input |
| `016/SC-001`, `016/SC-002` | Historical final `workspace` / continuity live initial + restart: viewers in correct projects with unavailable file and Save/Discard/Cancel; real tab drag, active identity/order after restart and separately saved layout order |
| `016/SC-003`, `016/SC-004` | Historical final `menus`: constrained/roomy labels/status/close, rename inactive tab/cancel; right-click unselected file and folder, all five clipboard values each, sort/selection under rename/duplicate names |
| `016/SC-005` | Current process-close unit checks, `containment_live.py`, historical lifecycle: compare direct/wrapped teardown to 1.0.0 for success/cancel/failure/timeout, adjacent processes preserved and uncertain survivors reported. Real new guard cases support but do not alone prove every older teardown comparison |
| `016/SC-006` | **Additional version-specific gap:** exact installed candidate/new rows on both displays and rollback to **1.0.0**, same private server/live panes. The new 1.2.0 rollback rehearsal satisfies the active goal's rollback target but does not establish this retained row's 1.0.0 scenario |
| `008/SC-006` | Overview live / historical new-features replay: six projects/at least 24 terminals, duplicate labels/states, keyboard + pointer, unavailable row, live status while focused, Escape/grid/outside recovery, same identities and zero foreground input |
| `009/SC-006` | History-find live / historical new-features replay: punctuation literal, detached output, next/previous/no match/live, selection protection/stale pane, unchanged raw PTY input/geometry/recency |
| `BL-A3/Type-ahead` | Navigator search live / historical viewer-navigation replay: actual key-driven project selection/type-ahead contract, not just string-matching unit tests |
| `BL-D3/Viewer navigation`, `BL-D12/Viewer wrap` | Viewer navigation live `--with-wrap`: find next/previous, go-to-line, readout and wrap without unintended edit; actual display input and visible results |
| `BL-P2/Startup restore` | Config recovery live / historical new-features replay: restore usable startup state and preserve original/candidate backup evidence on recovery paths |

### Comprehension: four IDs and linked owner acceptance

| Required ID | New on-screen observation and owner sign-off |
| --- | --- |
| `C-01` | Uncoached person explains and demonstrates arrow-highlight versus click/Enter handoff; typed input goes to the intended widget |
| `C-02` | Distinguishes Detached (live session/reattach) from Ended using status/action on screen |
| `C-03` | Reads close-all scope before confirmation; current-layout listed sessions only, outside-layout session survives |
| `C-04` | Names the + target from its project label; in group grid finds the disabled reason in the actual tooltip |

Give the running app and each question without coaching. Capture verbatim answer
before correction, on-screen demonstration, tester/date/backend/input and owner
sign-off for each. A failed row is fixed and rerun, not passed on a later build
without a fresh run. The `owner`/`pointer` replay jobs and screenshots support
these observations; scripted asserted labels are not a person's answers.

## Input fidelity, conditions and existing exceptions

The current constitution permits physical input or synthetic input delivered
through the app's actual native display path. Therefore XTEST on X11 and
verified compositor input into native Wayland can qualify. Say exactly what
ran: Xvfb/XTEST, Weston keyboard module, Sway/wtype or XTEST through nested
Sway. Do not call any synthetic event physical. A Wayland app behind a private
X11-backed compositor remains a Wayland app, but whether a particular pointer
gesture reached its GTK widget still needs recorded evidence. `GDK_BACKEND`
alone proves nothing. The older quickstart's “manual tools unavailable” note
does not establish that today's injection is forbidden or already sufficient.

Mocked PTYs, direct callback invocation, library capability, isolated widgets,
pipes and focus-field paste are supporting tests only. Screen/identity/raw-input
assertions and actual key/pointer delivery must support the particular scenario.
Do not turn a pytest pass into blanket clipboard, interactive-TUI, drag or
external-program compatibility evidence. A private raw recorder proves only
the routing interactions actually delivered to it.

External-agent conditions must stay visible. MVP B4 says “if installed and
authenticated”; 008/SC-002 explicitly names Claude Code and Codex. The owner has
deferred provider accounts/balance monitoring and made provider sign-in no
active dependency for the new feature. That does not remove these ordinary
terminal regression IDs from the retained gate. Record unavailable programs
and authentication limits as not-run/partial, do not copy credentials or start
login as part of an automatic replay, and ask the release owner to resolve the
explicit gate conflict if the cases cannot be run. No new exception is granted
by this audit. The activity driver's `--agent` option is optional; distinguish
its controlled shell/clock tests from an actual agent response when reporting.
The shipped opt-in activity/Slave driver behavior has retained release rows;
future Supervisor prompts are a different deferred workstream.

008/SC-005's 3–5 person trial is explicitly conditional on participation; the
owner's usage observation can supply trial evidence. The four comprehension
answers and zero wrong-target requirement are not conditional. Retained
`owner-signoff.json` and `publication-approval.json` under the historical final
tree approve the particular 1.2.0 candidate/merge-equivalent tree and linked
owner rows; they are not current candidate sign-off. Historical release-specific
exceptions, including the 0.2.1 D-01(b) record, do not carry forward by default.
The checklist permits only an exception already approved for this release and
represented in its gate configuration; none is encoded in this candidate's
172-row gate.

Do not invent a general application RSS/performance release threshold. The
constitution allows measured observations but has no agreed numeric whole-app
budget. TEL's independent contract does have its own supplied-fixture targets:
under 1% of one CPU average idle and at most 64 MiB telemetry-specific RSS;
report its scope and measured limits separately from a test guard's cap.

## Active telemetry/delivery checks outside the 172-row manifest

The 172 IDs are necessary, not the complete new-feature delivery decision.
The active A0–A7 checks also require the independent TEL source/payload review,
telemetry absent/disabled/offline, installed service and actual consumer,
freshness/restart/authorization/events, safe installer/retry/removal,
application upgrade/restart/1.2 rollback, bounded BACKSTAFF/diagnostics, frozen
artifacts/docs/notices/backlog/PR dispositions and owner publication decision.

The existing root-owned execution surface is:

```sh
ATERM_SYSTEMD_IMAGE=EXACT_EXISTING_IMAGE_ID \
ATERM_TELEMETRY_SOAK_SECONDS=20 \
ATERM_GUARD_EVIDENCE_DIR=/absolute/private/new-guard-evidence \
  bash tests/acceptance/telemetry_systemd_ci.sh \
  /absolute/frozen/candidate.tar /absolute/frozen/v1.2.0.tar
```

The optional measurement window is 20–300 seconds (default 20), passed through
fixture deadlines. If claiming a sustained 300-second candidate result, run
that window on the candidate and preserve its actual report. The fixture owns
and removes only its exact CID, uses no network, caps resources and runs the
heavy workload outside `init.scope`. Root must choose an already retained
compatible image; no build/pull/tag/prune is part of this audit. Frozen archives
need safe 0755/0644 source permissions as produced by the reviewed exporter;
do not chmod the owner's checkout to satisfy installer trust checks.

Retain actual service-cgroup CPU including query children, endpoint and sampled
collector RSS/max, cgroup MemoryPeak, unchanged PID/start ticks across each
window, final 48 live sessions, heartbeat/freshness and every strict zero-PTY
assertion. The atomic PTY counter prevents an empty-read fixture race; a real
nonzero value must still fail. This fixture includes installed app
`core_upgrade_live.py` and real `test_guard_live.py` checks when given the
baseline/evidence paths; it does not run the entire inherited release matrix.
Do not infer final A1 editing/navigation coverage in telemetry states solely
from a same-pane input/lifecycle rehearsal.

The optional private allocating OOM probe is not required by the assigned guard
gate and was Not run. Keep incident victim/command attribution unknown where
not proven; no host OOM reproduction or owner process inspection is authorized.
Publication, public Debian distribution and moving `stable` remain separate
owner decisions. A prepared archive or development rehearsal does not make
any of them complete.

## Actionable remaining sequence

1. Root finishes fixture repair, freezes the intended release SHA/artifacts and
   verifies bundle schema pins. Run P1 plus the separate mutation check and
   preserve complete no-skip per-display evidence and cleanup.
2. Port/materialize P2/P3 into the bounded disposable display fixture, retaining
   fresh receipt/hash/identity checks. Run every listed technical row on both
   displays, including missing-dependency/error, file/clipboard/pointer,
   teardown and 1.0.0-specific rollback scenarios. Review each assertion's scope
   before assigning its ID.
3. Resolve external-program availability without borrowing owner credentials;
   record fresh owner comprehension and the conditional trial's actual scope.
   Any impossible retained row is an explicit gate blocker pending owner and
   gate decision, not a silent waiver.
4. Rerun/collect new TEL and installed A1–A5 evidence on the frozen candidate,
   retaining measured scope and actual process/client identities. Do not promote
   the earlier cf2aebd/3cb552f rehearsal labels to final acceptance.
5. Produce one new 172-pair JSON with real artifact links, exact commit/version,
   input mechanism and covered paths; preserve fail/not-run reasons until
   resolved. Run the pure `--gate`, its workflow, and complete candidate-matching
   artifact/docs/checklist/notice/disposition checks. Only the owner can provide
   A7/publication and separate stable/distribution decisions.

This audit changes no acceptance result, requirement or exception.
