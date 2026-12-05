#!/usr/bin/env bash
# KT03: render, install, start, stop and verify the isolated monitoring runtime.
# Render-only by default. --apply is the only path that touches the user manager.
set -euo pipefail

ROOT="${ATERM_MONITOR_ROOT:-$HOME/.local/lib/aterm-monitor}"
APPLY=0; STOP=0; UNINSTALL=0; VERIFY=0; FORCE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --root) ROOT="$2"; shift 2 ;;
    --apply) APPLY=1; shift ;;
    --stop) STOP=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --verify) VERIFY=1; shift ;;
    --force) FORCE=1; shift ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

[ "$(id -u)" -eq 0 ] && { echo "refuse to run as root: this is a user service" >&2; exit 2; }

# A renderer that will later `rm -rf "$ROOT"` must not accept any path it is
# handed. Refuse anything that is not absolute, that is / or $HOME, that
# contains $HOME, or that sits outside the two places this tool may write.
require_safe_root() {
  case "$ROOT" in
    /*) ;;
    *) echo "refuse --root that is not an absolute path: $ROOT" >&2; exit 2 ;;
  esac
  case "$ROOT" in
    *$'\n'*) echo "refuse --root containing a newline" >&2; exit 2 ;;
    *'|'*) echo "refuse --root containing '|': $ROOT" >&2; exit 2 ;;
  esac
  real_home="$(cd "$HOME" && pwd -P)"
  real_root="$(realpath -m -- "$ROOT")"
  [ "$real_root" != "/" ] || { echo "refuse --root /" >&2; exit 2; }
  [ "$real_root" != "$real_home" ] || { echo "refuse --root equal to \$HOME" >&2; exit 2; }
  case "$real_home/" in
    "$real_root"/*) echo "refuse --root that contains \$HOME: $ROOT" >&2; exit 2 ;;
  esac
  case "$real_root" in
    "$real_home"/*|/tmp/*) ;;
    *) echo "refuse --root outside \$HOME or /tmp: $ROOT" >&2; exit 2 ;;
  esac
  ROOT="$real_root"
}
require_safe_root

# sed replacement text: escape the characters sed treats specially.
sed_value() { printf '%s' "$1" | sed -e 's/[\\&|]/\\&/g'; }

UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/aterm-monitor"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/aterm-monitor"
HERE="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$(command -v python3 || true)"
[ -n "$PYTHON" ] || { echo "python3 not found" >&2; exit 2; }

say() { printf '%s\n' "$*"; }
run() { if [ "$APPLY" -eq 1 ]; then "$@"; else say "would run: $*"; fi; }

if [ "$STOP" -eq 1 ]; then
  run systemctl --user disable --now aterm-monitor.service || true
  say "stopped (files left in place; use --uninstall to remove them)"
  exit 0
fi

if [ "$UNINSTALL" -eq 1 ]; then
  run systemctl --user disable --now aterm-monitor.service || true
  run rm -f "$UNIT_DIR/aterm-monitor.service" "$UNIT_DIR/aterm-monitor.slice"
  run rm -rf "$ROOT"
  say "removed the unit and $ROOT; state in $STATE_DIR and credentials in $CONFIG_DIR are kept"
  exit 0
fi

if [ -e "$ROOT" ] && [ -n "$(ls -A "$ROOT" 2>/dev/null || true)" ] && [ "$FORCE" -ne 1 ]; then
  echo "$ROOT is not empty; pass --force to replace it" >&2; exit 2
fi

# Render-only must not write outside $ROOT: the owner's ~/.config and ~/.local/state are
# off limits until someone asks for --apply.
if [ "$APPLY" -eq 1 ]; then
  mkdir -p "$CONFIG_DIR/credentials" "$STATE_DIR" "$UNIT_DIR"
  chmod 700 "$CONFIG_DIR" "$CONFIG_DIR/credentials" "$STATE_DIR"
fi
# Render-only writes nothing at all: creating $ROOT here is what made a dry
# run touch the owner's home.
if [ "$APPLY" -eq 1 ]; then
  mkdir -p "$ROOT"
else
  say "would create: $ROOT"
fi

say "rendering into $ROOT"
say "  state:       $STATE_DIR"
say "  credentials: $CONFIG_DIR/credentials (0700)"
say "  unit dir:    $UNIT_DIR"

if [ "$APPLY" -eq 1 ]; then
  cp "$HERE/aterm-monitor.slice" "$UNIT_DIR/aterm-monitor.slice"
  sed -e "s|@ROOT@|$(sed_value "$ROOT")|g" \
      -e "s|@CONFIG_DIR@|$(sed_value "$CONFIG_DIR")|g" \
      -e "s|@STATE_DIR@|$(sed_value "$STATE_DIR")|g" \
      -e "s|@PYTHON@|$(sed_value "$PYTHON")|g" \
      "$HERE/aterm-monitor.service.in" > "$UNIT_DIR/aterm-monitor.service"
  systemctl --user daemon-reload
  systemctl --user enable --now aterm-monitor.service
else
  say "would write: $UNIT_DIR/aterm-monitor.service and aterm-monitor.slice"
fi

if [ "$VERIFY" -eq 1 ]; then
  if [ "$APPLY" -ne 1 ]; then
    say "verify needs --apply: there is nothing running to check"; exit 2
  fi
  port="${ATERM_MONITOR_PORT:-8737}"
  fail=0
  systemctl --user is-active --quiet aterm-monitor.service && say "PASS started" || { say "FAIL started"; fail=1; }
  curl -fsS --max-time 3 "http://127.0.0.1:$port/healthz" >/dev/null 2>&1 && say "PASS listening on 127.0.0.1:$port" || { say "FAIL listening"; fail=1; }
  systemctl --user restart aterm-monitor.service
  sleep 2
  systemctl --user is-active --quiet aterm-monitor.service && say "PASS restarted" || { say "FAIL restarted"; fail=1; }
  if command -v ss >/dev/null 2>&1; then
    ss -ltn 2>/dev/null | grep -q "0.0.0.0:$port" && { say "FAIL bound to all interfaces"; fail=1; } || say "PASS loopback only"
  fi
  exit "$fail"
fi
