# API.md — Mollie style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Mollie's v2 API.
>
> **Pick this style when** you want a small, readable payments-shaped API
> with hypermedia that clients can actually use — `_links` to the next page,
> to the hosted checkout, to the docs — and webhooks that cannot be forged
> into fulfilling an unpaid order.
>
> **Do not pick it when** your clients need the full event in the webhook
> to avoid a round trip per event, or when HAL's `_embedded` / `_links`
> envelope would be the only hypermedia in an otherwise plain JSON estate.

## Identity in one line

HAL JSON with `resource` and typed `tr_` / `cst_` IDs, string amounts,
cursor lists that are just a `next` link, webhooks that carry only an ID, and
IETF `RateLimit` headers on every response.

---

## Rules

### URLs, objects and IDs

- One version segment, plural nouns: `https://api.mollie.com/v2/payments`,
  `/v2/payments/{paymentId}/refunds`, `/v2/payments/{paymentId}/captures`.
- Fields are `camelCase`: `redirectUrl`, `webhookUrl`, `profileId`,
  `createdAt`, `expiresAt`, `isCancelable`.
- Every object names its own type in a `resource` field and its environment
  in `mode` (`live` or `test`):

  ```jsonc
  {
    "resource": "payment",
    "id": "tr_5B8cwPMGnU6qLbRvo7qEZo",
    "mode": "live",
    "amount": { "value": "10.00", "currency": "EUR" },
    "description": "Order #12345",
    "status": "open",
    "profileId": "pfl_QkEhN94Ba",
    "createdAt": "2024-03-20T09:13:37+00:00",
    "expiresAt": "2024-03-20T09:28:37+00:00",
    "_links": {
      "self":     { "href": "https://api.mollie.com/v2/payments/tr_5B8cwPMGnU6qLbRvo7qEZo", "type": "application/hal+json" },
      "checkout": { "href": "https://www.mollie.com/checkout/select-method/7UhSN1zuXS", "type": "text/html" }
    }
  }
  ```

- **Prefix every ID with its type** (`tr_` payments, `cst_` customers, `pfl_`
  profiles) and cap IDs at **32 characters including the prefix**. Publishing
  the maximum length lets clients size their columns.
- Dates are `YYYY-MM-DD`; datetimes are ISO 8601 with an offset; locales are
  `xx_XX`. Booleans are JSON booleans in bodies and only the strings `true` /
  `false` in query strings.

### Hypermedia: HAL, with types on every link

- Serve `application/hal+json`. Links live under `_links`, embedded
  collections under `_embedded`.
- Represent every URL as an **object with `href` and `type`**, so a client
  knows whether a link returns JSON (`application/hal+json`) or a page to show
  a human (`text/html`):
  `self`, `checkout`, `dashboard`, `documentation`.
- Put the next human step in the resource: a payment carries the hosted
  `checkout` link the customer must visit.
