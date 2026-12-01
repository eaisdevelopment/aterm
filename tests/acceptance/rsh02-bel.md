# RSH-02 terminal bell observations

Tested on 2026-12-01 at ATerm `97aa2b2` with GTK 3.24.41, VTE 0.76.0 and
tmux 3.4. ATerm used its X11 backend under Xvfb with Xfwm. The run used a
private ATerm profile and tmux server. On that server, `focus-events` was
`off`, `bell-action` was `any`, and `visual-bell` was `off`.

## Agent output

Claude Code 2.1.333 ran in safe mode with the Bash tool and manual approval.
Codex CLI 0.172.0 ran in inline mode with a read-only sandbox and on-request
approval. Both used fresh settings and empty temporary projects. Each agent
ran inside an attached ATerm terminal. `script -qef -O` captured the
agent's output before tmux rendered it. Every `0x07` was classified as a
standalone BEL or an OSC string terminator.

| State | Claude Code standalone BELs | Codex standalone BELs |
|---|---:|---:|
| Startup through the initial input prompt | 0 | 0 |
| Idle at the input prompt for six seconds | 0 | 0 |
| Exact reply completed with ATerm focused | 0 | 0 |
| Exact reply completed with another X11 window focused | 0 | 0 |
| Shell approval prompt held open with another X11 window focused | 0 | 0 |

Each completion and approval capture continued for seven seconds after the
UI showed the result or prompt. Claude showed “Do you want to proceed?” for
a Bash write to a disposable file. Codex showed “Would you like to run the
following command?” for a request to create a disposable file. Both prompts
were cancelled and neither file was created.

Claude's transcript contained six `0x07` bytes, all OSC terminators (OSC 0,
8 or 7501). Codex's transcript contained 128, all OSC 0 title terminators.
VTE emitted no `bell` signal for either agent during these observations.

## Opt-in notifications with another window focused

The same CLI versions ran on X11 with separate scratch profiles, real ATerm
tabs, and another X11 window focused. The server used `focus-events off`,
as in the initial run. `script -I/-O` captured input and output, and the
mapped VTE's `bell` signal was counted separately.

| Agent and settings | Standalone BEL after reply | VTE `bell` |
|---|---:|---:|
| Claude Code 2.1.333, `"preferredNotifChannel": "terminal_bell"` in `settings.json` | Unverified. `/config` showed **Local notifications — Terminal bell**, but the weekly usage limit stopped the request before a reply. | Unverified |
| Codex CLI 0.172.0, `tui.notifications = true`, `tui.notification_method = "bel"`, `tui.notification_condition = "unfocused"` | 0. The input capture contained no focus-out report. | 0 |
| Codex CLI 0.172.0, the same settings with `tui.notification_condition = "always"` | 1. There were also 32 OSC 0 terminators in the measured output interval. | 1, while ATerm was inactive |

