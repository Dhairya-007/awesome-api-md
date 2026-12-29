# API.md — Lemon Squeezy style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Lemon Squeezy
> API: a small storefront-and-subscriptions API built on JSON:API.
>
> **Note:** Lemon Squeezy's own docs say it "is no longer accepting new
> sign-ups and will shut down on March 31, 2027." This file describes the
> *style* — use it for your API, not as advice to integrate with theirs.
>
> **Pick this style when** you want [JSON:API](../jsonapi/API.md) applied to a
> commerce domain with as little ceremony as possible: a hosted checkout,
> customer-facing pre-signed URLs, custom data that flows from checkout to
> webhooks, and test mode as an attribute of every object.
>
> **Do not pick it when** you need idempotency keys, cursor pagination or
> robust webhook retries — the docs read describe none of the first two and
> only three delivery attempts.

## Identity in one line

JSON:API on `/v1`, `page[number]` / `page[size]`, `filter[...]` and
`include=`, integer cents beside `*_formatted` strings, a `test_mode` flag on
every object, and `meta.custom_data` carried from checkout into every
related webhook.

---

## Rules

### Transport and format

- HTTPS only, `https://api.lemonsqueezy.com`, with the major version as the
  first path segment: `/v1/orders`, `/v1/subscriptions`, `/v1/checkouts`.
- Every request carries the JSON:API media type both ways, plus a bearer key:

  ```text
  Accept: application/vnd.api+json
  Content-Type: application/vnd.api+json
  Authorization: Bearer {api_key}
  ```

- Responses are JSON:API documents: top-level `jsonapi`, `links`, `data`
  (and `meta` on lists); each resource has `type`, `id`, `attributes`,
  `relationships` (with `links.related` / `links.self`) and `links`.

### Creating with relationships

- A create sends the resource type, its attributes and its parents as
  relationships, with **string IDs** in the relationship data:

  ```jsonc
  // POST /v1/checkouts
  {
    "data": {
      "type": "checkouts",
      "attributes": {
        "custom_price": 50000,
        "product_options": { "enabled_variants": [1] },
        "checkout_options": { "button_color": "#7047EB" },
        "checkout_data": { "discount_code": "10PERCENTOFF", "custom": { "user_id": 123 } },
        "expires_at": "2022-10-30T15:20:06Z",
        "preview": true
      },
      "relationships": {
        "store":   { "data": { "type": "stores",   "id": "1" } },
        "variant": { "data": { "type": "variants", "id": "1" } }
      }
    }
  }
  ```

- Return the created resource with its own `links.self`. A checkout's `id` is a
  UUID; catalog resources use numeric IDs (serialised as strings in `id`).

### Lists, filters and includes

- `page[size]` (default 10, min 1, max 100) and `page[number]`:
  `GET /v1/orders?page[number]=3&page[size]=100`.
- List `meta.page` gives `currentPage`, `from`, `lastPage`, `perPage`, `to`,
  `total`; `links` gives at least `first` and `last`.
- Filter with `filter[{attribute}]={value}`, several at once:
  `GET /v1/subscriptions?filter[product_id]=2`.
- Embed related resources with `include`: `GET /v1/products/100?include=variants`.
- Sort with a JSON:API `sort` parameter (`sort=-createdAt` appears in the
  pagination links).

### Commerce data

- **Amounts are positive integers in cents**, each paired with a display
  string: `total` and `total_formatted` (`"$9.99"`), `subtotal` and
  `subtotal_formatted`. Clients compute with the integer and show the string
  — nobody reimplements currency formatting.
- Report a normalised amount beside the local one: `total_usd` with
  `currency` and `currency_rate` (`1.0` for USD orders).
- Give orders two identifiers: a UUID `identifier` for systems and an integer
  `order_number`, sequential per store, for humans and receipts.
- Close status vocabularies, lowercase: orders are `pending`, `failed`,
  `paid`, `refunded`, `partial_refund`, `fraudulent`; add a convenience
  boolean (`refunded`) where clients ask the same question repeatedly.
- Put **pre-signed, customer-facing URLs** in a `urls` object
  (`urls.receipt`), so your client never builds an authenticated link itself.
- Timestamps are ISO 8601 strings (`2022-10-14T13:03:37.000000Z`).

