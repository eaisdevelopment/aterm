#!/usr/bin/env bash
# Update a concrete PR title/body through the repository's REST API path.
#   scripts/ops/describe-pr.sh PR TITLE BODY_FILE
source "$(dirname "$0")/_lib.sh"
need gh jq

[ $# -eq 3 ] || die "usage: $0 PR TITLE BODY_FILE"
[[ "$1" =~ ^[1-9][0-9]*$ ]] || die "PR must be a positive number"
[ -n "$2" ] || die "title must not be empty"
[ -f "$3" ] && [ -r "$3" ] || die "body must be a readable file"

jq -n --arg title "$2" --rawfile body "$3" '{title: $title, body: $body}' |
  gh api -X PATCH "repos/$OPS_REPO/pulls/$1" --input - \
    --jq '"updated #\(.number): \(.title)"'
