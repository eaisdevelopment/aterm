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
| A1 normal app with telemetry absent/disabled/offline | Not run | Installed rehearsal running; broad core regression/display acceptance remains. |
| A2 actual authorized Unix telemetry and recovery | Not run | First rehearsal cf2aebd passed X11/native Wayland, actual foreign UID and exact-zero PTY gates. Repeat on final candidate. |
| A3 installer safety and preserved live identities | Not run | Source exporter now enforces safe archive modes; real archive/checksum regression passed. Installed telemetry and live desktop-entry replacement rehearsals running. |
| A4 whole-app upgrade/restart/rollback | Not run | First source-export rehearsal cf2aebd passed baseline install, live upgrade, candidate save/restart, live rollback and 1.2 reload on both displays. Same pane/server/foreground identities and zero input; repeat on final candidate. |
| A5 BACKSTAFF safeguards | Not run | Bounded runner and allowlisted incident-evidence implementation in a separate worktree; fake-manager tests underway. Real isolated manager placement still required. |
| A6 artifacts/docs/backlog/PR closeout | Not run | All 40 backlog dispositions and 45 PR records carried forward; remote heads rechecked unchanged on 7 December. Release notes and commands under review. Final artifacts/checksums and acceptance bundle pending. |
| A7 owner publication decision and verification | Not run | Prepare a concrete reviewed candidate/results before requesting this decision. No public tag, release, PR closure or stable move performed. |

The complete list of obligations is in the
[remaining delivery plan](non-provider-delivery.md). A development/component
pass does not set any final row to Pass.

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

The [BACKSTAFF report](REL-BACKSTAFF-evidence.md) retains its attribution
limits. The [GitHub installation addition](1.2.0-github-installation-note.md)
remains a concrete prepared draft, not a claim that the public page was edited.
