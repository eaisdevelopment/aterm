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
  # Compare the string it was given with the string it resolves to *before*
  # adopting the resolved one. Canonicalising first makes a linked root equal
  # to its target, so the check could never fail (KT03 review).
  [ "$real_root" = "$ROOT" ] || {
    echo "refuse --root reached through a link: $ROOT" >&2
    exit 2
  }
  ROOT="$real_root"
}
require_safe_root

# sed replacement text: escape the characters sed treats specially.
sed_value() { printf '%s' "$1" | sed -e 's/[\\&|]/\\&/g'; }

UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/aterm-monitor"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/aterm-monitor"
# Only files this tool wrote may ever be removed, and only under a root it
# marked itself. The marker is the proof of ownership; the inventory is the
# exhaustive list of what is ours (KT03 safety checkpoint).
MARKER_NAME=".aterm-monitor-root"
MARKER="$ROOT/$MARKER_NAME"
INVENTORY="$STATE_DIR/managed-files"
HERE="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$(command -v python3 || true)"
[ -n "$PYTHON" ] || { echo "python3 not found" >&2; exit 2; }

say() { printf '%s\n' "$*"; }
run() { if [ "$APPLY" -eq 1 ]; then "$@"; else say "would run: $*"; fi; }

# Everything the uninstall will act on is validated before the first systemd
# call and before the first deletion. A foreign or malformed root must cause
# zero systemd calls and zero file changes (KT03 review).
validate_owned_manifest() {
  "$PYTHON" - "$ROOT" "$UNIT_DIR" "$MARKER" "$INVENTORY" "$MARKER_NAME" <<'PY'
import os
import sys

root, unit_dir, marker, inventory, root_marker_name = sys.argv[1:6]
units = ("aterm-monitor.service", "aterm-monitor.slice")


def refuse(message):
    sys.stderr.write("refuse to remove anything: %s\n" % message)
    raise SystemExit(2)


def exact(path, what):
    """The path must be the path itself: a link is a different thing.

    Comparing realpaths on both sides makes every symlink equal to its target,
    so a check written that way can never fail (KT03 review). The raw string is
    compared first, and any difference from its own realpath is a refusal.
    """
    if os.path.realpath(path) != path:
        refuse("%s is reached through a link: %s" % (what, path))
    return path


exact(root, "the root")
exact(unit_dir, "the unit directory")
exact(marker, "the ownership marker")
unit_paths = {exact(os.path.join(unit_dir, name), "a unit path") for name in units}

if os.path.islink(marker):
    refuse("the ownership marker is a symlink, not a file this tool wrote: %s" % marker)
if not os.path.isfile(marker):
    refuse("cannot read the ownership marker %s" % marker)
if marker != os.path.join(root, root_marker_name):
    refuse("the ownership marker is not the one this root names: %s" % marker)
try:
    marker_lines = open(marker, encoding="utf-8").read().splitlines()
except OSError:
    refuse("cannot read the ownership marker %s" % marker)
if not marker_lines or marker_lines[0] != "aterm-monitor v1":
    refuse("the marker is not one this tool wrote")
fields = dict(line.split("=", 1) for line in marker_lines[1:] if "=" in line)
if fields.get("root", "") != root:
    refuse("the marker names a different root than %s" % root)
declared = sorted(
    line.split("=", 1)[1] for line in marker_lines if line.startswith("unit=")
)
if declared != sorted(units):
    refuse("the marker's unit list does not match what this tool writes")

if not os.path.isfile(inventory):
    refuse("no inventory at %s, so nothing proves what is ours" % inventory)
try:
    entries = [
        line
        for line in open(inventory, encoding="utf-8").read().splitlines()
        if line
    ]
except OSError as exc:
    refuse("cannot read the inventory: %s" % exc)
if not entries:
    refuse("the inventory is empty")

# The exhaustive list of what this tool renders, as exact strings. An inventory
# that names somebody else's file inside $ROOT used to be accepted and the file
# deleted; an entry that only resolves to one of these paths is a different
# path and is refused (KT03 review).
allowed = set(unit_paths)
allowed.add(marker)
allowed.add(os.path.join(root, "aterm-monitor.py"))
allowed.add(os.path.join(root, "README.md"))

accepted = set()
for entry in entries:
    if not os.path.isabs(entry):
        refuse("relative inventory entry: %s" % entry)
    if ".." in entry.split(os.sep):
        refuse("inventory entry contains a traversal: %s" % entry)
    exact(entry, "an inventory entry")
    if entry in allowed:
        accepted.add(entry)
        continue
    refuse("inventory entry is not a file this tool writes: %s" % entry)

if not unit_paths.issubset(accepted):
    refuse("the inventory does not list the unit files this tool writes")
print("\n".join(sorted(accepted)))
PY
}

