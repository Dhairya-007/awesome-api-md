# API.md — Heroku Platform API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Heroku Platform
> API.
>
> **Pick this style when** your API is described by a machine-readable schema
> that is the source of truth, when different resources mature at different
> speeds, and when you want paging, sorting and caching done entirely with HTTP
> headers so bodies stay plain resources.
>
> **Do not pick it when** your clients are browsers or low-code tools that
> cannot set `Range` or `Accept` headers easily.

## Identity in one line

`Accept: application/vnd.heroku+json; version=3` on every call, a
`stability` level per resource with notice periods attached, `Range` /
`Next-Range` / `206` paging, `ETag` on every response, and errors as
`{ id, message, url }`.

---

## Rules

### Versioning by media type

- Require the version in `Accept` on every request:

  ```http
  Accept: application/vnd.heroku+json; version=3
  ```

  A request without it fails with `406 not_acceptable` and a message telling
  the client exactly which header to send.
- Keep the path unversioned (`https://api.heroku.com/apps`). A future major
  may add, drop or rename resources; inspect its schema to find out.
- Sub-APIs may take a variant: the webhooks endpoints require
  `Accept: application/vnd.heroku+json; version=3.webhooks`.

### Stability per resource, with notice periods

The idea worth copying. Tag every resource in the schema with one of three
stability levels, and attach **numbers** to each:

| Stability | Disruptive changes | Kept after deprecation |
|---|---|---|
| `prototype` | one week's notice | at least one month |
| `development` | one month's notice | at least six months |
| `production` | three months' notice | at least twelve months |

- Compatible changes (new resources, methods, attributes; doc changes;
  changes to undocumented behaviour) and emergency changes (legal, security,
  spec violations) may ship without notice at any level.
- A resource has exactly **one** stability per API version; breaking a
  `production` resource means a new version.
- Mark deprecation in the schema with a `deprecated_at` date. When a resource
  is fully deactivated, return `410 Gone` for every request.
- Announce all changes in one changelog.

### A schema as the contract

- Publish the whole API as JSON Schema at a well-known URL:
  `GET https://api.heroku.com/schema` (with the `Accept` header), describing
  resources, URLs, representations and operations. Generate docs and clients
  from it.
- Define the shared custom types once: `date-time` (ISO 8601) and `uuid`
  (8-4-4-4-12).

### Identifiers

- Every resource has a UUID `id`. Also accept the human attribute where it is
  unique — an app by `name` or `id` — and recommend `id` "to avoid ambiguity".
- Embed related resources as small objects with `id` and a readable attribute:
  `"region": { "id": "7044c05a-...", "name": "us" }`.

### Methods

- `GET` lists and reads, `HEAD` returns metadata, `POST` creates, `PATCH`
  updates, `DELETE` destroys. No `PUT`.
- Support `X-Http-Method-Override: PATCH` on a `POST` for clients that cannot
  send every method.
- JSON bodies for all parameters. Attributes not listed as parameters are
  immutable.

### Paging with `Range`

- Every list response carries `Content-Range`. A truncated list returns
  **`206 Partial Content`** with `Next-Range`; the client repeats the request
  with `Range` set to that value.
- Page size, sort key and order all live in the `Range` header:

  ```http
  Range: id ..; max=10;
  Range: name ..; order=desc,max=10;
  ```

  Default size 200, maximum 1,000. Default sort `id`, ascending.
- Advertise the sortable properties in `Accept-Ranges` (`Accept-Ranges: id, name`).
- An invalid range is `416 requested_range_not_satisfiable`.

### Caching and concurrency

- Send an `ETag` on **all** responses. `If-None-Match` gets `304 Not Modified`
  with an empty body.
- `If-Match` on a write gets `412 Precondition Failed` if the resource changed.

### Errors

