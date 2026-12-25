#!/usr/bin/env bash
# Does Cloudflare's success/errors envelope come with a real HTTP status code,
# or instead of one?
#
# This is the question that decides whether an envelope is a good idea. Slack
# returns 200 for every failure and puts the outcome in `ok`, which breaks
# raise_for_status() and every piece of infrastructure that reads statuses.
# Cloudflare uses the same envelope shape, so: same mistake, or not?
#
# Cloudflare's own docs do not say. The page that would answer it
# (/fundamentals/api/reference/errors/) is a 404 as of 2026-12-25. So ask the
# API. No credentials needed: an unauthenticated call is itself an error case.
#
# Results as of 2026-12-25 are recorded in ../../VERIFICATION.md.
set -euo pipefail

UA='awesome-api-md verification script'
B='https://api.cloudflare.com/client/v4'

probe() {
  local label=$1 status body
  shift
  body=$(mktemp)
  status=$(curl -sS -A "$UA" -o "$body" -w '%{http_code}' "$@")
  printf '%-38s HTTP %s\n  %s\n\n' "$label" "$status" "$(head -c 300 "$body")"
  rm -f "$body"
}

probe 'no credentials'      "$B/zones"
probe 'malformed token'     -H 'Authorization: Bearer notarealtoken' "$B/user/tokens/verify"
probe 'unknown route'       "$B/definitely-not-a-route"
probe 'unknown subresource' "$B/zones/00000000000000000000000000000000/nope"

cat <<'NOTE'
If the status column shows 4xx while each body also says "success": false,
the envelope is being used alongside HTTP semantics rather than in place of
them. That is the difference between this and apis/slack/API.md.
NOTE
