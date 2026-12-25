#!/usr/bin/env bash
# Is X-GitHub-Api-Version actually enforced?
#
# The docs say an unsupported version returns 400 Bad Request. This sends a
# supported version, an unsupported-but-well-formed date, and a string that is
# not a date at all, across four endpoints, and prints what comes back.
#
# Last run: 2026-12-25. Results recorded in VERIFICATION.md.
set -euo pipefail

UA='awesome-api-md verification script'
B='https://api.github.com'

printf '%-38s %-14s %s\n' 'ENDPOINT' 'VERSION' 'STATUS'
for endpoint in /zen /repos/octocat/Spoon-Knife /repos/octocat/Spoon-Knife/issues /octocat; do
  for version in 2022-11-28 1999-01-01 not-a-date; do
    status=$(curl -sS -A "$UA" -o /dev/null -w '%{http_code}' \
      -H "X-GitHub-Api-Version: $version" "$B$endpoint")
    printf '%-38s %-14s %s\n' "$endpoint" "$version" "$status"
  done
done

cat <<'NOTE'

2022-11-28 is supported, so it should always pass. The other two should fail
everywhere if the header is enforced uniformly. Compare the rows.
NOTE
