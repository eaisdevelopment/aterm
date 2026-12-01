#!/usr/bin/env bash
# Trial-merge branches onto origin/main in order, in a throwaway worktree.
#   scripts/ops/trial-merge.sh [--test] fix/STB-11 fix/STB-17 ...
# Reports "ok" or "CONFLICT <files>" per branch; a conflicting branch is
# skipped and the rest continue. With --test, runs the suite the way CI does
# (Xvfb, private XDG_CONFIG_HOME and TMUX_TMPDIR) on the combined result.
# Nothing is pushed, and the worktree is removed afterwards.
source "$(dirname "$0")/_lib.sh"
need git

run_tests=0
own_tmux=""
if [ "${1:-}" = --test ]; then run_tests=1; shift; fi
[ $# -gt 0 ] || die "usage: $0 [--test] BRANCH [BRANCH...]"

git -C "$OPS_ROOT" fetch -q origin --prune
tmp=$(mktemp -d)
wt="$tmp/trial"
git -C "$OPS_ROOT" worktree add -q --detach "$wt" origin/main
cleanup() {
  # Only ever the private server this script started: never one inherited
  # from the caller's environment, and never the default socket.
  [ -n "${own_tmux:-}" ] && TMUX_TMPDIR="$own_tmux" tmux -L aterm kill-server 2>/dev/null || true
  git -C "$OPS_ROOT" worktree remove --force "$wt" 2>/dev/null || true
  rm -rf "$tmp"
}
trap cleanup EXIT

conflicts=0
for b in "$@"; do
  if git -C "$wt" merge -q --no-edit "origin/$b" >/dev/null 2>&1; then
    echo "ok        $b"
  else
    echo "CONFLICT  $b: $(git -C "$wt" diff --name-only --diff-filter=U | tr '\n' ' ')"
    git -C "$wt" merge --abort
    conflicts=$((conflicts + 1))
  fi
done

if [ "$run_tests" = 1 ]; then
  need xvfb-run dbus-run-session
  own_tmux="$tmp/tmux"
  export XDG_CONFIG_HOME="$tmp/config" TMUX_TMPDIR="$own_tmux"
  mkdir -p "$XDG_CONFIG_HOME" "$TMUX_TMPDIR"
  log="$tmp/pytest.log"
  set +e
  (cd "$wt" && xvfb-run -a -s "-screen 0 1600x1000x24" dbus-run-session -- \
    python3 -m pytest -q -p no:cacheprovider >"$log" 2>&1)
  status=$?
  set -e
  grep -E '^(FAILED|ERROR) ' "$log" || true
  grep -E '[0-9]+ (passed|failed)' "$log" | tail -n 1 || tail -n 5 "$log"
  [ "$status" -eq 0 ] || { echo "suite FAILED (exit $status)"; exit 1; }
fi
exit $(( conflicts > 0 ? 2 : 0 ))
