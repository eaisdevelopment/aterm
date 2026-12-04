#!/usr/bin/env bash
# Protect main on GitHub so a merge needs green X11, launch and Wayland CI and acodex's
# qa/acodex status on the PR's head commit. enforce_admins makes it bind every
# session, since all of them use the same admin account. Run once; safe to re-run.
#   scripts/ops/protect-main.sh
source "$(dirname "$0")/_lib.sh"
need gh

gh api -X PUT "repos/$OPS_REPO/branches/main/protection" --input - >/dev/null <<'JSON'
{
  "required_status_checks": {"strict": false, "contexts": ["test", "launch", "wayland", "qa/acodex"]},
  "enforce_admins": true,
  "required_pull_request_reviews": null,
  "restrictions": null
}
JSON
gh api "repos/$OPS_REPO/branches/main/protection" \
  --jq '"main requires: " + (.required_status_checks.contexts | join(", ")) + "; admins included: " + (.enforce_admins.enabled | tostring)'
