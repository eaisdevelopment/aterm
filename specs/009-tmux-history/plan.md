# Plan for the terminal history route

**Delivery** — FEAT-03 follows the D-06(a) keyboard-first order. Its dependencies are D-05(2) / FEAT-01, RSH-01, STB-08, QLT-02 and SEC-13.

## Constitution check

Principle II permits bounded emulator scrollback and bounded history owned by the dedicated tmux server. The VTE attach client and foreground process retain the original PTY. Principle III forbids storing terminal content as configuration. Principle V requires observations from the integrated X11 and native Wayland input paths.

## Keyboard route

Implement the Shift+Page Up and Shift+Page Down exception in the existing key handler in `aterm/terminal.py`. Build the exact target and copy-mode command in `aterm/tmux.py`. Submit the command through the existing bounded tmux worker. The handler consumes only the approved chord with terminal focus.

A private tmux probe verified that one invocation can enter copy mode with `-e` and then send a copy-mode command. The following argument sequence is illustrative, with the semicolon passed as its own argument. The active pane selector ends with a colon.

```text
copy-mode -e -t =aterm_t_probe: ; send-keys -t =aterm_t_probe: -X page-up
```

The probe seeded 189 lines of pane history. Two page-ups moved the scroll position from 0 to 10 and 20. Two page-downs returned to 10 and then exited copy mode. Three scroll-up steps moved to position 3 and three scroll-down steps exited. The probe verified tmux behavior only. Integrated native key and pointer evidence is still required.

## Wheel route

Keep the wheel decision in `aterm/terminal.py`. Take vertical deltas from focused or pointed-at VTE widgets and coalesce adjacent wheel ticks to a short burst. Keep copy-mode controls routed to tmux history. Preserve the live widget's normal scroll event for a child with mouse reporting, including on the alternate screen.

Use off-thread pane metadata to prevent alternate-screen wheel synthesis from turning a history gesture into foreground cursor movement. Reuse the dedicated tmux executor and pane-mode metadata path where it reports the required flags. For an unresolved burst, hold its events until the current attachment has fresh metadata or the bounded request expires. Confirm the tab and pane are current before applying or forwarding them. If the decision routes into history, use one count-aware `send-keys -X` operation per burst on the same exact target.

## Integration and verification

Land the keyboard route and its D8 trace before the wheel route. The keyboard tests capture received bytes at the foreground PTY. The wheel tests first prove that the test device emits a vertical scroll event to GTK, then report the native display, the pane flags, the change in copy-mode viewport, and bytes at the foreground PTY. Reuse isolated tmux, D-Bus and display fixtures. Keep external agent runs and owner trial results separately identified.
