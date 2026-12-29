# API.md — WooCommerce style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the WooCommerce REST
> API (`wc/v3`), which is built on the WordPress REST API.
>
> **Pick this style when** your API runs inside a self-hosted plugin or
> framework installed on thousands of servers you do not operate — so it must
> work on cheap shared hosting, discover itself at runtime, and degrade
> gracefully when the host strips headers or serves plain HTTP.
>
> **Do not pick it when** you run a single hosted service. Most of the
> accommodations here exist because WooCommerce cannot control the server.

## Identity in one line

A namespaced route under `/wp-json/`, page-numbered lists with totals and a
`Link` header, `create` / `update` / `delete` batch bodies, a
`{ code, message, data: { status } }` error, and webhooks identified entirely
by `X-WC-Webhook-*` headers.

---

## Rules

### Routes, namespaces and discovery

- Mount the API under a **namespace with its version**, inside the host
  framework's API root:

  ```text
  https://example.com/wp-json/wc/v3/orders
  https://example.com/wp-json/wc/v3/products/{id}
  ```

  The namespace (`wc`) keeps the plugin's routes apart from core and other
  plugins; the version (`v3`) is part of the namespace.
- **Make the API self-describing**: `GET /wp-json/wc/v3` returns every route
  with its `methods` and `args` (name, `required`, `type`, `default`,
  `description`). Clients and generators read the schema from the live site
  rather than from docs that may not match the installed version.
- Say what the host must provide. WooCommerce requires pretty permalinks;
  "default permalinks will not work."
- Resources are plural nouns with integer IDs. Read-only fields are marked as
  such in the schema.

### Data formats

- Dates ISO 8601 (`YYYY-MM-DDTHH:MM:SS`), and **every date twice**: in the
  site's timezone (`date_created`) and in GMT (`date_created_gmt`).
- Money is a **string with two decimals**: `"price": "21.99"`,
  `"minimum_amount": "100.00"`.
- Extensible data lives in a `meta_data` array of key/value objects, each
  with its own `id`.
- Every object carries HAL-style `_links` with `self` and `collection`:

  ```jsonc
  "_links": {
    "self":       [ { "href": "https://example.com/wp-json/wc/v3/coupons/719" } ],
    "collection": [ { "href": "https://example.com/wp-json/wc/v3/coupons" } ]
  }
  ```

### Lists

- `page` (1-based) and `per_page` (default 10, configurable by the site
  admin), or `offset`.
- Put totals and navigation in **headers**, leaving the body a plain array:

  ```text
  X-WP-Total: 52
  X-WP-TotalPages: 6
  Link: <https://example.com/wp-json/wc/v3/products?page=2>; rel="next",
        <https://example.com/wp-json/wc/v3/products?page=6>; rel="last"
  ```

  `rel` is one of `next`, `prev`, `first`, `last`. Tell clients to follow the
  links rather than build URLs.
- Filters are plain query parameters: `GET /orders?status=completed`.

### Batch: one body, three verbs

The pattern most worth copying.

- Each resource has a `/batch` route that takes **creates, updates and deletes
  in one request**:

  ```jsonc
  // POST /wp-json/wc/v3/coupons/batch
  {
    "create": [ { "code": "20off", "discount_type": "percent", "amount": "20" } ],
    "update": [ { "id": 719, "minimum_amount": "50.00" } ],
    "delete": [ 720 ]
  }
  ```

  Creates carry full objects, updates carry `id` plus changed fields, deletes
  carry bare IDs.
- Cap the batch and say so: "limited to up to 100 objects to be created,
  updated or deleted."
- Accept `POST`, `PUT` and `PATCH` on the batch route.

### Deletes: trash first

- `DELETE /coupons/{id}` moves to trash where the resource supports it;
  `?force=true` bypasses trash and deletes permanently. Make the destructive
  option explicit and default it to `false`.

### Errors

- Every error has the same three keys, with the HTTP status repeated inside
  `data`:

  ```jsonc
  // 404
  {
    "code": "woocommerce_rest_term_invalid",
    "message": "Resource doesn't exist.",
    "data": { "status": 404 }
  }
  ```

