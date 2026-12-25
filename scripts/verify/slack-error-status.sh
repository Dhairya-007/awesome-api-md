#!/usr/bin/env bash
# What HTTP status does Slack return for an application-level error?
#
# Slack's Web API docs describe the `ok` field and the `error` code, but never
# state what HTTP status accompanies a failure. This asks the live API. No
# credentials needed: an unauthenticated call is itself an error case.
#
# Last run: 2026-12-25. Results recorded in ../../VERIFICATION.md.
set -euo pipefail

printf '%-26s %-6s %s\n' 'METHOD' 'HTTP' 'BODY'
for method in auth.test conversations.list chat.postMessage users.list; do
  body=$(mktemp)
  status=$(curl -sS -o "$body" -w '%{http_code}' "https://slack.com/api/$method")
  printf '%-26s %-6s %s\n' "$method" "$status" "$(head -c 80 "$body")"
  rm -f "$body"
done

printf '\nWith a well-formed but invalid bearer token:\n'
curl -sS -w '  HTTP %{http_code}  ' \
  -H 'Authorization: Bearer xoxb-not-a-real-token' \
  https://slack.com/api/auth.test
printf '\n\nIf the status column reads 200 while every body says ok:false, the API is\nreporting failure in the body only. See the "Do not copy" section of\napis/slack/API.md for why that is the thing not to imitate.\n'
