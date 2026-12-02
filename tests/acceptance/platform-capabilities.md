# Proposed release evidence for platform capabilities

D-08(b) awaits owner approval. The recommendation is to require a result from
the release candidate for each platform capability that the release or an
included feature decision relies on. Use the owning check below and record the
revision, platform, method and result. A failed or missing result leaves the
affected release claim open for investigation. When the result changes, review
the feature decision that depended on it. The release record already tracks
evidence by revision and display. [Acceptance procedure](README.md)

| Roadmap item | Capability to verify | Required evidence where applicable |
| --- | --- | --- |
| SEC-13 | VTE clipboard and selection behavior with terminal mouse reporting | Record the clipboard after both OSC 52 terminators. Compare plain and Shift-modified drags with child mouse reporting on, then exercise normal selection after reporting stops. Check which bytes the child receives. Use the result for history-wheel, tmux mouse mode and clipboard bridge decisions. |
| QLT-04 | A real ATerm window maps and attaches to its original sessions after a forced exit | Show a mapped window and a live client before and after killing the test GUI. The private tmux server, pane and pane PID must match, with a new client on relaunch. The startup smoke check also looks for unexpected dialogs. |
| QLT-53 | The host can register a file watch and deliver changes to an open viewer | Demonstrate watch registration and cleanup, live reload after an in-place change and after atomic replacement, and a persistent warning when the watch is unavailable. Check that the warning survives a save and clears when a watch can be registered. |

## Evidence for the 0.3.0 candidate

The candidate was `4755e73368aec71c87e14e68bfe0f3b7b3b5f112` on Ubuntu 24.04,
GTK 3.24.41, VTE 0.76.0 and tmux 3.4. X11 used Xvfb. Native Wayland used Sway
nested in Xvfb with Xwayland disabled. ATerm reported `GdkWaylandDisplay`.
Pointer and key events were injected with xdotool into the isolated display
or the outer Sway window. Clipboard reads used xclip and wl-paste. All runs
used private configuration directories, session buses, tmux servers and
clipboards.

| Check | X11 and native Wayland result |
| --- | --- |
| SEC-13 plain drag with child reporting active | The child received SGR mouse events and then Ctrl+C as `0x03`. VTE made no selection and the clipboard sentinel was preserved. |
| SEC-13 Shift+drag with child reporting active | VTE selected the test text and Ctrl+C copied it. The child received no mouse events or interrupt. |
| SEC-13 after reporting ended | Plain drag and Ctrl+C copied the selected text. The same pane remained live through the experiment. |
| SEC-13 OSC 52 | Both BEL and ST terminators preserved the clipboard sentinel. The check covered output from the pane through tmux and direct input into the mapped VTE. tmux reported `mouse off` and `set-clipboard external`. |
| QLT-04 launch and reattachment | The smoke test mapped and attached twice on each backend. Killing the first GUI preserved the original server, pane and pane PID. The second GUI attached with a new client. The candidate's [hosted launch job](https://github.com/eaisdevelopment/aterm/actions/runs/46955260088) also passed. |
| QLT-53 file watches and reload | Five focused checks on each backend passed actual inotify registration and cleanup, live in-place and replacement reloads, and the persistent warning and its recovery using a simulated quota failure. Three additional VTE and mouse guard checks passed on each display. |

The [earlier SEC-13 acceptance record](results.md#sec-13-rows--vte-under-child-mouse-reporting-and-osc-52--2026-12-01)
describes the underlying cases. The [key-policy probe](key_policy_live.py)
covers the selection paths alongside the history wheel. Run it under the
private display setup with `--wheel-programs` and the display's keyboard tool.
`tests/unit/test_vte_capabilities.py` exercises OSC 52 on a disposable
clipboard when `ATERM_CLIPBOARD_PROBE=1` is set.
[The session smoke test](session_smoke.py) captures mapped-window and
same-pane evidence. `tests/unit/test_monitor.py` and
`tests/unit/test_viewer_edit.py` cover the file-watch paths.
