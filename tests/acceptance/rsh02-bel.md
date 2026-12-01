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
