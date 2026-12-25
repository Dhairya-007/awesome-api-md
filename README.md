# awesome-api-md

**20 drop-in `API.md` files that make your coding agent design APIs like
Stripe, GitHub, Kubernetes or gRPC — instead of generic CRUD.**

<p align="center">
  <img src=".github/social-preview.png" alt="awesome-api-md: 20 API.md files that stop your coding agent inventing REST conventions. Every rule cites its source; the ones no doc covers were measured against the live API." width="860">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/last%20verified-2026--12--25-2ea44f?style=flat-square" alt="Last verified 2026-12-25">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-CC0-blue?style=flat-square" alt="License: CC0"></a>
  <a href="VERIFICATION.md"><img src="https://img.shields.io/badge/claims-sourced%20%2B%20measured-7b5cff?style=flat-square" alt="Claims sourced and measured"></a>
</p>

Ask an agent to "add a REST endpoint" and you get `POST /createUser`, a 200 with
`{"success": false}`, offset pagination, and an error body invented on the
spot. Not because the model is bad at APIs, but because nothing in the repo told
it which conventions this project follows.

An `API.md` tells it. One file, committed next to your code, that says how your
API names things, paginates, versions, and fails.

---

## Use it

**One command.** Picks a style, writes `API.md`, and points your agent at it:

```bash
curl -fsSL https://raw.githubusercontent.com/Dhairya-007/awesome-api-md/main/scripts/install.sh \
  | bash -s -- stripe --errors
```

```
wrote API.md from apis/stripe/API.md
appended RFC 9457 errors
added a pointer to AGENTS.md
```

`--errors` and `--caching` append the RFC 9457 and RFC 9111 rules, because most
projects want a house style *plus* a standard error body and sane caching.
`--list` shows the twenty styles, `--output` writes elsewhere, and nothing is
overwritten without asking.

**Or just take the file**, if you'd rather not run a script:

```bash
curl -o API.md https://raw.githubusercontent.com/Dhairya-007/awesome-api-md/main/UNIVERSAL.md
```

Then the request "add an endpoint for refunds" produces `POST /v1/refunds` with
a type-prefixed ID, an `Idempotency-Key`, a cursor list and a `402` for a
refused refund — because the file said so.

---

## Keep it honest in CI

The twenty rules are also a check. Add it to a workflow and every pull request
that touches your spec gets a summary table, each finding linked to the rule it
came from:

```yaml
- uses: Dhairya-007/awesome-api-md@main
  with:
    spec: openapi.yaml
    fail-on-findings: 'false'   # report first, enforce once you're clean
```

Set `comment: 'true'` (with `pull-requests: write`) to put the table in a PR
comment that updates in place rather than stacking one per push.

Or as a pre-commit hook:

```yaml
repos:
  - repo: https://github.com/Dhairya-007/awesome-api-md
    rev: main
    hooks:
      - id: review-openapi
```

---

## The files

Start here if you want one file and no particular accent:

| File | What it is |
|---|---|
| **[UNIVERSAL.md](UNIVERSAL.md)** | What they all agree on, plus an honest account of the six places they split |

**House styles** — how a real API actually behaves, with the compatibility scars
called out:

| File | Style in one line | Reach for it when |
|---|---|---|
| **[Stripe](apis/stripe/API.md)** | Flat typed objects, idempotent writes, versions pinned per account | Money, or anything that must not happen twice |
| **[GitHub](apis/github/API.md)** | Nested nouns, date-header versioning, `Link` pagination, loud rate limits | Read-heavy public APIs with integrators you don't control |
| **[Twilio](apis/twilio/API.md)** | Prefixed SIDs, numeric error dictionary, webhook-completed work | Asynchronous real-world work: messages, calls, jobs |
| **[Slack](apis/slack/API.md)** | RPC methods under one path, an `ok` envelope, tiered rate limits | Operations that are verbs and refuse to become nouns |
| **[Shopify](apis/shopify/API.md)** | A version per quarter, requests that fall forward, cost-based limits | Platforms other people build businesses on |
| **[Cloudflare](apis/cloudflare/API.md)** | `{success, errors, messages, result}` — with correct status codes, not instead of them | A uniform response shape, somewhere to put warnings |
| **[Discord](apis/discord/API.md)** | Snowflake IDs, rate limits bucketed per route and resource | Many third-party clients that must self-regulate |
| **[OpenAI](apis/openai/API.md)** | `stream: true`, typed stream events, cost counted in tokens | Expensive variable work whose partial output is useful |

