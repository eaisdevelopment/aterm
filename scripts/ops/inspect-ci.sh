#!/usr/bin/env bash
# Read exact-head PR check metadata and save failed GitHub job logs locally.
#   scripts/ops/inspect-ci.sh PR FULL_SHA NEW_PRIVATE_OUTPUT_DIRECTORY
source "$(dirname "$0")/_lib.sh"
need gh jq

[ $# -eq 3 ] || die "usage: $0 PR FULL_SHA NEW_PRIVATE_OUTPUT_DIRECTORY"
[[ "$1" =~ ^[1-9][0-9]*$ ]] || die "PR must be a positive number"
[[ "$2" =~ ^[0-9a-f]{40}$ ]] || die "full commit SHA is required"
[[ "$3" == /* && ! -e "$3" && ! -L "$3" ]] || die "output must be a new absolute directory"
[[ "$OPS_REPO" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || die "invalid repository name"

metadata=$(gh pr view "$1" -R "$OPS_REPO" --json headRefOid,statusCheckRollup)
[ "$(jq -r '.headRefOid' <<<"$metadata")" = "$2" ] || die "PR head changed; refusing another revision's logs"
umask 077
mkdir -m 700 -- "$3"
jq . <<<"$metadata" > "$3/checks.json"
jq -r '.statusCheckRollup[]? | [.name // .context, .status // .state, .conclusion // "PENDING"] | @tsv' <<<"$metadata"

while IFS= read -r url; do
  prefix="https://github.com/$OPS_REPO/actions/runs/"
  [[ "$url" == "$prefix"* ]] || die "failed job URL is outside the selected repository"
  suffix=${url#"$prefix"}
  [[ "$suffix" =~ ^[0-9]+/job/([0-9]+)$ ]] || die "failed job URL has no supported job identity"
  job=${BASH_REMATCH[1]}
  gh api "repos/$OPS_REPO/actions/jobs/$job/logs" > "$3/job-$job.log"
  note "saved failed job $job to $3/job-$job.log"
done < <(jq -r '.statusCheckRollup[]?
  | select(((.conclusion // "") | ascii_downcase) as $result
    | ["failure", "timed_out", "cancelled", "startup_failure", "action_required"] | index($result))
  | .detailsUrl' <<<"$metadata")
