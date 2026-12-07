# Core telemetry release readiness

This is the remaining release after the owner's 7 December 2026 provider
monitoring deferral. The original provider implementation and evidence remain
preserved; provider sign-in does not gate this candidate. No release has been
published by these preparations.

## Source and distribution

- Baseline: published v1.2.0, `0c25ee9b20a51b90a9846e04091edb89e7cfd514`.
- Receiving main: `7afdd9745e10dc152cf2d77f07c33cbe4b8f68be`.
- Telemetry extraction: `b7df3c81c45d43917d320796d59bf1a5b5b96912`, integrated
  as `aa424654849c7d2df45303b754fefe2952e2b653`.
- First installed rehearsal source: `cf2aebdaee26d570fc01ecb3db227ec85dcdbfee`.
- Final release candidate: **not frozen**. Later guard, documentation or test
  changes require recording and checking the actual final source/artifact.
- Distribution under preparation: source export and desktop entry, with the
  independent optional telemetry installer. Public `.deb` and `stable` changes
  remain separate owner decisions.

## Acceptance register

| Gate | Final result | Current evidence / next action |
| --- | --- | --- |
| A0 clean independent candidate | Not run | 329 focused checks passed on extraction, one real CLI-service check excluded from that display-free run. Independent frozen-tree review found no provider dependency or app-hook blocker. Final source review still required. |
| A1 normal app with telemetry absent/disabled/offline | Not run | Installed rehearsals passed both displays. The 02df78c full unit/display suite passed; integrated scenario matrix and exact final-source repeat remain. |
| A2 actual authorized Unix telemetry and recovery | Not run | First rehearsal cf2aebd passed X11/native Wayland, actual foreign UID and exact-zero PTY gates. Repeat on final candidate. |
| A3 installer safety and preserved live identities | Not run | Archive/checksum and private installer regressions passed. Installed telemetry and live desktop-entry replacement rehearsals passed on 3cb552f. Independent review subsequently found export overwrite and manager-selection defects; fixes have focused coverage and need the final installed repeat. |
| A4 whole-app upgrade/restart/rollback | Not run | First source-export rehearsal cf2aebd passed baseline install, live upgrade, candidate save/restart, live rollback and 1.2 reload on both displays. Same pane/server/foreground identities and zero input; repeat on final candidate. |
| A5 BACKSTAFF safeguards | Not run | Integrated guard passed actual success, child-failure and deadline cases on 3cb552f. Kernel bounds, separate cgroup, descendant cleanup and surviving parent sentinel recorded; repeat on final source. No allocating OOM probe run. |
| A6 artifacts/docs/backlog/PR closeout | Not run | All 40 backlog dispositions and 45 PR records carried forward; remote heads rechecked unchanged on 7 December. Release notes and commands under review. Final artifacts/checksums and acceptance bundle pending. |
| A7 owner publication decision and verification | Not run | Prepare a concrete reviewed candidate/results before requesting this decision. No public tag, release, PR closure or stable move performed. |

The complete list of obligations is in the
[remaining delivery plan](non-provider-delivery.md). A development/component
pass does not set any final row to Pass.

The [coverage audit](core-acceptance-gap-audit.md) maps all 86 retained scenario
IDs to their requirements. Its 172 display pairs need fresh candidate evidence;
full pytest/schema/mutation runs do not stand in for integrated scenarios,
owner comprehension or real CLI checks. The retained 1.0.0 rollback condition
also remains distinct from the goal's required 1.2.0 rollback.

## Test ownership and limits

Use private config, runtime, tmux, D-Bus and displays. Heavy tests run under
bounded units in an owned disposable container, outside operator/agent panes.
The installed rehearsal reuses retained image
`sha256:450642acd06f8d24205f1c2bbba2fdfb1f4d5cd1f57c7de0f533e995b2e7d75e`;
it creates no image, pulls nothing and touches no running preview. The fixture
container is removed by exact ID on completion. It has no host profile or
owner config mounted.