**Organisation guidelines** — numbered, enforceable rules written to make many
teams' APIs look like one:

| File | Style in one line | Reach for it when |
|---|---|---|
| **[Google AIP](apis/google-aip/API.md)** | Resources plus five standard methods; `name` *is* the path | Many services that must look like one product, generated clients |
| **[Zalando](apis/zalando/API.md)** | Numbered MUST/SHOULD rules, `snake_case`, no URL versioning | Rules a linter can check and a reviewer can cite |
| **[Microsoft Azure](apis/microsoft-azure/API.md)** | `202` plus a polled status monitor, required `api-version`, idempotent `POST` | Operations that routinely outlive a request |
| **[Kubernetes](apis/kubernetes/API.md)** | `spec` you write, `status` the system writes, reconciled not replayed | Anything where "did it work?" honestly answers "not yet" |

**Specifications** — implement one and generic tooling already understands you:

| File | Style in one line | Reach for it when |
|---|---|---|
| **[RFC 9457](apis/rfc9457/API.md)** | The IETF standard error body: `application/problem+json` | Errors, in any style here. Don't design your own |
| **[RFC 9111](apis/rfc9111/API.md)** | HTTP caching: freshness, validation, `Vary`, invalidation | Always. Anything sits between you and your clients |
| **[JSON:API](apis/jsonapi/API.md)** | `application/vnd.api+json`: relationships, `included`, sparse fieldsets | Data that is a graph the client has to traverse |
| **[Server-Sent Events](apis/sse/API.md)** | `text/event-stream`, blank-line framing, free reconnection | Results that arrive in pieces, one direction only |
| **[Standard Webhooks](apis/standard-webhooks/API.md)** | Signed `webhook-id` / `-timestamp` / `-signature` deliveries | Events you push to endpoints you don't control |

**Non-HTTP** — different transport, same design questions:

| File | Style in one line | Reach for it when |
|---|---|---|
| **[GraphQL](apis/graphql/API.md)** | One endpoint, a typed schema, cursor connections, no versioning | Clients need different shapes of the same data |
| **[gRPC](apis/grpc/API.md)** | Four RPC kinds, propagating deadlines, a 17-value status enum | Services calling services, at volume, inside your own system |
| **[AWS SigV4](apis/aws-sigv4/API.md)** | Per-request signatures over a canonicalised request | A stolen credential must not be replayable |

Every file has the same four parts: **rules** an agent can follow, the five
**recognisable markers** of the style, a **do not copy** section, and
**sources**.

Several are designed to be combined. RFC 9457 replaces the error body of any
style; RFC 9111 governs caching for all of them; Standard Webhooks covers the
outbound half; SSE supplies the wire format OpenAI's streaming relies on.

---

## Check your own API against it

The rules are also a linter. Point it at an OpenAPI description and it reports
what it finds, citing the rule each finding came from:

```bash
python3 scripts/review-openapi.py openapi.yaml
```

```
  [error] pagination-offset -- 1 place
      Offset pagination (`page`/`offset`) skips and duplicates rows whenever
      the collection changes between pages. Use a cursor.
      see UNIVERSAL.md#pagination
        GET /getUsers -- parameter `page`

  [warning] integer-id -- 8 places
      An integer identifier tells the world how many you have and lets anyone
      walk your data by counting. Use an opaque, type-prefixed string.
      see UNIVERSAL.md#identifiers
        Order.id -- type `integer`
        Order.petId -- type `integer`
        ... and 6 more (--max-per-rule 0 to see them)
```

Twenty rules, grouped so one mistake in forty places reads as one mistake.
Exits non-zero on errors, so it gates a pull request; `--json` for tooling,
`--markdown` for a CI summary, `--strict` to fail on warnings too, `--rules` to
list everything it checks.

