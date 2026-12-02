# Agent activity dashboard acceptance

The acceptance contract is [spec 015](spec.md). The [delivery tasks](tasks.md)
assign observation probes to Deep, independent testing to Claude, and
integration and sign-off preparation to Codex.

## Integrated scenarios

The trace runs the real ATerm GTK application against an isolated tmux server
and XDG configuration, on a private D-Bus session. It uses XTEST on Xvfb for
X11. For native Wayland it uses XTEST on the private outer X server, through
nested Sway to the Wayland ATerm window. The trace records PTY input and
selection outcomes alongside the dashboard states.

| Spec row | Evidence checked |
| --- | --- |
| Opt in and restart | Monitoring is saved per terminal. The regular shell is absent from the dashboard. Restart begins a fresh observation and retains the original tmux pane identity and PID. |
| Thresholds and reset | The controlled clock checks 59.9, 60, 299.9, 300, 599.9 and 600 seconds. The project badge follows the highest-priority row. New text returns a red row to blue. |
| Genuine text changes | A never-opened project reports updates in the background. New lines, appended repeats and in-place alternate-screen changes count. Style changes, cursor motion, resize, project switches and native tmux history navigation preserve the clock. |
| Enter timing | Native plain Enter produces one carriage return in the pane and one timestamp. Modified Enter, disabled input and a multiline paste preserve the last Enter time. Output in the other monitored pane leaves its Enter field empty. |
| Attach lifecycle | Detached and ended terminals are neutral. Reattach establishes a fresh observation on the same pane ID and PID. |
| Keyboard and priority | The dashboard shows status text with colour and distinguishes duplicate projects by group. The keyboard opens the red row, gives focus to its terminal and leaves that pane's input unchanged. The GTK checks cover selection after a re-sort and the project badge's accessible description. |

The [live trace](../../tests/acceptance/activity_dashboard_live.py) emits one
JSON record per assertion. The [live tmux regression](../../tests/unit/test_live_activity.py)
covers text classification and attachment lifecycle in the pytest suite.

The trace also covers the opt-in **Slave driver** follow-up. It checks that
monitoring is required, that the prompt and Enter reach only the intended pane
after 600 seconds, and that the current focus and operator Enter timestamp stay
the same. It exercises ordinary and bracketed paste, tmux history mode, and
rearming the prompt after new text. Turning monitoring off clears the preference.

## Supporting evidence

- Deep's VTE probe at `7725616` demonstrated absolute text range reads from a
  real TerminalTab. The pane-mode probe at `49b0784` showed that native tmux
  history navigation changes displayed text with no new producer output and
  that tmux exposes read-only mode metadata.
- Claude's acceptance fixtures and matrix are committed at `3bf3363`. The
  independent run on `a70e048` passed 46 checks on X11 and 53 on nested native
  Wayland, including restart on each display. The Wayland count includes
  seven explicit compositor focus checks.
- The integrated trace also observed a real Claude Code 2.1.334 response on
  each display. The test used one prompt, disabled tool access and session
  persistence, and checked the expected text and the dashboard's update.
- The loader from the published `v0.2.2` tag rejected the version 3 config
  and loaded the byte-identical `config.json.pre-v3` copy after two writes.
  This verified the rollback route documented in the README.

Candidate CI status and the exact revision used for sign-off are recorded on
[PR #62](https://github.com/eaisdevelopment/aterm/pull/62).