- Return a body with a stable string `id`, a user-facing `message`, and a
  `url` to the docs where relevant:

  ```json
  {
    "id": "rate_limit",
    "message": "Your account reached the API rate limit\nPlease wait a few minutes before making new requests",
    "url": "https://devcenter.heroku.com/articles/platform-api-reference#rate-limits"
  }
  ```

- Pair each client-error status with documented ids:

  | Status | `id` |
  |---|---|
  | `400` | `bad_request` |
  | `401` | `unauthorized` |
  | `402` | `delinquent` |
  | `403` | `forbidden`, `suspended` |
  | `404` | `not_found` |
  | `406` | `not_acceptable` |
  | `409` | `conflict` |
  | `410` | `gone` |
  | `416` | `requested_range_not_satisfiable` |
  | `422` | `invalid_params`, `verification_needed` |
  | `429` | `rate_limit` |

- Return `Request-Id` on every response and ask for it in support requests.
- Do not escape text fields; tell clients that escaping is their job.

### Rate limits

- Use a token bucket per account: at most 4,500 tokens, refilled at about 75
  per minute. Report the balance in `RateLimit-Remaining`.
- Provide a rate-limit endpoint whose calls do not count against the limit.

### Webhooks

- Subscribe per app with an `include` (`api:dyno`) and a delivery `level`:
  `notify` (no retries) or `sync` (retry until success or a limit).
- Sign with `Heroku-Webhook-Hmac-SHA256` (base64). The secret is shown once at
  creation and can be rotated.
- Deliver an envelope with `action`, `actor`, `resource`, `data`,
  **`previous_data`**, `version` (the media type used to render `data`) and
  `webhook_metadata` (`attempt.id`, `delivery.id`, `event.id`, `webhook.id`).
- **Deliver in order**: while one notification is being retried, later ones
  wait. Retry for at most 72 hours; delete hooks that fail continuously, with
  an email warning after a week.

---

## Recognisable markers

1. `Accept: application/vnd.heroku+json; version=3`.
2. `prototype` / `development` / `production` stability with notice periods.
3. `Range: name ..; order=desc,max=10;` and `206` with `Next-Range`.
4. `{ "id": "rate_limit", "message": ..., "url": ... }`.
5. `GET /schema` — the API's own JSON Schema.

---

## Do not copy

- **Paging only in headers.** `Range` for collections is elegant and nearly
  invisible: many HTTP clients, browsers and proxies handle custom `Range`
  units badly, and `206` is easily mistaken for a byte-range response. Offer a
  cursor in the query string as well.
- **A version header that is mandatory and has no default.** `406` for a
  missing `Accept` breaks every quick `curl`. Default to the oldest supported
  version and say so in a response header.
- **`X-Http-Method-Override`.** It lets a `POST` become a `DELETE` through any
  intermediary that forwards headers. Support the real methods.
- **Escaping left to the client.** "Those fields will not be escaped" is
  honest, but output encoding belongs to whoever renders. Say so, and never
  echo unescaped values in error messages.
- **Ordered webhook delivery that blocks the queue.** One failing notification
  delays every later one for up to 72 hours. Deliver independently and give
  each event a sequence number so receivers can reorder.
- **A newline inside `message`.** `"...rate limit\nPlease wait..."` will be
  rendered literally somewhere. Keep messages single-line.

---

## Sources

Heroku Dev Center, read 2026-12-29:
[Platform API reference (overview: auth, caching, clients, schema, errors, methods, ranges, rate limits, statuses)](https://devcenter.heroku.com/articles/platform-api-reference) ·
[API compatibility policy (stability levels, deprecation, versions)](https://devcenter.heroku.com/articles/api-compatibility-policy) ·
[App webhooks (levels, signature, retries, envelope)](https://devcenter.heroku.com/articles/app-webhooks)

Not verified: how `Heroku-Webhook-Hmac-SHA256` is computed beyond "base64
HMAC-SHA256 with the shared secret" (the sample signature is base64; the
verification code sample was not read in full); whether `sequence` in the
webhook envelope is ever populated (the sample shows `null`). Nothing here was
checked against the live API.