- In test mode, add links that let the developer drive the state machine
  (Mollie's `changePaymentState`).

### Amounts

- `{ "currency": "EUR", "value": "10.00" }`: `currency` is ISO 4217, `value` is
  a **string** with the exact amount. A string is a decimal that cannot be
  mangled by a float parser — say that this is why.

### Pagination

- Cursor by object ID, not page number. The parameters are `from` (an object
  ID) and `limit` (max 250).
- The envelope is a `count` plus HAL:

  ```jsonc
  {
    "count": 10,
    "_embedded": { "payments": [ /* ... */ ] },
    "_links": {
      "self":          { "href": "https://api.mollie.com/v2/payments?limit=10", "type": "application/hal+json" },
      "previous":      null,
      "next":          { "href": "https://api.mollie.com/v2/payments?from=tr_SDkzMggpvx&limit=10", "type": "application/hal+json" },
      "documentation": { "href": "https://docs.mollie.com/reference/list-payments", "type": "text/html" }
    }
  }
  ```

- `count` is the number **on this page**, not a total.
- `previous: null` on the first page; clients follow `next` until it is null.
- Where order is selectable, `sort=desc` (default) or `sort=asc`.

### Errors

- A flat body that repeats the status, with a link to documentation:

  ```jsonc
  {
    "status": 422,
    "title": "Unprocessable Entity",
    "detail": "<human-readable explanation>",
    "field": "amount",
    "_links": {
      "documentation": { "href": "https://docs.mollie.com/errors", "type": "text/html" }
    }
  }
  ```

- `field` names the offending parameter, mainly on `422`.
- Status codes: `400` unparseable, `401` failed authentication, `403` no
  access, `404` no such object, `405` with an `Allow` header, `409` a
  duplicate call, `410` previously deleted, `415` unsupported encoding, `422`
  anything else wrong with the request, `429` rate limited; `502`/`503`
  unavailable, `504` slow.
- `204` with no body for cancel and delete.

### Idempotency

- `Idempotency-Key` on **all `POST`s**; ignore it on `GET`, `PATCH`, `DELETE`.
  Recommend a UUID v4.
- A replay returns the cached response with **`Idempotent-Replayed: true`**,
  so the client can tell a replay from a fresh result.
- The same key with different parameters or a different endpoint: `400`. A
  second request while the first is still running: `409`.
- Keys live **one hour**. State the window; a short one is fine if it is
  documented.

### Rate limits

- Send IETF-draft `RateLimit-Policy` and `RateLimit` headers on **every**
  response, named per bucket, with a `Retry-After` in integer seconds on `429`:

  ```text
  RateLimit-Policy: "get-v2-payments";q=20;w=3;mollie-burst=60
  RateLimit: "get-v2-payments";r=15;t=2;mollie-burst=60
  ```

- Bucket by merchant, and separately for reads (`GET`, `HEAD`, `OPTIONS`) and
  writes (`POST`, `PUT`, `PATCH`, `DELETE`). Extend the standard with a
  vendor parameter (`mollie-burst`) rather than inventing new headers.

### Authentication and test mode

- `Authorization: Bearer <key>`. **The key's prefix says what it is**:
  `live_...`, `test_...`, `access_...` for organisation-level tokens.
- API keys come in a live/test pair per profile; organisation and OAuth tokens
  instead take a `testmode` parameter. Test data is fully isolated.
- Allow two live keys per profile so rotation has no downtime.
- **Optional request signing**, mandatory once a public key is registered:
  `X-Client-Signature` (Ed25519, Base64) and `X-Client-Signed-At` (ISO 8601
  with milliseconds) over `method\npath\ncanonical-query\nsigned-at\nidempotency-key\nsha256(body)`.
  Invalid or missing signatures are `401`.
- Publish **magic test amounts** that force each failure reason
  (€1,001.00 → `invalid_card_number`, €1,007.00 → `insufficient_funds`, ...).

### Webhooks: send the ID, not the state

- Let each create request carry its own `webhookUrl`.
- `POST` `application/x-www-form-urlencoded` with a single field,
  `id=tr_5B8cwPMGnU6qLbRvo7qEZo`. The receiver **fetches the object** and acts
  on its current status. Mollie's reason: since the status is not in the
  webhook, "fake calls to your webhook will never result in orders being
  processed without being actually paid." No signature is needed for that
  guarantee.
- Success is `200 OK` within 15 seconds. Otherwise retry 10 times with growing
  intervals, over 26 hours.
- Mollie's next-generation webhooks add the alternative: `X-Mollie-Signature:
  sha256=<HMAC-SHA256 of the raw body>`, typed events (`payment.paid`,
  `payout.completed`) with `entityId`, `createdAt`, and the full resource under
  `_embedded.entity`.

---

## Recognisable markers

1. `"resource": "payment"` and `tr_`-prefixed IDs of at most 32 characters.
2. `_links` objects with `href` **and** `type`, including `checkout` and
   `documentation`.
3. Webhooks whose entire body is `id=tr_...`.
4. `Idempotent-Replayed: true` on cached replays.
5. `RateLimit` / `RateLimit-Policy` headers on every response.

---

## Do not copy

- **Two content types for one error shape.** The documented `401` and `422`
  use `application/hal+json`, the `404` `application/json`. Use one — or
  `application/problem+json` ([RFC 9457](../rfc9457/API.md)), which this body
  is already close to.
- **`422` as the catch-all.** "The request failed for another reason" hides
  very different problems. Give each a code.
- **Form-encoded webhooks next to a JSON API.** The ID-only design is sound;
  the encoding is a leftover. Post `{"id": "tr_..."}` as JSON.
- **Two webhook systems with different advice.** Classic for payments,
  next-gen for everything else is a migration in progress. Pick one design for
  a new API.
- **A one-hour idempotency window** is short for batch jobs that retry the
  next morning. Twenty-four hours costs little.

---

## Sources

Mollie documentation, read 2026-12-29:
[common data types](https://docs.mollie.com/reference/common-data-types) ·
[handling errors](https://docs.mollie.com/reference/handling-errors) ·
[pagination](https://docs.mollie.com/reference/pagination) ·
[API idempotency](https://docs.mollie.com/reference/api-idempotency) ·
[rate limiting](https://docs.mollie.com/reference/rate-limiting) ·
[authentication](https://docs.mollie.com/reference/authentication) ·
[testing](https://docs.mollie.com/reference/testing) ·
[request signing](https://docs.mollie.com/reference/request-signing) ·
[webhooks](https://docs.mollie.com/reference/webhooks) ·
[next-gen webhooks](https://docs.mollie.com/reference/webhooks-new) ·
[create payment](https://docs.mollie.com/reference/create-payment) (including
its embedded OpenAPI `securitySchemes` and response example)

Not verified: the default `limit` (the pagination page does not state one);
the full `_links` set on list responses beyond the example; the exact wording
of the `422` example (the error body above uses a placeholder `detail`); the
`self` link `href` values in both examples (the docs elide them, so these are
illustrative); how next-gen webhook retries
differ from classic ones; rate-limit quotas, which Mollie calculates
dynamically per merchant.
