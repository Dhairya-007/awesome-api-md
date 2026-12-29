# API.md — Square style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Square's Connect v2
> API.
>
> **Pick this style when** you serve point-of-sale, inventory and catalog
> data — many related objects that clients create in bulk, search with rich
> filters, and edit from several devices at once — and you want idempotency
> and concurrency control to be part of the request body rather than
> transport-level ceremony.
>
> **Do not pick it when** your clients live behind HTTP caches or proxies that
> expect `GET` for reads and headers for metadata. Square puts a great deal
> in the body.

## Identity in one line

`POST .../search` with a query object, an `idempotency_key` in the body, a
`version` field for optimistic concurrency, a `Square-Version` date header,
and an `errors` array that can appear even on a `200`.

---

## Rules

### URLs and the request body

- Everything lives under one major path segment: `https://connect.squareup.com/v2/...`.
  Sandbox is a separate host: `connect.squareupsandbox.com`.
- Plain CRUD on nouns: `POST /v2/payments`, `GET /v2/payments`,
  `POST /v2/payments/{payment_id}/complete`.
- **Search is a `POST` to `/search`** with a structured query in the body, not
  a pile of query parameters:

  ```jsonc
  // POST /v2/customers/search
  {
    "query": {
      "filter": { "email_address": { "fuzzy": "example.com" } },
      "sort":   { "field": "CREATED_AT", "order": "ASC" }
    },
    "limit": 100,
    "count": true
  }
  ```

  Square does this for orders, invoices, catalog, loyalty, bookings and
  labour. Use it when filters nest; keep `GET` with query parameters for
  simple listing.
- **Batch endpoints are named as such**: `/v2/catalog/batch-upsert`,
  `/v2/catalog/batch-retrieve`, `/v2/orders/batch-retrieve`. Each is a
  distinct operation, not an overload of the single-object endpoint.
- Wrap the response in a key named after the type: `{ "payment": {...} }`,
  `{ "customers": [...] }`. The `errors` array sits beside it.

### Idempotency in the body

- Every create/charge request carries a required `idempotency_key` **field**
  (CreatePayment: 1–45 characters). Recommend a UUID per language
  (`crypto.randomUUID`, `uuid`, `UUID.randomUUID`, `Guid.NewGuid`).
- The same key with the same request returns the first successful response;
  the payment is not taken twice.
- The same key with **different** parameters is an error
  (`IDEMPOTENCY_KEY_REUSED`). Do not silently replay a request that is not the
  original.
- Batch requests take one key for the whole batch.

### Client-assigned temporary IDs in batches

- When a batch creates objects that refer to each other, let the client name
  them with a **temporary ID starting with `#`**, and reference those names
  within the same request:

  ```jsonc
  { "idempotency_key": "e3c8...",
    "batches": [{ "objects": [
      { "type": "ITEM", "id": "#coffee",
        "item_data": { "name": "Coffee", "variations": [
          { "type": "ITEM_VARIATION", "id": "#coffee-small",
            "item_variation_data": { "item_id": "#coffee", "name": "Small" } } ] } }
    ] }] }
  ```

- Return an `id_mappings` array of `{ client_object_id, object_id }` so the
  client can swap its placeholders for permanent IDs. This is the cleanest way
  to create a graph in one atomic call.

### Optimistic concurrency

- Give mutable, shared objects an integer `version` field that starts at `0`
  and increments on every successful update.
- On update, the client sends the `version` it last read. A stale version fails
  with a version-mismatch error; the client re-fetches and retries.
- Document which objects support it. Square's `Customer` and catalog objects
  do; not every API does.

### Pagination

- One field in both directions: `cursor`. On `GET`, it is a query parameter;
  on `POST` search, a body field. `limit` sets the page size (often max 100).
- The last page has **no `cursor`**. That absence is the only end-of-list
  signal.
- **Cursors expire after 5 minutes.** State a lifetime for yours so nobody
  stores one overnight.
- Make totals opt-in: `"count": true` adds a `count` field; the default is
  `false`.

### Money

- `Money` is `{ "amount": 400, "currency": "USD" }`: `amount` is an `int64` in
  the currency's smallest denomination, `currency` an ISO 4217 code.
- Allow negative amounts, and let each field's description define what the
  sign means (refund, discount, adjustment).
- Reject non-integers with a specific code (`EXPECTED_INTEGER`) rather than a
  generic validation error.
- Name money fields with a `_money` suffix (`amount_money`), so the type is
  obvious from the name.

### Errors

- Always an array, because one request can fail in several places:

  ```jsonc
  {
    "errors": [
      { "category": "AUTHENTICATION_ERROR",
        "code": "UNAUTHORIZED",
        "detail": "This request could not be authorized." }
    ]
  }
  ```

- `category` is a short closed set: `API_ERROR`, `AUTHENTICATION_ERROR`,
  `INVALID_REQUEST_ERROR`, `RATE_LIMIT_ERROR`, `PAYMENT_METHOD_ERROR`,
  `REFUND_ERROR`, `MERCHANT_SUBSCRIPTION_ERROR`, `EXTERNAL_VENDOR_ERROR`.
  `code` is the specific cause; `detail` is for developers; `field` names the
  offending request field.