Among them, `success-flag` catches the Slack antipattern in your own spec — a
boolean `success` or `ok` in a 2xx body means failures are reported in the body
where `raise_for_status()` cannot see them — and `float-money` catches a
genuine bug class: a `price` typed as a JSON number is an IEEE double, so
`0.1 + 0.2` is not `0.3` and cents go missing.

It reads structure, not intent, so it also prints the checks it *cannot* make
from a description — whether your cursors are really opaque, whether your
writes are really idempotent — rather than pretending a clean run means a good
API.

No dependencies for JSON specs; PyYAML only if you feed it YAML.

---

## What makes this different

Two things, and they are both in the files rather than in this README.

**Every claim is sourced, and some are measured.** Most API style guides are
written from memory. These cite the vendor page each rule came from, and where
the docs were silent, the answer came from asking the live API. The scripts are
in [`scripts/verify/`](scripts/verify) and the raw output is in
[VERIFICATION.md](VERIFICATION.md), so you can check the work or re-run it after
the vendor changes something.

Four things the documentation does not tell you, measured on 2026-12-25:

- GitHub's error body is `{message, documentation_url, status}` — and `status`
  is a **string**, `"404"`. No GitHub doc prints the envelope.
- Cloudflare nests the real cause under an undocumented `error_chain`, returns
  several errors at once, and — unlike Slack's identical-looking envelope —
  pairs it with a correct status code. The page that would have documented any
  of this is a 404.
- A `304 Not Modified` costs **nothing** on GitHub's authenticated bucket:
  four ETag replays, `x-ratelimit-used` pinned at 53. The rate-limit docs never
  say either way, and the answer is what makes ETag polling viable.
- `GET /repos/{owner}/{repo}/` with a trailing slash is a **404** where the same
  path without it is a 200.
- Discord's unauthenticated `401` carries `"code": 0` — the catch-all — and **no
  rate-limit headers at all**, so the documented error model only begins once a
  request is authenticated and routed.

**Every file has a "do not copy" section.** These APIs carry fifteen years of
compatibility scars, and a list that copies them uncritically is worse than no
list. Stripe's form-encoded bodies and Unix timestamps, Twilio's PascalCase
requests against snake_case responses, Google's colon-delimited custom methods —
all called out, with what to do instead. The point is to imitate the judgment,
not the scar tissue.

---

## The one table worth the visit

Where the four genuinely disagree, with a recommendation for each. Full
reasoning in [UNIVERSAL.md](UNIVERSAL.md#part-2-where-they-disagree).

| Question | Stripe | GitHub | Google | Twilio |
|---|---|---|---|---|
| Forbidden resource | not established | **`404`** | `403`, checked before existence | not established |
| Page links live in | `has_more` + last ID | `Link` header | `next_page_token` | `next_page_uri` |
| Total count | no | no | optional estimate | no |
| Cursor is | an object ID | opaque | strictly opaque | opaque token |
| Partial update | `PATCH` | `PATCH` | `PATCH` only, with `update_mask` | `POST` |
| Version pinned by | account + header | date header | URL segment | date in path |
| Timestamps | Unix seconds | ISO 8601 | ISO 8601 | RFC 2822 |

"not established" means the vendor documents what `403` *means* but not what it
returns for a resource belonging to another account. Rather than guess, it is
left open — and [CONTRIBUTING.md](CONTRIBUTING.md) explains how to close it.

---

## Contributing

A new `API.md` is welcome if it follows the format and **cites its sources**.
An unsourced rule will not be merged — the sourcing is the product. See
[CONTRIBUTING.md](CONTRIBUTING.md).

Most wanted: Cloudflare, Atlassian, Zalando's RESTful guidelines, AWS request
signing, and a gRPC-first file. New rules for the reviewer are welcome too, with a fixture
that proves they fire. Corrections to anything already here are
worth more than a new file, especially if you bring a script.

## License

[CC0 1.0](LICENSE). Public domain. Copy these into your repo, change them,
ship them, no attribution needed.
