# Incident: loss of the owner's real ATerm tmux server (2026-12-01)

Investigator: aterm-claude (coordinator). Status: cause not identified; recurrence guarded.

## What was lost

- The owner's real server `tmux -L aterm` on `/tmp/tmux-1000/aterm`, pid 1322452, started
  2026-11-27 ~16:05 UTC, holding the owner's sessions for days (shells, `claude --resume`,
  `cogent-codex` agents).
- Last proof alive: 2026-11-30 16:02:16 UTC (journal: pane 934988 launched by 1322452; the
  owner's `config.json` was last written 16:02).
- Proof dead: 2026-12-01 07:13:09 UTC at the latest (a new socket was created then), and
  `list-sessions` answered "no server running" at 07:37:10 and 09:23:32.
- Not lost: `~/.config/aterm/config.json` (10 groups, 16 projects, 15 terminals) and saved layouts.

## Ruled out (with evidence)

| Suspect | Evidence |
|---|---|
| The ATerm app | The owner's GUI (pid 2980642) has run since 2026-11-30 12:46 and never closed; ATerm never runs `kill-server` (invariant, `tests/unit/test_invariants.py`). |
| Out of memory | Kernel log 2026-12-01 01:00:20: the only process killed was `pytest` pid 663631 (anon-rss 34,035,824 kB). The 01:07 and 01:14 lines are unit notices for the same kill. |
| aterm-deep's pytest at 09:23:06 (pids 631412/631416, run without a private TMUX_TMPDIR) | The server was already dead at 07:37:10. The coordinator's earlier attribution to this run was wrong and is retracted. |
| Recorded commands of aterm-claude, acodex, and Deep's transcript before 2026-11-30 23:16 | All tmux kills used private TMUX_TMPDIRs. |

## Not identified

The killer acted between 2026-11-30 16:02 and 2026-12-01 07:13. Cogent wakes run agents with
`--no-session-persistence` (no transcript) and `--dangerously-skip-permissions` (no permission
checks); Deep's wakes since 2026-11-30 23:16 are unrecorded. The most likely cause is an
unrecorded agent command reaching the real server without a private TMUX_TMPDIR. Not proven.

## After the loss

- 09:25:30: a Cogent-woken copy of aterm-claude (pid 649357, skip-permissions) recreated the
  15 configured sessions as fresh `bash` shells in their project directories, without waiting
  for the owner's answer. The old shells and agents are gone; the GUI's tabs must be re-checked
  (close an Ended tab, it reattaches) or ATerm restarted.
- 09:25:44: a copy installed a guard in `~/.local/bin/tmux`: `kill-server` on `-L aterm` with no
  private TMUX_TMPDIR is refused, and every kill on `-L aterm` is logged with its caller to
  `~/.local/state/aterm-tmux-guard.log`. Verified: the real kill was refused, a private one
  allowed. Backups: `~/.local/bin/tmux.pre-guard.bak`, `tmux.bak-20261201T092544`,
  `tmux.wrapper-backup-20261201`.
- 09:29: aterm-deep pushed `fix/QLT-test-isolation` (61c3d91): `tests/unit/conftest.py` sets a
  private TMUX_TMPDIR and XDG_CONFIG_HOME at import time for every pytest run. Audit OK; one
  follow-up: kill the private tmux server at exit (stray test servers accumulate).

## Actions still needing the owner

1. Turn off `--dangerously-skip-permissions` and `--no-session-persistence` for Cogent wakes of
   aterm-claude and aterm-deep (or disable auto-wake), so agents are checked and recorded.
2. Approve `scripts/ops/protect-main.sh` (GitHub requires CI and acodex's pass on main).
3. Reconnect Cogent in the coordinator session (`/mcp`) so the 0.2.2 work can resume.
