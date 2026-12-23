#!/usr/bin/env bash
# Retry one non-successful tests job at an explicit commit; never waive a gate.
source "$(dirname "$0")/_lib.sh"
need gh jq

[[ $# -eq 3 ]] || die "usage: $0 RUN_ID FULL_SHA JOB_NAME"
run=$1 expected=$2 name=$3
[[ "$run" =~ ^[1-9][0-9]*$ ]] || die "run ID must be numeric"
[[ "$expected" =~ ^[0-9a-f]{40}$ ]] || die "supply the full tested commit"
case "$name" in test|wayland|launch) ;; *) die "unknown tests job" ;; esac

details=$(gh run view "$run" -R "$OPS_REPO" \
  --json headSha,workflowName,status,jobs)
jq -e --arg sha "$expected" \
  '.headSha == $sha and .workflowName == "tests" and .status == "completed"' \
  <<<"$details" >/dev/null || die "run must be completed tests CI at the supplied commit"
job=$(jq -er --arg name "$name" \
  '[.jobs[] | select(.name == $name)] | if length == 1 then .[0] else error("ambiguous job") end
   | select(.status == "completed")
   | select(.conclusion == "failure" or .conclusion == "timed_out" or .conclusion == "cancelled")
   | .databaseId | select(type == "number" and . > 0)' <<<"$details") ||
  die "one completed failed, timed-out or cancelled job is required"
gh run rerun "$run" -R "$OPS_REPO" --job "$job"
echo "requested $name retry for run $run at $expected; inspect the new result"
