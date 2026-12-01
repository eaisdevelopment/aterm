# RSH-01 terminal wheel and image paste

**Run date:** 2026-11-30 (UTC). **ATerm:** `e9cc9c7` (0.2.1 release branch).
**Agents:** Claude Code 2.1.333 and Codex CLI 0.172.0. **tmux:** 3.4.

The real GTK app attached to both panes on a private tmux `aterm` server with
`mouse off` and a separate `XDG_CONFIG_HOME` for each display. Input logs
captured what reached each agent's stdin.

## Wheel over agent output and menus

| Display | Agent and context | `alternate_on` | `mouse_any_flag` | Observed input |
|---|---|---:|---:|---|
| X11 (Xvfb) | Codex trust menu | 1 | 0 | Up/Down keys. Wheel-down moved the highlighted selection. |
| X11 (Xvfb) | Codex output | 1 | 0 | Up/Down keys. |
| X11 (Xvfb) | Claude Code trust menu | 0 | 0 | Up/Down keys. |
| X11 (Xvfb) | Claude Code output | 1 | 1 | SGR mouse wheel reports, with button codes 64 up and 65 down. |
| Native Wayland (nested GNOME) | Codex output and model menu | 1 | 0 | Inconclusive. The input setup failed the GTK scroll control. |
| Native Wayland (nested GNOME) | Claude Code output and model menu | 1 | 1 | Inconclusive for the same reason. |

On X11, three injected wheel clicks in either direction produced twelve copies
of `1b 5b 41` (Up) or `1b 5b 42` (Down) in each arrow-key case. Direct
Up/Down key injections produced the same sequences. The X11 result meets the
**P1 criterion for spec 009**. The Wayland GTK control received pointer
motion but no scroll events from the tested injection methods.

### Commands used

Set `TMUX_TMPDIR` and `XDG_CONFIG_HOME` to separate temporary directories
before launching ATerm. Configure two terminal tabs and start their matching
named sessions in the private server. The commands below use `$name` for the
session under test and `$probe_dir` for the temporary output directory.

```bash
tmux -L aterm set-option -g mouse off
# Run each script command in its respective tmux pane.
script -qef -I "$probe_dir/claude.input" -O "$probe_dir/claude.output" \
  -c 'claude --safe-mode --strict-mcp-config'
script -qef -I "$probe_dir/codex.input" -O "$probe_dir/codex.output" \
  -c 'codex -a on-request -s read-only'

# Launch the X11 app from the ATerm checkout.
xvfb-run -a -s '-screen 0 1600x1000x24' dbus-run-session -- \
  env -u WAYLAND_DISPLAY GDK_BACKEND=x11 /usr/bin/python3 -m aterm

tmux -L aterm display -p -t "=${name}:" '#{alternate_on} #{mouse_any_flag}'
# With the terminal focused, move the pointer over the output or menu first.
xdotool click --repeat 3 --delay 120 4
xdotool click --repeat 3 --delay 120 5
xdotool key --clearmodifiers Down Up
tmux -L aterm capture-pane -p -t "=${name}:"
```

For the native Wayland app, the nested compositor ran inside Xvfb. GTK reported
`GdkWaylandDisplay` for the client launched with these settings. The nested
wheel probe tried both X11 buttons 4 and 5 and Mutter's
`NotifyPointerAxisDiscrete` on the compositor's private session bus.

```bash
# Use a private XDG_RUNTIME_DIR for the nested compositor and its clients.
gnome-shell --nested --wayland --wayland-display=rsh01-wayland
GDK_BACKEND=wayland WAYLAND_DISPLAY=rsh01-wayland /usr/bin/python3 -m aterm
```

## Ctrl+Shift+V with an image clipboard

| Display | Bytes at Claude Code stdin | Claude Code prompt |
|---|---|---|
| X11 (Xvfb) | `16` (preceded by an SGR pointer-motion report) | `[Image #1]` |
| Native Wayland (nested GNOME) | `16` | `[Image #1]` |

A 32 × 32 PNG was the clipboard payload. The clipboard bytes matched the
fixture on both displays. Direct injection of `0x16` added a second image in
each pane as a positive control. Both displays passed the image-paste check.
These results support dropping the proposed image-paste work in BL-D5.

```bash
# X11 clipboard
xclip -selection clipboard -t image/png -i "$probe_dir/image.png"
xclip -selection clipboard -t image/png -o | cmp "$probe_dir/image.png"

# Wayland clipboard, on the nested compositor's socket
wl-copy --type image/png < "$probe_dir/image.png"
wl-paste --type image/png | cmp "$probe_dir/image.png"

# Focus the Claude Code terminal. For the nested Wayland run, send the key
# through its X11 host window.
xdotool key --clearmodifiers ctrl+shift+v
tmux -L aterm capture-pane -p -t "=${name}:"
tmux -L aterm send-keys -t "=${name}:" -H 16
```
