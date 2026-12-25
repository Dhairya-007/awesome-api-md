#!/usr/bin/env bash
# Does a 304 Not Modified cost you a request against GitHub's rate limit?
#
# Folklore says conditional requests are free. GitHub's rate-limit docs do not
# say either way. This measures it: take an ETag, replay it four times, and
# watch x-ratelimit-used.
#
# Run it against both buckets, because they do not behave the same:
#
#   ./github-conditional-requests.sh        # unauthenticated bucket, 60/hour
#   GITHUB_TOKEN=... ./github-conditional-requests.sh   # authenticated, 5000/hour
#
# Use a token with no scopes; this only reads a public repository. Results as of
# 2026-12-25 are recorded in ../../VERIFICATION.md.
set -euo pipefail

UA='awesome-api-md verification script'
RESOURCE='https://api.github.com/repos/octocat/Spoon-Knife'
# Written out rather than held in an array: bash 3.2, which is what macOS ships,
# treats an empty array as unset under `set -u`.
fetch() {
  if [[ -n "${GITHUB_TOKEN:-}" ]]; then
    curl -sS -A "$UA" -H "Authorization: Bearer $GITHUB_TOKEN" -D- -o /dev/null "$@"
  else
    curl -sS -A "$UA" -D- -o /dev/null "$@"
  fi
}

printf 'bucket: %s\n' "${GITHUB_TOKEN:+authenticated}${GITHUB_TOKEN:-unauthenticated}"

etag=$(fetch "$RESOURCE" | awk 'tolower($1)=="etag:"{print $2}' | tr -d '\r')
if [[ -z $etag ]]; then
  echo 'No ETag came back. The bucket is probably exhausted; check /rate_limit.' >&2
  exit 1
fi
printf 'etag:   %s\n\n' "$etag"

for i in 1 2 3 4; do
  fetch -H "If-None-Match: $etag" "$RESOURCE" | awk -v i="$i" '
    NR==1 {status=$2}
    tolower($1)=="x-ratelimit-used:"      {used=$2}
    tolower($1)=="x-ratelimit-remaining:" {remaining=$2}
    END {printf "replay %d: HTTP %s  used=%s remaining=%s\n", i, status, used, remaining}'
done

cat <<'NOTE'

If `used` holds steady, the 304 was free. If it climbs, you were charged.
A run that reports HTTP 403 with remaining=0 has exhausted the bucket: the
numbers above it mean nothing, so wait for the reset and run it again.
NOTE
