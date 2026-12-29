# API.md — PagerDuty style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like PagerDuty's REST API
> v2 and Events API v2.
>
> **Pick this style when** you have two kinds of caller — people and tools
> managing configuration, and machines firing events at high volume — and you
> want a separate, simpler, asynchronous API for the second kind, with
> deduplication built into the event itself.
>
> **Do not pick it when** you want a single numeric-free error scheme, or
> cursor paging everywhere: PagerDuty is mostly offset-paged and is only
> starting to move.

## Identity in one line

Root-key-wrapped resources, five-field `*_reference` objects with `summary`,
`include[]` to inflate them, versions chosen by token or by
`Accept: application/vnd.pagerduty+json;version=2`, numeric error codes, and a
separate fire-and-forget Events API keyed by `routing_key` and `dedup_key`.

---

## Rules

### Two APIs for two kinds of caller

- **REST API** (`https://api.pagerduty.com`): synchronous CRUD over incidents,
  services, users, schedules. Authenticated, rate-limited per token.
- **Events API** (`https://events.pagerduty.com/v2/enqueue`): asynchronous
  ingestion from monitoring tools. One endpoint, authenticated by a
  `routing_key` in the body, returning **`202 Accepted`**.
- Keep them apart. The events endpoint has to absorb bursts from thousands of
  machines; the REST API has to answer people. Different limits, different
  failure modes, different SLAs.

### Events: deduplicate by key, act by verb

- Every event names an action and the alert it belongs to:

  ```json
  {
    "routing_key": "samplekeyhere",
    "event_action": "trigger",
    "dedup_key": "samplekeyhere",
    "payload": {
      "summary": "Example alert on host1.example.com",
      "source": "monitoringtool:cloudvendor:central-region-dc-01:852559987:cluster/api-stats-prod-003",
      "severity": "info",
      "timestamp": "2015-07-17T08:42:58.315+0000",
      "component": "postgres",
      "group": "prod-datapipe",
      "class": "deploy",
      "custom_details": { "ping time": "1500ms", "load avg": 0.75 }
    }
  }
  ```

- `event_action` is `trigger`, `acknowledge` or `resolve`. `severity` is
  `critical`, `error`, `warning` or `info`. Require `summary` (≤ 1,024 chars)
  and `source`.
- **`dedup_key` is the idempotency key and the correlation key at once.**
  Further events with the same key apply to the open alert; a trigger without
  one gets a generated UUID returned to the caller, who stores it to resolve
  later. After resolution, a new trigger with the same key opens a new alert.
- Scope keys to the route: acknowledge or resolve events on a different
  `routing_key` from the original trigger are dropped.
- Tell senders exactly what to retry: `202` no; `400` no; `429` yes, with
  backoff of a few minutes; `5xx` and network errors yes. Cap payloads at
  512 KB.

### Resources and references

- Wrap every request and response body in a root key — the singular name for
  one, the plural for a list: `{ "incident": {...} }`, `{ "incidents": [...] }`.
- Represent every relationship as a **reference** with exactly five fields:

  ```json
  {
    "id": "P3U7V58",
    "type": "service_reference",
    "summary": "Website",
    "self": "https://webdemo.pagerduty.com/api/v1/services/P3U7V58",
    "html_url": "https://webdemo.pagerduty.com/services/P3U7V58"
  }
  ```

  `id` + `type` identify it (ignoring the `_reference` suffix); `summary` is a
  server-generated display name clients should use in titles and lists; `self`
  and `html_url` point at the API and the web UI.
- Change a relationship by sending a reference with `id` and `type`. Other
  fields of a reference are read-only and ignored on write.
- Inflate references on request with a repeatable `include[]`:
  `GET /users?include[]=contact_methods&include[]=notification_rules`. The
  included object switches `type` from `service_reference` to `service`, so a
  client can tell which form it holds.

### Versioning

- Bind a default version to the **token**: new tokens get the latest version;
  existing tokens keep the version current when they were created.
- Let any request override it with a vendor media type:

  ```http
  Accept: application/vnd.pagerduty+json;version=2
  ```

  Code that works with many customers' tokens should always send it.

### Authentication

- Send tokens as `Authorization: Token token=<token>`, exactly; anything else is
  `401`.
- Offer account tokens (read-only or full access, owned by the account, not a
  person) and user tokens (limited to what that user can see).
- Refuse plain HTTP outright.

### Pagination

- Classic: `limit` (default 25, max 100) and `offset`, echoed back with `more`:

  ```json
  { "limit": 25, "offset": 0, "more": true, "total": null }
  ```

