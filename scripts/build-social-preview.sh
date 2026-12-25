#!/usr/bin/env bash
# Render .github/social-preview.html to the 1280x640 PNG GitHub wants.
#
# Upload the result by hand: GitHub has no API for the social preview.
#   Settings -> General -> Social preview -> Edit
#
# Needs Google Chrome. Any Chromium build works if you point CHROME at it.
set -euo pipefail

cd "$(dirname "$0")/.."

CHROME=${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}
[[ -x $CHROME ]] || {
  echo "no Chrome at: $CHROME" >&2
  echo "set CHROME to a Chromium binary" >&2
  exit 1
}

out=.github/social-preview.png

"$CHROME" \
  --headless \
  --disable-gpu \
  --hide-scrollbars \
  --force-device-scale-factor=1 \
  --window-size=1280,640 \
  --screenshot="$out" \
  "file://$PWD/.github/social-preview.html" 2>/dev/null

[[ -f $out ]] || { echo "Chrome produced no file" >&2; exit 1; }

read -r width height < <(sips -g pixelWidth -g pixelHeight "$out" |
  awk '/pixelWidth/{w=$2} /pixelHeight/{h=$2} END{print w, h}')
bytes=$(wc -c < "$out" | tr -d ' ')

printf '%s  %sx%s  %s bytes\n' "$out" "$width" "$height" "$bytes"

# GitHub's documented expectations.
[[ $width -eq 1280 && $height -eq 640 ]] || {
  echo "expected 1280x640" >&2; exit 1; }
[[ $bytes -lt 1048576 ]] || { echo "over GitHub's 1MB limit" >&2; exit 1; }
echo 'ok: 1280x640 and under 1MB'