The two Codex trials completed the requested reply and recorded the next ten
seconds. The documented Claude completion notification can take about 60
seconds of idle time. The original seven-second Claude observations apply to
their measured intervals. [Claude notification setting](https://code.claude.com/docs/en/settings-reference#preferrednotifchannel) ·
[Claude notification timing](https://code.claude.com/docs/en/hooks#notification) ·
[Codex configuration reference](https://developers.openai.com/codex/config-reference)

## Known BEL through an ATerm terminal

A shell in a third attached pane ran `printf '\aRSH02_CONTROL\n'`. A
calibrated XKB listener recorded non-event-only `XkbBellNotify` events
associated with the ATerm window. VTE's `audible-bell` property was enabled.

| Shell pane and window state | VTE `bell` signals | X11 audible bell requests | Urgency or visible label change |
|---|---:|---:|---|
| Pane visible, ATerm focused | 1 | 1 | None |
| Pane visible, another window focused | 1 | 1 | None |
| Pane hidden, another ATerm project visible | 1 | 1 | None |

GTK's urgency hint stayed false. X11 reported neither a WM urgency flag nor
`_NET_WM_STATE_DEMANDS_ATTENTION`. ATerm's title and tab labels stayed the
same. The X11 audible bell request was measured under Xvfb. Physical sound was
unverified.

## Known BEL on native Wayland

The same ATerm code and VTE build ran on headless Sway 1.9 with Xwayland
disabled and `DISPLAY` unset. GTK reported `GdkWaylandDisplay`. Both commands
ran in a real attached shell with the VTE widget mapped. `tmux pipe-pane`
captured the shell's output bytes.

| Shell output | Standalone BEL bytes | VTE `bell` signals |
|---|---:|---:|
| Text marker only | 0 | 0 |
| `printf '\aRSH02_CONTROL\n'` | 1 | 1 |

GTK's urgency hint stayed false, and the window title and tab label stayed the
same. VTE had `audible-bell` enabled. The control measured VTE's signal, and
physical sound was unverified. The Claude Code and Codex measurements above
were on X11.

## BELs by origin in a replayed hour

On 2026-12-01, four real tmux panes stayed attached to ATerm on X11 while an
unrelated project stayed selected. The four VTE widgets remained unmapped.
The workload was six scripted ten-minute work blocks, replayed back-to-back
with `tmux send-keys` in 59 seconds of wall time. The counts below are per
replayed workload hour.
They depend on the chosen mix of actions and do not estimate an observed
human work rate.

Bash 5.2.21 ran without startup files, with `INPUTRC=/dev/null`. less 590
ran with the default options. Vim 9.1 ran with
`-Nu NONE -i NONE -n -N`. Each origin had a raw `tmux pipe-pane` capture and
a separate VTE `bell` counter. The replay gave Vim's escape-key timeout time to
finish between actions.

| Origin | Actions in the replayed hour | Standalone BELs per replayed hour | VTE signals |
|---|---|---:|---:|
| Bash Readline | 6 matching completions and 8 no-match Tab attempts | 8 | 8 |
| less | 6 sequences of `g`, `j`, and `G`, then 8 Space presses at EOF | 8 | 8 |
| Vim | 6 insert–undo cycles and 10 extra Esc presses in Normal mode | 10 | 10 |
| Failing commands | 6 `false` runs, 3 reads of a missing file and 3 unknown commands. All returned nonzero. | 0 | 0 |

less rang once when `g` was pressed at the beginning of the file and seven
times on Space at EOF. Each Readline miss and each extra Normal-mode Esc
rang once.
No replayed action produced a BEL used as an OSC terminator.

## tmux 3.4 bell flag across attach

A separate private server ran with `monitor-bell on` and `bell-action any`.
With zero clients attached, the pane emitted a known BEL. The probe read
`#{window_bell_flag}` before and after a real PTY client attached.
`#{session_attached}` confirmed the attach.

| Window relationship | Before detached BEL | After detached BEL | After attach | After selecting the bell window |
|---|---:|---:|---:|---:|
| Only window, already current | 0 | 1 | 0 | Already current |
| Bell in another window, attach to the current window | 0 | 1 | 1 | 0 |
| Bell in another window, attach directly to that window | 0 | 1 | 0 | Already selected by attach |

Read the flag before attaching if a design relies on seeing pending bells in
the window the client will enter.

## D-04 decision

D-04 can go to the owner now, with each source decided separately.

- **Bell badges and jump-to-next.** A literal **Bell** source is technically
  viable with opt-in Codex notifications under the measured setup. The owner
  can decide whether that use is worth the ordinary terminal bell noise.
  Claude completion with its bell setting still needs verification.
- **Manual Marked flag.** The owner can choose this independently. If
  approved, decide whether viewing clears it or it stays until explicitly
  cleared.
- **Desktop alerts.** Keep this as a later decision if the Bell source ships.
- **Unseen-output activity marker.** Keep it excluded. These observations
  provide no basis for inferring agent state from terminal output.