# Stop must succeed before anything is removed. An already-absent or inactive
# unit counts as stopped; any other failure aborts, because removing files
# under a unit that is still running is how a "cleanup" becomes an outage.
stop_unit() {
  if [ "$APPLY" -ne 1 ]; then
    say "would run: systemctl --user disable --now aterm-monitor.service"
    return 0
  fi
  if systemctl --user disable --now aterm-monitor.service; then
    return 0
  fi
  load_state="$(systemctl --user show -p LoadState --value aterm-monitor.service 2>/dev/null || true)"
  active="$(systemctl --user is-active aterm-monitor.service 2>/dev/null || true)"
  case "$load_state:$active" in
    not-found:*|*:inactive) return 0 ;;
  esac
  echo "failed to stop aterm-monitor.service (LoadState=${load_state:-unknown}, active=${active:-unknown}); nothing was removed" >&2
  exit 1
}

if [ "$STOP" -eq 1 ]; then
  stop_unit
  say "stopped (files left in place; use --uninstall to remove them)"
  exit 0
fi

if [ "$UNINSTALL" -eq 1 ]; then
  # Validate first: a foreign root, a missing or mismatched inventory, or an
  # inventory naming anything this tool did not write is refused here, before
  # the unit is touched and before any file is removed.
  managed_list="$(validate_owned_manifest)" || exit 2
  stop_unit
  removed=0
  if [ "$APPLY" -eq 1 ]; then
    while IFS= read -r managed; do
      [ -n "$managed" ] || continue
      rm -f -- "$managed" && removed=$((removed + 1))
    done <<< "$managed_list"
    rm -f -- "$INVENTORY"
    # Non-recursive: an empty root goes, one holding anything else stays.
    rmdir -- "$ROOT" 2>/dev/null || true
  else
    count="$(printf '%s\n' "$managed_list" | grep -c . || true)"
    say "would remove $count managed file(s) listed in $INVENTORY, never the whole root"
  fi
  say "removed $removed managed file(s); state in $STATE_DIR and credentials in $CONFIG_DIR are kept"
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
  : > "$INVENTORY"
  {
    printf 'aterm-monitor v1\n'
    printf 'root=%s\n' "$ROOT"
    printf 'unit=aterm-monitor.service\n'
    printf 'unit=aterm-monitor.slice\n'
  } > "$MARKER"
  printf '%s\n' "$MARKER" >> "$INVENTORY"
else
  say "would create: $ROOT"
fi

say "rendering into $ROOT"
say "  state:       $STATE_DIR"
say "  credentials: $CONFIG_DIR/credentials (0700)"
say "  unit dir:    $UNIT_DIR"

if [ "$APPLY" -eq 1 ]; then
  cp "$HERE/aterm-monitor.slice" "$UNIT_DIR/aterm-monitor.slice"
  printf '%s\n' "$UNIT_DIR/aterm-monitor.slice" >> "$INVENTORY"
  sed -e "s|@ROOT@|$(sed_value "$ROOT")|g" \
      -e "s|@CONFIG_DIR@|$(sed_value "$CONFIG_DIR")|g" \
      -e "s|@STATE_DIR@|$(sed_value "$STATE_DIR")|g" \
      -e "s|@PYTHON@|$(sed_value "$PYTHON")|g" \
      "$HERE/aterm-monitor.service.in" > "$UNIT_DIR/aterm-monitor.service"
  printf '%s\n' "$UNIT_DIR/aterm-monitor.service" >> "$INVENTORY"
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
