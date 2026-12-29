#!/usr/bin/env bash
# Put an API.md in this repo and tell your agent it exists.
#
#   ./install.sh                 # UNIVERSAL.md, the style-neutral one
#   ./install.sh stripe          # a specific style
#   ./install.sh github --errors # that style, with RFC 9457 errors appended
#   ./install.sh --list          # what's available
#
# Or without cloning:
#   curl -fsSL https://raw.githubusercontent.com/Dhairya-007/awesome-api-md/main/scripts/install.sh | bash -s -- stripe
#
# Writes ./API.md, and appends a pointer to AGENTS.md or CLAUDE.md if either
# exists. Never overwrites anything without asking.
set -euo pipefail

REPO='Dhairya-007/awesome-api-md'
RAW="https://raw.githubusercontent.com/$REPO/main"
STYLES=(a2a adyen airtable algolia amazon-s3 anthropic asana asyncapi
        atlassian-confluence auth0 aws-sigv4 bigcommerce bitbucket box
        braintree chargebee checkout-com cloudevents cloudflare cohere
        coinbase commercetools confluent-kafka-rest contentful databricks
        datadog digitalocean discord dropbox elasticsearch fastly figma
        gemini github gitlab gocardless google-aip google-maps graphql grpc
        hal hashicorp-vault heroku hetzner hubspot hugging-face
        idempotency-key intercom jira json-merge-patch json-patch json-schema
        jsonapi klarna kubernetes lemon-squeezy linear linkedin linode
        mailgun mapbox marqeta mcp meta-graph microsoft-azure microsoft-graph
        mistral mollie monday mongodb-atlas netlify notion oauth2
        oci-distribution odata okta openai openapi openid-connect paddle
        pagerduty paypal pinecone plaid postmark razorpay recurly reddit
        rfc6585 rfc8288 rfc9110 rfc9111 rfc9421 rfc9457 salesforce scim
        segment sendgrid sentry shopify slack snowflake spotify square sse
        standard-webhooks stripe supabase telegram-bot terraform-cloud trello
        twilio twitch vercel vonage websocket websub wise woocommerce x-api
        youtube-data zalando zendesk zoom)

die() { printf 'error: %s\n' "$1" >&2; exit 1; }

usage() {
  cat <<EOF
usage: install.sh [STYLE] [--errors] [--caching] [--output FILE] [--force]

  STYLE        one of the styles below, or omitted for the universal file
  --errors     append the RFC 9457 problem+json rules
  --caching    append the RFC 9111 caching rules
  --output     write somewhere other than ./API.md
  --force      overwrite without asking
  --list       print the styles and exit

styles:
EOF
  printf '  %s\n' "${STYLES[@]}"
}

style='' output='API.md' force=0 add_errors=0 add_caching=0
while [[ $# -gt 0 ]]; do
  case $1 in
    --list)    usage; exit 0 ;;
    -h|--help) usage; exit 0 ;;
    --errors)  add_errors=1 ;;
    --caching) add_caching=1 ;;
    --force)   force=1 ;;
    --output)  shift; [[ $# -gt 0 ]] || die 'need a path after --output'; output=$1 ;;
    -*)        die "unknown option: $1" ;;
    *)
      [[ -z $style ]] || die 'give at most one style'
      style=$1
      ;;
  esac
  shift
done

if [[ -n $style ]]; then
  known=0
  for candidate in "${STYLES[@]}"; do
    [[ $candidate == "$style" ]] && known=1 && break
  done
  [[ $known -eq 1 ]] || die "unknown style: $style (try --list)"
fi

fetch() {
  local path=$1
  if [[ -f "$path" ]]; then
    cat "$path"                     # running from a clone
  else
    curl -fsSL "$RAW/$path"         # running from curl | bash
  fi
}

if [[ -e $output && $force -eq 0 ]]; then
  if [[ -t 0 ]]; then
    printf '%s exists. Overwrite? [y/N] ' "$output"
    read -r reply
    [[ $reply == [yY] ]] || die 'left it alone'
  else
    die "$output exists (use --force, or --output to write elsewhere)"
  fi
fi

if [[ -n $style ]]; then
  source_path="apis/$style/API.md"
else
  source_path='UNIVERSAL.md'
fi

fetch "$source_path" > "$output"
printf 'wrote %s from %s\n' "$output" "$source_path"

append_section() {
  local path=$1 label=$2
  {
    printf '\n\n---\n\n<!-- appended by awesome-api-md: %s -->\n\n' "$label"
    fetch "$path"
  } >> "$output"
  printf 'appended %s\n' "$label"
}

[[ $add_errors  -eq 1 ]] && append_section 'apis/rfc9457/API.md' 'RFC 9457 errors'
[[ $add_caching -eq 1 ]] && append_section 'apis/rfc9111/API.md' 'RFC 9111 caching'

# Point the agent at it. Most agents read repo context on their own, but an
# explicit line in AGENTS.md or CLAUDE.md is what makes it reliable.
pointer="When designing or changing an HTTP endpoint, follow @${output}."
for config in AGENTS.md CLAUDE.md; do
  [[ -f $config ]] || continue
  if grep -qF "@${output}" "$config"; then
    printf '%s already points at %s\n' "$config" "$output"
  else
    printf '\n%s\n' "$pointer" >> "$config"
    printf 'added a pointer to %s\n' "$config"
  fi
done

if [[ ! -f AGENTS.md && ! -f CLAUDE.md ]]; then
  cat <<EOF

No AGENTS.md or CLAUDE.md here. Add this line to whichever your agent reads:

  $pointer
EOF
fi
