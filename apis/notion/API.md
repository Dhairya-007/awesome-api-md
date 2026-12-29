# API.md — Notion style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Notion API.
>
> **Pick this style when** your content is a tree of typed blocks and
> properties, access is granted object by object (a connection only sees what
> a user shared with it), and you want a date-pinned version header that every
> request must send.
>
> **Do not pick it when** you need rich webhook payloads that carry the changed
> data. Notion's events are signals; the receiver always calls back.

## Identity in one line

A required `Notion-Version` date header, `object` on every resource, the
`"type": "x", "x": {...}` discriminator pattern, `start_cursor`/`next_cursor`
lists, and errors with a stable `code` plus `additional_data` that tells you
whether to retry.

---

## Rules

### Requests

- One host, a `v1` that never changes: `https://api.notion.com/v1/...`. The
  `v1` is not the version — the header is.
- Require two headers on every request:

  ```http
  Authorization: Bearer ntn_...
  Notion-Version: 2026-12-01
  ```

  A request without `Notion-Version` fails with `400 missing_version`. No
  default, no surprise upgrade.
- JSON bodies with `Content-Type: application/json`; multipart only for file
  uploads.
- Field names are `snake_case`. Dates and timestamps are ISO 8601
  (`2026-03-11`, `2026-03-11T09:30:00.000Z`).
- Accept UUIDs **with or without dashes** for page and database IDs. Users
  copy them from URLs where the dashes are gone.
- To clear a value, send `null`.

### Objects

- Every resource carries `object` (`"page"`, `"user"`, `"list"`, `"error"`).
- Polymorphic values use **a `type` field plus a key of the same name**
  holding the type-specific payload:

  ```json
  "Description": {
    "type": "rich_text",
    "rich_text": [ ]
  }
  ```

  A client reads `type`, then reads the key it names. Adding a new type adds a
  new key and breaks nobody's parsing of the old ones.
- Only record identifiers (page, database, user, block IDs) are guaranteed
  stable UUIDs. Say so. Everything else — cursors, request IDs, generated
  `url`s — is opaque and may change shape.

### Versioning

- Name versions by release date and pin them **per request** with
  `Notion-Version`.
- Cut a new version only for backwards-incompatible changes, such as renaming a
  property type (`text` → `rich_text` in `2021-05-13`).
- Ship **additive changes to every version at once**, old ones included:
  new endpoints, new optional parameters, new response fields. Tell clients to
  ignore unknown fields, because pinning does not delay them.
- List what you consider compatible and keep the list public: additive changes,
  link-format changes, opaque-ID format changes, error **message** rewording
  (never `code`), rate-limit changes, ordering where none is promised.
- Offer opt-in betas in a second header: `Notion-Beta: <name>-<YYYY-MM-DD>`,
  comma-separated for several. Reject unknown, malformed, duplicate or retired
  revisions with `400 invalid_beta` naming the current flag. When a beta goes
  GA, accept and ignore the old flag for a grace period.

### Pagination

- Request: `start_cursor` (omit on the first call) and `page_size` (default
  100, 1–100). In the query string for `GET`; **in the body** for `POST`
  search and query endpoints.
- Response:

  ```json
  { "object": "list", "type": "block", "results": [ ], "has_more": true, "next_cursor": "..." }
  ```

- A page may hold fewer items than requested even when more remain; read
  `has_more`, never the count.
- Keep filters and sort identical between pages. Pass `next_cursor` back
  verbatim — "do not parse, validate, or store cursors".

### Errors

- One envelope with a stable `code`:

  ```json
  {
    "object": "error",
    "status": 503,
    "code": "service_unavailable",
    "message": "The change was saved, but the response could not be built in time. Read the object again instead of repeating the write.",
    "additional_data": {
      "retry_guidance": ["Read the object again to confirm the saved change.", "Do not repeat the write."]
    }
  }
  ```

- Return `request_id` where available, for support.
- The codes, by status:

  | Status | `code` |
  |---|---|
  | `400` | `invalid_json`, `invalid_request_url`, `invalid_request`, `invalid_grant`, `validation_error`, `missing_version`, `invalid_beta` |
  | `401` | `unauthorized` |
  | `403` | `restricted_resource` |
  | `404` | `object_not_found` |
  | `409` | `conflict_error` |
  | `429` | `rate_limited` |
  | `500` | `internal_server_error` |
  | `502` | `bad_gateway` |
  | `503` | `service_unavailable`, `database_connection_unavailable` |
  | `504` | `gateway_timeout` |
  | `529` | `service_overload` |