- With several errors, the HTTP status is that of the **first**.
- `401` for `UNAUTHORIZED`, `ACCESS_TOKEN_EXPIRED`, `ACCESS_TOKEN_REVOKED`,
  `CLIENT_DISABLED`; `403` for `FORBIDDEN`, `INSUFFICIENT_SCOPES`; `429` for
  `RATE_LIMITED`, retried with exponential backoff and jitter.
- Bulk endpoints may return per-operation `errors` inside a `200`. Document
  exactly which endpoints do this.

### Versioning

- Pin with a `Square-Version: YYYY-MM-DD` header; the date is the release date.
- Every application has a **default version** set in the developer console; a
  request without the header uses it.
- Breaking changes (new required fields, renamed or reshaped fields,
  retirements) ship only in a new version. New endpoints and optional fields
  are non-breaking.
- Label each API's lifecycle: Beta, GA, Deprecated, Retired.

### Payment state

- Let one call either charge or only authorise. A `Payment` reports `APPROVED`
  (authorised, funds held), `COMPLETED`, `FAILED` or `CANCELED`; an approved
  payment is finished with `POST /v2/payments/{payment_id}/complete` or voided
  with a cancel call, and carries a `delay_duration` such as `"PT168H"`
  (ISO 8601 duration).

### Webhooks

- The envelope is `merchant_id`, `type` (`customer.created`), `event_id` (a
  UUID), `created_at` (RFC 3339) and `data` with `type`, `id` and `object` —
  the object as it was when the event fired.
- Sign with HMAC-SHA256 over the **notification URL plus the raw body**, in the
  `x-square-hmacsha256-signature` header. Including the URL means a signature
  replayed at another endpoint fails.
- Receivers answer `2xx` within 10 seconds. Otherwise retry with growing gaps
  for up to 24 hours (11 attempts), then discard.
- Delivery is at-least-once and unordered: dedupe on `event_id`.

---

## Recognisable markers

1. `POST /v2/<resource>/search` with a `query.filter` / `query.sort` body.
2. `idempotency_key` as a required body field.
3. `#`-prefixed temporary IDs and `id_mappings` in batch upserts.
4. `errors: [{ category, code, detail, field }]`, even inside `200`s on bulk
   calls.
5. `Square-Version: YYYY-MM-DD` plus a `version` integer on shared objects.

---

## Do not copy

- **Errors inside a `200`.** Partial success on bulk endpoints means every
  client must inspect the body of a success. If you need partial success,
  return `207` or a per-item status array that is *named* as results, not
  `errors` beside `objects`.
- **Search as `POST`.** It makes reads uncacheable and unsafe to retry by
  intermediaries. If your filters fit in a query string, use `GET`; if they do
  not, consider the `QUERY` method or a saved-search resource.
- **Idempotency in the body.** It works, but it means each endpoint documents
  the key separately (and with different length limits). A single
  `Idempotency-Key` header applies uniformly to every write.
- **Two version concepts in one request.** `/v2` in the path and a date in
  `Square-Version` both claim to be "the version." Use one.
- **A five-minute cursor.** It forces clients to page through a whole result
  set in one sitting. Give cursors a lifetime measured in hours, or make them
  stateless.

---

## Sources

Square documentation, read 2026-12-29:
[idempotency](https://developer.squareup.com/docs/build-basics/common-api-patterns/idempotency) ·
[pagination](https://developer.squareup.com/docs/build-basics/common-api-patterns/pagination) ·
[optimistic concurrency](https://developer.squareup.com/docs/build-basics/common-api-patterns/optimistic-concurrency) ·
[handling errors](https://developer.squareup.com/docs/build-basics/handling-errors) ·
[ErrorCategory](https://developer.squareup.com/reference/square/objects/ErrorCategory) ·
[versioning overview](https://developer.squareup.com/docs/build-basics/versioning-overview) ·
[monetary amounts](https://developer.squareup.com/docs/build-basics/common-data-types/working-with-monetary-amounts) ·
[card payments](https://developer.squareup.com/docs/payments-api/take-payments/card-payments) ·
[SearchCustomers](https://developer.squareup.com/reference/square/customers-api/search-customers) ·
[webhooks overview](https://developer.squareup.com/docs/webhooks/overview) ·
[build with webhooks](https://developer.squareup.com/docs/webhooks/build-with-webhooks) ·
[validate notifications](https://developer.squareup.com/docs/webhooks/step3validate) ·
[OpenAPI spec](https://github.com/square/connect-api-specification) (`api.json`:
`CreatePaymentRequest.idempotency_key` length, `Money`, `CatalogObject.id`,
`CatalogIdMapping`, `ErrorCode`, path list)

Not verified: the CreatePayment reference page did not render, so the
idempotency key length comes from the OpenAPI spec; the monetary-amounts guide
appeared to show `currency_code` while the spec's `Money` uses `currency` (this
file follows the spec); `VERSION_MISMATCH` is named in the concurrency guide but
is absent from the spec's `ErrorCode` enum, so the exact code and HTTP status of
a stale update are unconfirmed; the HTTP status for `IDEMPOTENCY_KEY_REUSED`;
the order in which the webhook URL and body are concatenated, and the
signature's encoding; how long idempotency keys are retained; the filter and
catalog bodies above are illustrative shapes built from the documented field
names.
