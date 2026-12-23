#!/usr/bin/env bash
# Run the GUI probe and test suite against a private native Wayland compositor.
set -euo pipefail

run=$(mktemp -d)
weston_pid=
cleanup() {
    if [[ -n "$weston_pid" ]]; then
        kill "$weston_pid" 2>/dev/null || true
        wait "$weston_pid" 2>/dev/null || true
    fi
    rm -rf -- "$run"
}
trap cleanup EXIT

unset DISPLAY WAYLAND_SOCKET SWAYSOCK TMUX TMUX_PANE ATERM_TEST_ISOLATED
export XDG_RUNTIME_DIR="$run/runtime" XDG_CONFIG_HOME="$run/config" TMUX_TMPDIR="$run/tmux"
export WAYLAND_DISPLAY=aterm-wayland GDK_BACKEND=wayland XDG_SESSION_TYPE=wayland
export PYTHONPATH="$PWD" GIO_USE_VFS=local GTK_USE_PORTAL=0 GSETTINGS_BACKEND=memory
export NO_AT_BRIDGE=1 GTK_A11Y=none G_DEBUG=fatal-criticals
export ATERM_CLIPBOARD_PROBE=1 ATERM_TEST_CLIPBOARD_KEYS=wayland
export ATERM_WESTON_KEY_FIFO="$XDG_RUNTIME_DIR/keyboard"
export ATERM_WESTON_POINTER_FIFO="$XDG_RUNTIME_DIR/pointer"
mkdir -m 700 "$XDG_RUNTIME_DIR" "$XDG_CONFIG_HOME" "$TMUX_TMPDIR"
mkfifo -m 600 "$ATERM_WESTON_KEY_FIFO"
mkfifo -m 600 "$ATERM_WESTON_POINTER_FIFO"

cc -std=c11 -Wall -Wextra -Werror -fPIC -shared \
    tests/acceptance/weston_keyboard.c -o "$run/keyboard.so" \
    $(pkg-config --cflags --libs libweston-13 wayland-server)
weston --backend=headless --renderer=pixman --shell=kiosk --no-config --idle-time=0 \
    --width=1600 --height=1000 --socket="$WAYLAND_DISPLAY" \
    --modules="$run/keyboard.so" --log="$run/weston.log" &
weston_pid=$!
for ((attempt=0; attempt<100; attempt++)); do
    [[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]] && break
    kill -0 "$weston_pid" 2>/dev/null || break
    sleep 0.05
done
if [[ ! -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]]; then
    cat "$run/weston.log"
    exit 1
fi

bus=(dbus-run-session --config-file=tests/acceptance/isolated-session.conf --)
"${bus[@]}" python3 tests/acceptance/window_probe.py
python3 tests/acceptance/schema_compatibility.py
"${bus[@]}" python3 -m pytest -q --basetemp="$run/pytest" --junitxml="$run/pytest.xml"

python3 - "$run/pytest.xml" <<'PY'
import sys
import xml.etree.ElementTree as ET

report = ET.parse(sys.argv[1])
if report.findall(".//skipped"):
    raise SystemExit("The native Wayland run must exercise the full display suite.")

name = "test_clipboard_shortcuts_with_a_real_vte_and_tmux_pane"
required = {f"{name}[tmux-mouse-off]", f"{name}[tmux-mouse-on]"}
observed = {case.get("name") for case in report.findall(".//testcase")}
if not required <= observed:
    raise SystemExit("The live clipboard test must run with tmux mouse both off and on.")
PY
