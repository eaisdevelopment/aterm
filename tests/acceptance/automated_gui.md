# Automated GUI acceptance for clipboard, resize, and session loss

This runbook reproduces the D1–D7, B5, C6, and C7 rows recorded in `results.md`. It runs
the unmodified application on an isolated Xvfb display and drives it with `xdotool`; `xclip`
acts as a separate external clipboard client. It is **not** a substitute for physical
keyboard/mouse testing on Wayland.

## Prerequisites

```sh
sudo apt install -y xvfb xdotool xclip x11-utils scrot
```

## Isolation

```sh
export BASE=/tmp/aterm-gui-accept
rm -rf "$BASE"; mkdir -p "$BASE/config/aterm" "$BASE/tmux" "$BASE/project"
export XDG_CONFIG_HOME="$BASE/config"
export TMUX_TMPDIR="$BASE/tmux"
```

Seed one group, one project, one terminal. The session name **must** be `aterm_<terminal id>`:

```sh
cat > "$BASE/config/aterm/config.json" <<JSON
{
  "groups": [{
    "id": "g_acc", "name": "Acceptance",
    "projects": [{
      "id": "p_acc", "name": "Scratch", "path": "$BASE/project",
      "terminals": [{"id": "t_acc1", "name": "Terminal 1",
                     "session_name": "aterm_t_acc1"}]
    }]
  }]
}
JSON
tmux -L aterm -f /dev/null new-session -d -s aterm_t_acc1 -c "$BASE/project"
```

## Display and launch

```sh
Xvfb :99 -screen 0 1600x1000x24 -nolisten tcp &
echo $! > "$BASE/xvfb.pid"
export DISPLAY=:99 GDK_BACKEND=x11
export NO_AT_BRIDGE=1 GTK_A11Y=none GSETTINGS_BACKEND=memory
PYTHONPATH="$PWD" python3 tests/acceptance/gui_launcher.py &
echo $! > "$BASE/launcher.pid"
```

`gui_launcher.py` explains why it bypasses `GApplication.run()` on this stack. The app code is
unchanged.

Find the window and open the project:

```sh
WIN=$(xdotool search --name '^ATerm$' | head -1)
xdotool windowfocus "$WIN"
xdotool mousemove 14 47 click 1     # expand group
xdotool mousemove 70 69 click 1     # select project; attaches the terminal
```

These coordinates assume the 1000×700 default window and the default GTK theme. Re-check them
from a screenshot (`scrot -o shot.png`) if the theme or font changes.

## D1–D7 assertions

Helper shell functions used below:

```sh
type_cmd() { xdotool type --delay 15 -- "$1"; xdotool key Return; sleep 0.8; }
set_clip() { printf '%s' "$1" | xclip -selection clipboard -i & sleep 0.3; }
```

- **D1** Set the clipboard to `printf D1_PASTED > $BASE/d1.txt`; press Ctrl+V; verify the file
  does **not** exist before Return; press Return; verify it contains `D1_PASTED`.
- **D2** Run `clear`, then `echo COPY_ME_123`; triple-click the output line
  (`y≈101`); press Ctrl+C; `xclip -o` must contain `COPY_ME_123`; then run another command to
  prove the shell was not interrupted.
- **D3** Click empty terminal space to clear the selection; run `cat`; press Ctrl+C; run a
  command and verify it executes.
- **D4** Select output, right-click inside the terminal, use the **Copy** item, and read the
  clipboard. Set a command on the clipboard, right-click again, use **Paste**, press Return,
  and verify its side effect. Screenshots: `evidence/d4-context-menu.png`,
  `evidence/d4-paste-menu.png`.
- **D5** Paste `printf 'héllo ✓' > $BASE/d5a.txt` and verify the exact UTF-8 text. Paste two
  lines ending in a newline: bash's bracketed paste inserts them literally; press Return and
  verify both commands ran. Screenshot: `evidence/d5-multiline-bracketed.png`.
- **D6** Put a file containing a command in the project, restart to refresh the tree, open it
  with a double-click, click the text, Ctrl+A, Ctrl+C, switch to the terminal tab, Ctrl+V,
  Return. Verify the command's side effect. Screenshot: `evidence/d6-viewer.png`.
- **D7** Click **Add Group**, Ctrl+A then Ctrl+V in the entry with `PastedGroupé✓` on the
  clipboard, click **OK**, and verify the name in `config.json`. Screenshot:
  `evidence/d7-entry-paste.png`.

## B5 resize

```sh
type_cmd "stty size > $BASE/before.txt"
xdotool windowsize "$WIN" 1500 950; sleep 1
type_cmd "stty size > $BASE/after.txt"
```

The two lines must differ (observed 35×98 → 50×160). For a real TUI, run `top`, resize the
window, and confirm the redraw fills the new geometry (`evidence/b5-top-resized.png`).

## C6/C7 session and server loss

```sh
tmux -L aterm kill-session -t =aterm_t_acc1
```

The tab must show “Session ended. It was not recovered.” Close the app, relaunch, open the
project, and confirm the ended tab with **Reattach**. Press Reattach with no server; it must stay
ended, create no session, and leave `config.json` unchanged. Screenshots:
`evidence/c6-ended.png`, `evidence/c7-reopen-ended.png`, `evidence/c7-reattach-absent.png`.

## Cleanup

```sh
tmux -L aterm kill-server          # the isolated server only
kill "$(cat "$BASE/launcher.pid")" 2>/dev/null || true
kill "$(cat "$BASE/xvfb.pid")" 2>/dev/null || true
```

## Limits

- X11/Xvfb with XTEST-injected input, not a physical keyboard on Wayland.
- Coordinates are layout-dependent; verify with a screenshot after a theme change.
- The launcher workaround exists only because `GApplication.run()` stalls on this headless
  stack; the production entry point is `python3 -m aterm`.