### Test mode as data

- Keys are created in test or live mode; a test key sees only test data.
- **Every object carries `test_mode: true|false`**, so a record that leaks
  between environments is identifiable after the fact.

### Errors

- JSON:API `errors` array, each with `detail`, `status` (a string) and
  `title`:

  ```jsonc
  {
    "jsonapi": { "version": "1.0" },
    "errors": [ { "detail": "Unauthenticated.", "status": "401", "title": "Unauthorized" } ]
  }
  ```

- `4xx` for request problems, `5xx` rare and yours.

### Rate limits

- 300 calls per minute; send `X-Ratelimit-Limit` and `X-Ratelimit-Remaining`
  on successful responses; `429` when exceeded.

### Webhooks

- Configure webhooks as API resources (`/v1/webhooks`) with `store_id`, `url`,
  an `events` array, `last_sent_at`, `test_mode`.
- Event names are `snake_case` past tense: `order_created`, `order_refunded`.
- Send `Content-Type: application/json`, `X-Event-Name: order_created`, and
  `X-Signature` — an HMAC-SHA256 hex digest of the raw body with the webhook's
  signing secret. Verify with a timing-safe compare.
- The body is the **JSON:API resource the event is about** — the same shape
  as `GET` — with event metadata in `meta`:

  ```jsonc
  {
    "meta": { "event_name": "order_created", "custom_data": { "user_id": 123 } },
    "data": { "type": "orders", "id": "1", "attributes": { /* ... */ },
              "relationships": { /* ... */ }, "links": { /* ... */ } }
  }
  ```

- **Round-trip the caller's data**: whatever was sent as
  `checkout_data.custom` at checkout arrives as `meta.custom_data` on every
  order, subscription and license-key event that follows. The integrator's
  own user ID comes back without a lookup table.
- Success is `200`. Any other status is retried twice (after 5 and 25
  seconds), then given up.

---

## Recognisable markers

1. `Accept` and `Content-Type: application/vnd.api+json` on every call.
2. `total` in cents beside `total_formatted: "$9.99"`.
3. `test_mode` on every object.
4. `checkout_data.custom` → `meta.custom_data` in webhooks.
5. `X-Event-Name` and `X-Signature` webhook headers.

---

## Do not copy

- **Three delivery attempts in 30 seconds.** A short deploy loses events. Retry
  with backoff over hours or days (compare [Stripe](../stripe/API.md) or
  [Standard Webhooks](../standard-webhooks/API.md)).
- **No timestamp in the signature.** `X-Signature` covers the body only, so a
  captured request can be replayed. Sign `timestamp + body` and reject old
  timestamps.
- **IDs as strings in one place and integers in another.** Relationship
  `id`s are `"1"` while `store_id` and `variant_id` attributes are `1`. Use
  strings everywhere.
- **Page-number pagination with totals.** Fine at storefront scale; it breaks
  on large, changing collections. Offer cursors.
- **`status` as a string in errors.** JSON:API allows it; clients still have to
  parse it. If you control the spec, emit a number.
- **`Content-Type: application/vnd.api+json` required on `GET`.** A body-less
  request has no content type. Require `Accept` alone.

---

## Sources

Lemon Squeezy documentation, read 2026-12-29:
[API overview](https://docs.lemonsqueezy.com/api) ·
[requests](https://docs.lemonsqueezy.com/api/getting-started/requests) ·
[responses](https://docs.lemonsqueezy.com/api/getting-started/responses) ·
[create a checkout](https://docs.lemonsqueezy.com/api/checkouts/create-checkout) ·
[the order object](https://docs.lemonsqueezy.com/api/orders/the-order-object) ·
[the webhook object](https://docs.lemonsqueezy.com/api/webhooks/the-webhook-object) ·
[webhook requests](https://docs.lemonsqueezy.com/help/webhooks/webhook-requests) ·
[signing requests](https://docs.lemonsqueezy.com/help/webhooks/signing-requests)

Not verified: idempotency support (none described on the pages read);
whether lists return `next` / `prev` links (the example shows only `first` and
`last`); the full event-type list; whether errors ever include
`source.pointer`; behaviour of `PATCH` updates; the webhook payload example
above is abridged from the documented structure.
