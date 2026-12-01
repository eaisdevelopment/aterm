#!/usr/bin/env bash
# Record acodex's PASS for a PR as the commit status qa/acodex on the exact
# commit acodex tested. Main's branch protection requires that status, so no
# session can merge a PR whose current head acodex has not passed.
#   scripts/ops/qa-pass.sh PR SHA "where the report is"
# SHA is the commit named in acodex's PASS report (a prefix is fine). If the PR
# has moved since that test, the status is refused: the new head needs its own.
source "$(dirname "$0")/_lib.sh"
need gh

[ $# -eq 3 ] || die "usage: $0 PR TESTED_SHA REPORT"
n=$1 tested=$2 report=$3
[[ "$tested" =~ ^[0-9a-f]{7,40}$ ]] || die "tested SHA must be 7-40 hex characters, got '$tested'"

head=$(gh pr view "$n" -R "$OPS_REPO" --json headRefOid --jq .headRefOid)
case "$head" in
  "$tested"*) ;;
  *) die "#$n head is ${head:0:7}, acodex tested $tested: re-test the current head" ;;
esac

gh api -X POST "repos/$OPS_REPO/statuses/$head" \
  -f state=success -f context=qa/acodex \
  -f description="acodex PASS: ${report:0:120}" >/dev/null
echo "qa/acodex success on #$n @ ${head:0:7}"
