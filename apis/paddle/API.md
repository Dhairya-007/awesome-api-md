# API.md — Paddle style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Paddle Billing
> API.
>
> **Pick this style when** you want a small, regular JSON API where every
> response has the same two-key envelope, every ID is sortable and
> self-describing, and records that matter for accounting are archived
> rather than deleted.
>
> **Do not pick it when** you need request-level idempotency keys or
> rich server-side filtering; Paddle's convention pages document neither
> beyond basic filters.

## Identity in one line

`{ data, meta }` everywhere, `pro_` + 26-character sortable IDs, `after=`
cursors that are just the last ID, `include=` for related entities, archive
instead of delete, and keys whose format reveals environment and kind.

---

## Rules

### Transport and envelope

- JSON in and out: `https://api.paddle.com/customers` with
  `Content-Type: application/json`. Requests mirror responses.
- **Every response body has the same shape**: a `data` object or array, and a
  `meta` object that always contains a `request_id`:

  ```jsonc
  {
    "data": { "id": "pro_01htz88xpr0mm7b3ta2pjkr7w2", "name": "AeroEdit Student", "status": "archived",
              "custom_data": null, "created_at": "2024-04-08T16:22:16.024Z", "updated_at": "2024-04-08T16:22:16.024Z" },
    "meta": { "request_id": "cf40234b-e140-44d1-a83f-7bbdedd88589" }
  }
  ```

- Statuses: `200` for get, list and update; `201` for create; `204` for the
  few deletes. A create **returns every field**, defaults included, so the
  client never needs a follow-up read.
- Update with `PATCH`. `null` clears a nullable field; an omitted field is
  left alone. State the rule exactly that plainly.

### IDs

- A short type prefix plus **26 lowercase alphanumeric characters**, with a
  published regex per type: `^ctm_[a-z\d]{26}$` (customer), `pro_` (product),
  `pri_` (price), `sub_` (subscription), `txn_` (transaction), `evt_`
  (event), `ntf_` (notification).
- Make IDs **lexicographically sortable by creation time**, so ordering by
  `id` is ordering by age and the ID itself can be the cursor.
- Relate entities by ID fields (`product_id`, `customer_id`, `address_id`,
  `transaction_id`).

### Data types

- Datetimes RFC 3339 in UTC: `2024-03-20T15:30:00.00Z`.
- Booleans are JSON booleans only — "Paddle doesn't coerce strings like
  `"true"` or `1`."
- Money is `{ "amount": "3000", "currency_code": "USD" }`: a **string** in the
  lowest denomination (cents, pence).
- Give most entities a `custom_data` object (valid JSON, at least one key)
  returned on reads, lists and webhooks.

### Lists

- `per_page` (most lists default 50, max 200; transactions 30), cursor `after`
  = the ID of the last item seen, sort with `order_by=id[DESC]` (the default)
  or `id[ASC]`.
- Pagination lives in `meta.pagination`:

  ```jsonc
  {
    "data": [ /* ... */ ],
    "meta": {
      "request_id": "...",
      "pagination": {
        "per_page": 50,
        "next": "https://api.paddle.com/customers?after=ctm_01h8441jn5pcwrfhwh78jqt8hk",
        "has_more": true,
        "estimated_total": 100
      }
    }
  }
  ```

- `next` carries **all the original query parameters**, and is returned even
  on the last page so a client can store it and resume polling for new
  records later. Clients loop on `has_more`, not on the presence of `next`.
- To go backwards, flip `order_by` rather than offering a `before` parameter.
- Counts are **estimated and opt-out**: `estimated_total` is exact up to
  100,000, `100001` above that, `-1` when skipped. A `Skip-Count: true` request
  header skips the count query entirely.
- Filters are plain query parameters; arrays are comma-separated
  (`tax_category=standard,saas`); date operators use brackets
  (`created_at[GT]=2024-05-01T00:00:00Z`, `[LT]`, `[LTE]`, `[GTE]`); free text
  uses `search=`.
- A cursor that does not exist is a `request_error`, not an empty page.

### Related entities

- `include=` embeds related entities in one call:
  `GET /prices/{price_id}?include=product` adds a `product` object;
  `GET /products/{product_id}?include=prices` adds a `prices` array.
- Embedded collections are not paginated. Unsupported includes are an error,
  not silently ignored.

### Archive, do not delete

- Financial records and anything that relates to them cannot be deleted.
  **Archive with `PATCH {"status": "archived"}`**; unarchive with
  `"status": "active"`. Archived entities drop out of default list scopes but
  stay readable and linked.
- Cancel instead of delete for lifecycle entities (transactions, subscriptions),
  and say which states block it (a `completed` transaction is changed by an
  adjustment, not cancelled).
- Reserve `DELETE` for the few things that are not records — notification
  destinations, saved payment methods — and say when even those are blocked.

### Errors

- An `error` object replaces `data`; `meta.request_id` stays:

  ```jsonc
  // 400
  {
    "error": {
      "type": "request_error",
      "code": "invalid_field",
      "detail": "Request does not pass validation.",
      "documentation_url": "https://developer.paddle.com/errors/shared/invalid_field",
      "errors": [
        { "field": "active", "message": "must be provided as part of the request" },
        { "field": "description", "message": "maximum length of 256 exceeded. provided value length 653" }
      ]
    },
    "meta": { "request_id": "9346b365-4cad-43a6-b7c1-48ff6a1c7836" }
  }
  ```