- **Make counting opt-in**: `total` is `null` unless the request passes
  `total=true`, because counting is the slow part.
- Cap offset depth: `offset + limit` over 10,000 is a `400`. Tell clients to
  narrow with filters.
- Newer endpoints use cursors: return `next_cursor` (opaque, `null` at the end)
  and accept `cursor`.

### Errors

- One envelope with a numeric code and detail strings:

  ```json
  { "error": { "message": "Error Message String", "code": 2001, "errors": ["human-readable error details"] } }
  ```

- Band codes by area: `1xxx` incident state (`1001 Incident Already Resolved`,
  `1005 Data Updated Since Last Request`), `2xxx` request and account
  (`2003 Missing Arguments`, `2006 Authentication failed`,
  `2020 Rate Limit Exceeded`), `3xxx` schedules, `5xxx` not-found by type,
  `6xxx` teams.
- Use `402 Payment Required` when the account lacks an "ability" the request
  needs, and expose an abilities endpoint so clients can check first.

### Rate limits

- Limit per token or per app-per-account (960 requests per minute each).
- Send IETF-style headers on every evaluated request:

  ```http
  ratelimit-limit: 960
  ratelimit-remaining: 0
  ratelimit-reset: 20
  ```

  `ratelimit-reset` is seconds until reset. Where an endpoint has its own
  limit, report whichever is closest to being hit.

### Webhooks (v3)

- Create subscriptions with a `delivery_method` (`http_delivery_method`, a
  `url`, optional `custom_headers`), a list of event types, and a filter
  (account, service or team).
- Deliver one event per payload: `event.id`, `event.event_type`
  (`incident.priority_updated`), `event.resource_type`, `event.occurred_at`,
  `event.agent` (a reference, or `null` for automation), `event.client`,
  `event.data`.
- Sign with `X-PagerDuty-Signature: v1=<hex HMAC-SHA256 of the body>`, and send
  **several comma-separated signatures during secret rotation** — receivers
  accept if any matches.

---

## Recognisable markers

1. A separate Events API with `event_action` and `dedup_key`.
2. Five-field references: `id`, `type: "*_reference"`, `summary`, `self`, `html_url`.
3. `include[]=` turning a reference into a full object.
4. `Accept: application/vnd.pagerduty+json;version=2`.
5. `{ "error": { "code": 2001 } }` — four-digit banded error codes.

---

## Do not copy

- **`Authorization: Token token=...`.** A custom scheme that generic HTTP
  clients and gateways do not understand. Use `Bearer`.
- **One numeric code for many messages.** `2001` covers "Cannot Delete Only
  Rule For Escalation Policy", "Users must be an array", "Incident could not
  be created" and more; `5001` is "not found" for a dozen types. A code a
  client can branch on must mean one thing.
- **Version bound to token age.** Two tokens on one account can see different
  APIs, which surprises everyone the first time. Make the version explicit in
  the request.
- **`total: null` that looks like "zero or unknown"**. If counting is opt-in,
  omit the field rather than send `null`.
- **`self` URLs that point at `/api/v1/`** in a v2 response (as in PagerDuty's
  own include example). Every link you return must use the version the caller
  asked for.
- **Custom webhook headers redacted on read but sent in clear on delivery.**
  If they hold secrets, sign instead.

---

## Sources

PagerDuty developer documentation, read 2026-12-29:
[Authentication](https://developer.pagerduty.com/docs/authentication) ·
[Versioning](https://developer.pagerduty.com/docs/versioning) ·
[REST API rate limits](https://developer.pagerduty.com/docs/rest-api-rate-limits) ·
[Pagination](https://developer.pagerduty.com/docs/pagination) ·
[Errors](https://developer.pagerduty.com/docs/errors) ·
[Wrapped entities](https://developer.pagerduty.com/docs/wrapped-entities) ·
[Resource references](https://developer.pagerduty.com/docs/resource-references) ·
[Includes](https://developer.pagerduty.com/docs/includes) ·
[Events API v2 overview](https://developer.pagerduty.com/docs/events-api-v2-overview) ·
[Send an alert event](https://developer.pagerduty.com/docs/send-alert-event) ·
[Webhooks overview](https://developer.pagerduty.com/docs/webhooks-overview) ·
[Verifying signatures](https://developer.pagerduty.com/docs/verifying-signatures)

Not verified: webhook retry schedule and timeout (not on the overview page);
the Events API response body fields beyond the returned `dedup_key`; which
endpoints besides `/audit/records` use cursor paging. The reference example
is copied from PagerDuty's includes page, `/api/v1/` URL and all. Nothing here was checked against the live
API.
