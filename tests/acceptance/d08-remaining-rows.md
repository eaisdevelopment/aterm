# Proposed D-08 acceptance rows

QLT-09 proposes four additions to §10 of the
[ATerm MVP Specification](../../docs/specification/ATerm_MVP_Specification.md#10-acceptance-tests).
The four [operator comprehension checks](comprehension.md) already apply to
releases. These additional rows each need an owner decision before the
specification and release verifier can adopt them. The separate D-08(b)
proposal about platform-capability checks remains open.

## Decisions for the owner

| Proposed ID | Test | Pass condition | Recommended first release |
| --- | --- | --- | --- |
| G-01 | Work in at least ten terminals across four projects. While they continue producing output, return to every terminal and send a distinct test input. | Each pane still displays its own output and only the intended pane receives the input. Pane and process identities stay the same. Record external-agent coverage separately under B4. | Add for 0.3.0. The current candidate already demonstrated this with twelve interactive fixtures on both displays. |
| G-02 | Load a layout that omits live terminals. Exercise both the save-first and plain-load choices, then return to every omitted terminal. | The warning identifies the omitted terminals. Both choices preserve the processes and let the operator reach the same panes again from within ATerm. | Add from 0.4.0 with [spec 010](../../specs/010-terminal-ownership/spec.md). The 0.3.0 candidate demonstrated recovery after save-first. Plain load left six panes alive with no saved layout through which to return. |
| G-03 | Start with the keyboard in a live terminal. Using the approved keyboard route, switch to a different project and terminal, type in it, then switch back. | Focus and input reach each intended terminal. The previous terminals and processes stay live. Keys reserved for terminal programs still reach those programs. | Adopt when the approved keyboard route ships. [D-05(1)](https://github.com/eaisdevelopment/aterm/pull/77) is the separate switcher decision. |
| G-04 | With Orca enabled, navigate the project list and terminal controls. Identify the current project, the launch target and the distinction between a live detached session and an ended one. | Orca announces the relevant names and states, and the operator can reach the appropriate action with the keyboard. Record the Orca version, backend and utterances. | Add from 0.4.0 with [UX-16](https://github.com/eaisdevelopment/aterm/pull/104). Rehearse on both backends before sign-off. |

## Rehearsal on the 0.3.0 candidate

The ATerm revision was `4755e73368aec71c87e14e68bfe0f3b7b3b5f112`. Runs used
isolated X11 in Xvfb and native Wayland in Sway, with private D-Bus, XDG
directories and tmux. In the Wayland run Sway ran inside Xvfb, and GTK used
its Wayland backend. The keyboard injector was xdotool, directed at the
isolated X server or the nested compositor.

- **G-01 workload.** Twelve interactive terminal fixtures across four
  projects streamed output on both visits. The 24 distinct test keys reached
  only their intended panes. All twelve tmux creation times,
  pane IDs and pane PIDs matched before and after the run on both displays.
  External agents were recorded as `not-run` in this rehearsal.
- **G-02 save first.** The load dialog named all six terminals it would hide.
  Saving the complete layout and loading the reduced one left all twelve
  processes alive. Loading the complete layout restored all twelve original
  panes on each display.
- **G-02 plain load.** The same six omitted panes and their PIDs survived.
  The current and only saved layout had no associations for those panes, and
  the candidate had no Recover Terminals action. Full in-app reachability
  failed on both displays.
- **G-03 keyboard.** Tab, Ctrl+Tab and Ctrl+Shift+Tab left focus in the VTE on
  both displays. The probe explicitly focused the project list for the
  remaining steps. Down kept focus in the list, Enter moved it to the target
  VTE, and only the target pane received the test key. That verifies the
  navigator portion. Switching from an already-focused terminal remained
  unverified on this revision.

## Orca observations

Orca 46.1 sent speech to private Speech Dispatcher and eSpeak NG instances.
Speech was captured from Orca's log. The test used ALSA's null device and
did not evaluate speaker playback.

On X11, Orca spoke the current project, the launch target and the
Reattach button. The operator key sequence detached the live pane, and
activating Reattach with Return restored the original pane. In the ended
project, Orca spoke “1 Ended” in the window title and “Harbor Terminal page
tab” when focus reached the notebook. The notebook utterance did not
identify that tab as ended.

With an outer Xvfb display available for its keyboard integration, Orca
also started alongside the native Wayland ATerm window. It spoke the
project-specific launch buttons and the Reattach button. Return restored
the same detached pane. The ended notebook utterance was
“Harbor Terminal page tab.” A Wayland-only rehearsal on nested Sway
stalled during Orca startup before speech. This records speech from the
mixed test setup. Full G-04 acceptance, including a supported Wayland
operator session, remains open.

## Reproduce the daily-loop rehearsal

Use a fresh private display and the
[acceptance isolation procedure](README.md). Set `XDG_CONFIG_HOME`,
`TMUX_TMPDIR` and `XDG_RUNTIME_DIR` to separate subdirectories of the fresh
private run directory. Run on a private D-Bus session. Set `GDK_BACKEND`
to the backend under test and supply its keyboard tool. Native Wayland must
use a compositor whose socket is in the private runtime directory.

```sh
PYTHONPATH="$PWD" /usr/bin/python3 tests/acceptance/daily_loop_live.py "$run_root" --keys xdotool
```

Use `--without-saving` in a second fresh run for the plain-load case.
The probe activates real GTK layout menu items and submits the dialogs
through GTK. It uses the display's keyboard injector for the focus and
terminal-input checks. A failed proposed row is recorded in the JSON
output. The exit status indicates whether the probe finished.