- **Prefix `code` with the component that raised it**: the framework says
  `rest_no_route`; the plugin says `woocommerce_rest_...`. A client can tell at
  once whether the route is missing or the plugin rejected the request.
- `data` is an object so it can carry more than the status when needed.
- Statuses: `400` invalid request (including an unsupported method), `401`
  authentication or permission, `404` missing, `500` server error.

### Authentication that works on any host

- Over **HTTPS**: HTTP Basic with the consumer key as username and the
  consumer secret as password.
- If the server does not pass the `Authorization` header through (common on
  shared hosting), accept `consumer_key` and `consumer_secret` as query
  parameters — over HTTPS only.
- Over plain **HTTP**: require OAuth 1.0a "one-legged" signatures
  (HMAC-SHA1 or HMAC-SHA256 only), with timestamps accepted inside a 15-minute
  window, so credentials are never sent in the clear.

### Webhooks

- Topics are `resource.event`: `order.created`, `order.updated`,
  `product.deleted`, `coupon.created`. Allow custom topics that map to a single
  internal hook (`action.woocommerce_add_to_cart`).
- The payload **is the resource exactly as the REST API returns it**, so one
  parser serves both.
- Describe the delivery in headers:

  ```text
  X-WC-Webhook-Source: http://example.com/
  X-WC-Webhook-Topic: order.updated
  X-WC-Webhook-Resource: order
  X-WC-Webhook-Event: updated
  X-WC-Webhook-Signature: <base64 HMAC-SHA256 of the payload>
  X-WC-Webhook-ID: <webhook id>
  X-WC-Webhook-Delivery-ID: <delivery log id>
  ```

- Log every delivery (duration, request, response) where the site owner can
  read it.
- After **5 consecutive non-`2xx` responses**, disable the webhook; re-enable
  through the API.

---

## Recognisable markers

1. `/wp-json/wc/v3/...` and a discoverable route index at the namespace root.
2. `X-WP-Total`, `X-WP-TotalPages` and a `Link` header on lists.
3. `{ "create": [...], "update": [...], "delete": [...] }` batch bodies.
4. `{ "code": "woocommerce_rest_...", "message", "data": { "status" } }`.
5. `X-WC-Webhook-Topic` / `X-WC-Webhook-Signature` headers.

---

## Do not copy

- **Credentials in the query string.** It is a workaround for hosts that drop
  `Authorization`, and it puts secrets in access logs. If you control the
  server, accept headers only.
- **OAuth 1.0a over HTTP.** Signing exists because HTTPS was not guaranteed.
  Require TLS instead.
- **`400` for an unsupported method.** That is `405` with an `Allow` header.
- **Every date in two timezones.** `date_created` in site time invites bugs;
  send UTC with an offset once.
- **A delivery ID that is a comment ID.** `X-WC-Webhook-Delivery-ID` is a log
  record, not an idempotency key for the event. Give each event a stable ID
  that survives redelivery.
- **Disabling a webhook after five consecutive failures.** Unless those
  attempts are spread over hours, five failures can be a two-minute outage.
  Publish a backoff schedule and give up only after it is exhausted.

---

## Sources

WooCommerce REST API documentation, read 2026-12-29:
[REST API docs (v3)](https://woocommerce.github.io/woocommerce-rest-api-docs/) —
sections read: Introduction, Requirements, Authentication (over HTTPS, over
HTTP / OAuth 1.0a), Pagination and Link header, Errors, Parameters, Index
(route discovery), Coupons (delete, batch update), Products (example
response), Webhooks (topics, delivery/payload, logging)

Not verified: the maximum `per_page` value; whether batch responses report
per-item errors and in what shape; a webhook retry schedule before the
five-failure cutoff; `_method` / `X-HTTP-Method-Override` support (inherited
from WordPress, not stated on this page); the `X-WP-Total` value and `rel="last"`
page number in the example (illustrative).