- `type` is coarse (`request_error`, `api_error`), `code` is specific
  (`not_found`, `invalid_field`, `forbidden`, `too_many_requests`), and every
  code has its own `documentation_url`. Validation lists every bad field at
  once.

### Versioning

- `Paddle-Version: 1` header, **sequential integers**, current version 1.
  Accounts get the latest as their default; a request header overrides it,
  but never to a version older than the default.
- Webhook destinations pin their own `api_version`, independent of the
  account default.
- Publish the breaking list: removing or renaming fields or endpoints,
  removing functionality, **stricter validation**, changed error handling.

### Authentication and keys

- `Authorization: Bearer pdl_live_apikey_01gtgztp...`. Server keys and
  client-side tokens (`ctkn_`) are separate kinds; client tokens can only open
  checkouts and preview prices.
- **Make the key format machine-checkable**: `pdl_` + `live_`/`sdbx_` +
  `apikey_` + ID + secret, 69 characters, with a published regex. This is what
  lets Paddle run GitHub secret scanning and auto-revoke exposed keys.
- Per-key permissions (`403 forbidden` when missing), expiry by default (90
  days, max one year), optional rotation, and webhooks for `api_key.expiring`
  (seven days before), `api_key.expired`, `api_key_exposure.created`.
- Block browsers with CORS so keys stay server-side.

### Rate limits

- Per IP: 240 requests per minute, 1,000 for price previews; exceeding it
  means a `429 too_many_requests` with `Retry-After` and a 60-second block.
- Add **business limits** where requests have side effects: at most 20
  chargeable updates per subscription per hour, 100 per day, each with its
  own error code.

### Webhooks

- Envelope: `event_id`, `event_type` (`transaction.completed`),
  `occurred_at`, `notification_id`, `data`.
- `Paddle-Signature: ts=1671552777;h1=<hex>`: HMAC-SHA256 over
  `ts + ":" + raw_body` with a per-destination secret. Allow multiple `h1`
  values for rotation; SDKs reject timestamps more than five seconds old.
- Receivers return `200` within five seconds. Live retries: up to 60 attempts
  over about two days, wait `60 × n^1.1` seconds; sandbox: 3 attempts in two
  minutes. Order is not guaranteed — compare `occurred_at`.

---

## Recognisable markers

1. `{ "data": ..., "meta": { "request_id": ... } }` on every response.
2. `ctm_` / `txn_` + 26-character sortable IDs used directly as `after` cursors.
3. `meta.pagination` with `estimated_total` and a `Skip-Count` header.
4. `PATCH {"status": "archived"}` in place of `DELETE`.
5. `pdl_live_apikey_...` keys and `Paddle-Signature: ts=...;h1=...`.

---

## Do not copy

- **Money as a string of minor units.** `"3000"` is neither a number nor a
  decimal. Choose integer minor units or a decimal string with a point, not a
  hybrid.
- **`next` on the last page.** Useful for resuming, confusing everywhere else.
  If you want a resume link, name it something other than `next`.
- **Rate limits per IP.** Customers behind shared egress throttle each other.
  Limit per credential.
- **A five-second webhook deadline** with no idempotency key on your own
  writes. The receiver must enqueue and acknowledge; give it a
  [Standard Webhooks](../standard-webhooks/API.md) signature and an
  `Idempotency-Key` on API writes so its retries are safe.
- **Date operators on one endpoint only.** `[GT]`/`[LT]` work for
  transactions alone. A filter syntax should work everywhere or nowhere.
- **Legacy keys without the prefix.** Keys created before May 2025 are bare
  50-character strings and cannot be scanned. Ship the prefixed format first.

---

## Sources

Paddle documentation, read 2026-12-29:
[authentication](https://developer.paddle.com/api-reference/about/authentication) ·
[data types](https://developer.paddle.com/api-reference/about/data-types) ·
[Paddle IDs](https://developer.paddle.com/api-reference/about/paddle-ids) ·
[success responses](https://developer.paddle.com/api-reference/about/success-responses) ·
[errors](https://developer.paddle.com/api-reference/about/errors) ·
[pagination](https://developer.paddle.com/api-reference/about/pagination) ·
[filter and sort](https://developer.paddle.com/api-reference/about/filter-search-sort) ·
[related entities](https://developer.paddle.com/api-reference/about/include-entities) ·
[delete entities](https://developer.paddle.com/api-reference/about/delete-entities) ·
[custom data](https://developer.paddle.com/api-reference/about/custom-data) ·
[versioning](https://developer.paddle.com/api-reference/about/versioning) ·
[rate limiting](https://developer.paddle.com/api-reference/about/rate-limiting) ·
[handle webhook delivery](https://developer.paddle.com/webhooks/about/respond-to-webhooks) ·
[verify webhook signatures](https://developer.paddle.com/webhooks/about/signature-verification) ·
[transaction.created](https://developer.paddle.com/webhooks/transactions/transaction-created) ·
[llms.txt](https://developer.paddle.com/llms.txt) (Billing vs Classic table)

Not verified: whether any Paddle endpoint accepts an idempotency key (none of
the pages above mention one); the full list of error `type` values; the
encoding of `h1` beyond hex appearance in the example; the `request_id` and
pagination combined in one `meta` (the docs show them in separate examples).
