#!/usr/bin/env bash
# What does a GitHub REST error actually look like on the wire?
#
# GitHub's troubleshooting docs describe the error codes but never print the
# envelope. This asks the live API, unauthenticated, so the shape in
# apis/github/API.md is copied from a response rather than from prose.
#
# Last run: 2026-12-25. Results recorded in VERIFICATION.md.
set -euo pipefail

UA='awesome-api-md verification script'
B='https://api.github.com'

probe() {
  local label=$1 status
  shift
  status=$(curl -sS -A "$UA" -o /tmp/api-md-probe.json -w '%{http_code}' "$@")
  printf '\n--- %s -> HTTP %s\n' "$label" "$status"
  cat /tmp/api-md-probe.json
  printf '\n'
}

probe 'missing resource'        "$B/repos/octocat/definitely-not-a-real-repo-9f3a"
probe 'unauthenticated write'   -X POST "$B/repos/octocat/Spoon-Knife/issues" -d '{}'
probe 'malformed json body'     -X POST "$B/markdown" -d 'not json at all'
probe 'unknown api version'     -H 'X-GitHub-Api-Version: 1999-01-01' "$B/zen"
probe 'trailing slash'          "$B/repos/octocat/Spoon-Knife/"