The existing terminal-ownership spec map validates locally: 58 reviewed entries,
26 exclusions, no reference/coverage problems. This validates the map, not
semantic compliance of all code or the unmapped telemetry requirements.

## Evidence artifacts

Working evidence root:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/`.
The first rehearsal log is `installed-cf2aebd.log`: exit 0, exact fixture
`d55ae84024f902c547a34d8024c7e64dab212aa73352712ea937ad98935fd876` removed
and absence verified. Candidate archive SHA-256 is
`f0fcb28a5e39baaac21bd9b18f0c062b25f40d934e31eb7c856bce4024dfd315`;
baseline archive SHA-256 is
`adbbf9196408b32528da8b4714b2f7df306a2a4350518ff1f3457fb73a444e50`.
Both archives contain the corresponding exact Git source and a version marker.
Telemetry idle/48-session service CPU measured 0.2038%/0.3808% of one CPU over
separate 20.02-second windows; sampled main RSS stayed below 17 MiB. These are
bounded fixture observations, not an unlimited daily-use performance guarantee.
The upgrade worker uses actual installed-export modules with the existing
headless GTK activation method, and verifies real desktop-entry installation.
It does not by itself prove a normal launcher maps a window on a physical
desktop; keep that evidence separate from the headless entry-point smoke.
Publish only sanitized acceptance summaries with approved release artifacts.

## Later development checkpoints

- Installed source `3cb552f2c9bbdaa5afd5de718ff90010d735c104` passed the
  telemetry and whole-application 1.2.0 cycles on both displays, then actual
  bounded guard acceptance. `installed-3cb552f.log`, its structured summary and
  `guard-3cb552f/` contain the receipts. Container
  `065f672b2a1952c80c1d53051000a850a1de9dcf15bb8d917b70ecbc33aa414b`
  was removed and absence verified. Idle/48-session CPU was 0.2169%/0.3650%
  of one CPU over separate 20-second windows; sampled main RSS stayed about
  17 MiB. These remain fixture measurements on that source.
- Exact source `02df78c2cf80b033de36aabd3f9313873f641c20` passed the full
  regression controller. X11 and native Wayland each ran 1,406 unit tests with
  zero skips/failures/errors, all eight historical schema pins plus the current
  schema case, normal-entrypoint alive-only smoke, a separately mapped app,
  session reconnect, lint and all seven documented mutations with restored
  source. Three GTK/GDK deprecation warnings per backend were nonfatal.
  Evidence is `regression-02df78c/`, with 39 file hashes in
  `regression-02df78c-hashes.json`. The controller exited 0, copied evidence and
  removed exact container
  `d4454977683612ceb3222cb052cdbef4679ad210616e06713f2cdd1c6a1dd34a`;
  Docker absence was independently checked. The run had no external network
  after fixture preparation, with 1,792 MiB/448-task service limits inside a
  2 GiB/512-task disposable container and zero swap.
- Independent source review then found and closed the installer's inherited
  service-manager selection boundary. The exporter now refuses existing output,
  unsafe destination ancestry and symlink aliases; failed archives do not
  publish a checksum or replace a previous export. The archive/installer/soak
  focused suite passed 146 tests, with two archive cases repeated after the
  protected-ancestry change. These changes postdate 02df78c and therefore need
  the final exact-source regression and installed checks.

The added optional 1.0.0 installed cycle uses the pinned commit
`b6ab9d17711b4870f40b42bfc5917b231e114e01`; it is **Not run** until a receipt is
recorded. Its baseline archive is `baseline-b6ab9d17711b.tar`, SHA-256
`ad58320b1131a13d1da79eee4b20fd1606de0a7658ccc33c04a40c679027c077`.

The [BACKSTAFF report](REL-BACKSTAFF-evidence.md) retains its attribution
limits. The [GitHub installation addition](1.2.0-github-installation-note.md)
remains a concrete prepared draft, not a claim that the public page was edited.