- Return **`404 object_not_found`** both when an object does not exist and when
  it has not been shared with the connection — and say which connection in the
  message ("Make sure the relevant pages and databases are shared with your
  connection").
- **Tell the client when a failed write actually succeeded.** If a write
  commits but the response times out, return `503` with `retry_guidance` and,
  for creates, `additional_data.committed_resource_id` (for appended blocks,
  `committed_child_ids` too). This is the honest answer to "should I retry?"
  for an API without idempotency keys.
- Fail oversized input with `400 validation_error` and a specific message.
  Publish the limits: 2,000 characters per rich-text `text.content` and per
  URL, 100 elements per block array, 1,000 blocks and 500 KB per payload.

### Rate limits

- Limit per connection (180 requests per minute on most plans, 600 on
  Business and Enterprise) **and** per workspace across all connections, plus
  per-endpoint limits for expensive queries.
- Return `429 rate_limited` with an integer `Retry-After`, and say which limit
  fired in `additional_data.rate_limit_reason`
  (`public_api_request_rate_limit`, `public_api_space_request_rate_limit`,
  `public_api_endpoint_rate_limit`, ..., and `public_api_request_blocked`,
  which retrying will not fix).
- Repeat the wait in the body as `additional_data.retry_after` for clients that
  cannot read headers.
- Publish a retry policy, not just a limit: retry `429` and `529`; retry
  `500`/`502`/`503`/`504` only for `GET` and `DELETE`; check `retry_guidance`
  before retrying a write.

### Webhooks

- Verify the endpoint at subscription time by POSTing a `verification_token`
  the owner must paste back. That token is also the signing key.
- Sign every event: `X-Notion-Signature: sha256=<hex HMAC-SHA256 of the raw body>`.
- Send **thin events**: an envelope with `id`, `timestamp`, `workspace_id`,
  `subscription_id`, `integration_id`, `type` (`page.created`), `authors`,
  `attempt_number` (1–8), `api_version`, and `entity: { id, type }`. Receivers
  fetch the current state rather than trusting a possibly stale payload.
- Aggregate noisy events (`page.content_updated`) over a short window instead
  of sending one per keystroke.
- Retry up to 8 times with exponential backoff, the last about 24 hours after
  the event. Promise no ordering; tell receivers to order by `timestamp`.

---

## Recognisable markers

1. `Notion-Version: 2026-12-01` required on every request.
2. `"type": "rich_text", "rich_text": [...]` — the self-naming discriminator.
3. `"object": "list"` with `has_more` and `next_cursor`.
4. `additional_data.retry_guidance` and `committed_resource_id` on a `503`.
5. `404 object_not_found` that means "not shared with this connection".

---

## Do not copy

- **`529`.** A non-standard status for "overloaded". Generic clients and
  proxies do not know it. Use `503` with `Retry-After`.
- **No idempotency keys.** Notion's `retry_guidance` exists because a client
  cannot otherwise tell whether a timed-out write happened. Accept an
  `Idempotency-Key` (see [`stripe`](../stripe/API.md)) and the guidance becomes
  "retry".
- **Signing with a token that was sent in the clear.** The `verification_token`
  travels in the first POST body and then becomes the HMAC key. Issue the
  signing secret out of band, in the subscription UI or API response.
- **No timestamp in the signature.** `X-Notion-Signature` covers only the body,
  so a captured event can be replayed. Sign a timestamp as well.
- **Webhook URLs that cannot be changed after verification.** Notion requires
  delete and recreate. Let owners change the URL and re-verify.
- **`additional_data.retry_after` as a string of seconds** beside an integer
  `Retry-After` header. If you mirror a header in the body, keep its type.

---

## Sources

Notion developer documentation, read 2026-12-29:
[Introduction (headers, JSON conventions)](https://developers.notion.com/reference/intro) ·
[Status codes](https://developers.notion.com/reference/status-codes) ·
[Pagination](https://developers.notion.com/reference/pagination) ·
[Versioning](https://developers.notion.com/reference/versioning) ·
[Request limits](https://developers.notion.com/reference/request-limits) ·
[Webhooks](https://developers.notion.com/reference/webhooks) ·
[Webhook event types and delivery](https://developers.notion.com/reference/webhooks-events-delivery)

Not verified: whether `request_id` is a top-level error field (the status-codes
page mentions it without showing its position); the per-workspace limit's
numbers; whether webhook deliveries carry headers other than
`X-Notion-Signature`. The delivery page says "at-most-once" while describing
retries, which reads like at-least-once — treat duplicates as possible.
Nothing here was checked against the live API.
