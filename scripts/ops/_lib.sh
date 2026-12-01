# Shared helpers for scripts/ops/*.sh. Source it; do not run it.
# Every ops script fails fast and refuses to work in the shared main checkout's
# branch, so a typo cannot land a commit on someone else's branch.

set -euo pipefail

OPS_ROOT=$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)
OPS_REPO=${OPS_REPO:-eaisdevelopment/aterm}
OPS_WORKTREES=${OPS_WORKTREES:-$(cd "$OPS_ROOT/../.." 2>/dev/null && pwd)/worktrees}

die() { echo "error: $*" >&2; exit 1; }
note() { echo "-- $*" >&2; }

need() {
  local tool
  for tool in "$@"; do
    command -v "$tool" >/dev/null 2>&1 || die "$tool is required"
  done
}

# Wait until GitHub has computed mergeability for PR $1, then print it.
pr_mergeable() {
  local n=$1 m="" i
  for i in $(seq 1 30); do
    m=$(gh pr view "$n" -R "$OPS_REPO" --json mergeable --jq .mergeable 2>/dev/null || true)
    if [ -n "$m" ] && [ "$m" != UNKNOWN ]; then
      echo "$m"
      return 0
    fi
    sleep 3
  done
  echo "${m:-UNKNOWN}"
}

# Print the PR's CI conclusions, de-duplicated: "SUCCESS" means all green.
pr_ci() {
  gh pr view "$1" -R "$OPS_REPO" --json statusCheckRollup \
    --jq '[.statusCheckRollup[]?
        | {name: (.name // .context // "?"),
           at: (.completedAt // .startedAt // ""),
           result: (if ((.conclusion // "") == "") then ((.state // "") | if . == "" then "PENDING" else . end) else .conclusion end)}]
      | group_by(.name) | map(max_by(.at).result) | unique | join(",")'
}
