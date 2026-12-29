# API.md — BigCommerce style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like BigCommerce's REST
> Management API (v3).
>
> **Pick this style when** you host many tenants' catalogues, apps from
> third parties share each tenant's quota, and integrators (ERPs, PIMs) need
> to pull large collections with expressive filters, sparse fieldsets and
> embedded sub-resources in as few calls as possible.
>
> **Do not pick it when** you can design cleanly from scratch and want one
> error format. BigCommerce carries v2 and v3 side by side, with different
> envelopes.

## Identity in one line

`/stores/{store_hash}/v3/...` with `X-Auth-Token`, `{ data, meta }` with a
full `meta.pagination` object, `attribute:operator=value` filters,
`include` / `include_fields` / `exclude_fields`, and millisecond rate-limit
headers on a shared per-store quota.

---

## Rules

### URLs and tenancy

- Put the tenant in the path, then the API version, then the resource:

  ```text
  https://api.bigcommerce.com/stores/{store_hash}/v3/catalog/products
  https://api.bigcommerce.com/stores/{store_hash}/v3/catalog/categories/{category_id}
  ```

  `store_hash` is the permanent ID of the store.
- Group resources by domain under the version: `/v3/catalog/...`,
  `/v3/content/...`, `/v3/customers`.
- Retire versions **per resource**, publicly: keep a deprecations table
  (`/v2/products` → Catalog V3 Products, `/v2/customers` → Customers V3) and a
  separate sunsets table, including removed **properties** and their
  replacements (`is_enabled` → `status` on Channels).

### Authentication and context

- Server-to-server calls authenticate with `X-Auth-Token: <access_token>`;
  tokens come from API accounts or OAuth app installs and carry scopes per
  resource (`store_v2_products`, `store_v2_products_read_only`).
- Say for every API which **context** it runs in — server, storefront, or app
  server — and which credential that context uses. BigCommerce's table maps
  each API to one row.
- Retire headers you no longer need explicitly: `X-Auth-Client` is "no longer
  required for any requests."
- Ask clients for a `User-Agent` that identifies the integration, and accept
  an `X-Correlation-Id` (8-4-4-4-12 UUID) to tie related storefront requests
  together.

### Responses

- Wrap v3 responses as `{ "data": ..., "meta": ... }`; `meta` is `{}` when
  there is nothing to say.
- Lists carry a full pagination block:

  ```jsonc
  {
    "data": [ { "id": 77, "name": "Red printed scarf", "price": 12 } ],
    "meta": {
      "pagination": {
        "total": 36,
        "count": 36,
        "per_page": 50,
        "current_page": 1,
        "total_pages": 1,
        "links": { "previous": "...", "current": "?page=1&limit=50", "next": "..." }
      }
    }
  }
  ```

- Page with `page` and `limit` (default 50, max 250). Exceeding the maximum
  is a `413`.
- Statuses: `200` for `GET`/`PUT`, `201` + `Location` for `POST`, `202` when the
  request only scheduled a task, `204` for `DELETE`, **`207` Multi-Status for
  batch operations that partly failed**, `304` for `If-Modified-Since`.

### Shaping a read

The reason to pick this style.

- **Filter operators in the parameter name**, after a colon:

  | Operator | Example |
  |---|---|
  | equals | `?price=10` |
  | `:min` / `:max` (≥ / ≤) | `?price:min=10` |
  | `:greater` / `:less` (> / <) | `?price:greater=10` |
  | `:like` | `?name:like=Shirts` |
  | `:in` / `:not_in` | `?categories:in=123,456` |

- **Embed sub-resources** with `include`: `?include=variants,images`.
- **Sparse fieldsets** both ways: `include_fields=name,price` returns only
  those fields; `exclude_fields=description` drops large ones.
- Document per endpoint which filters, includes and fields it supports.
- Prefer bulk endpoints: tell integrators to request 250 per page rather than
  50, and to use webhooks instead of polling.

### Errors

- v3 errors carry `status`, `title`, `type`, and for validation an `errors`
  map of field → message:

  ```jsonc
  // 422
  {
    "status": 422,
    "title": "JSON data is missing or invalid",
    "type": "https://developer.bigcommerce.com/api-docs/getting-started/api-status-codes",
    "errors": { "name": "error.path.missing" }
  }
  ```

- Use the full status vocabulary and say what each means here: `409` for
  conflicts like "delete a category whose deletion would cause products to be
  orphaned", `422` for missing or invalid data, `423` locked, `499` client
  closed the request, `503` store in maintenance or suspended, **`507` when the
  store hit a plan limit** (for example a product cap).
- Tell integrators how to react per status: `404` → re-locate the resource;
  `422` → re-read its properties; `429` → queue using the retry headers; `5xx`
  → wait longer before retrying writes than reads.

### Rate limits

- **One quota per store, shared by every app**, refreshed every 30 seconds,
  sized by plan (for example 150 per 30 s on Growth and Core, 450 on Scale).
- Report it on every response in **milliseconds**:

  ```text
  X-Rate-Limit-Time-Window-Ms: 30000
  X-Rate-Limit-Time-Reset-Ms: 15000
  X-Rate-Limit-Requests-Quota: 150
  X-Rate-Limit-Requests-Left: 35
  ```

- A `429` without these headers means platform load, not your quota — say so,
  so clients back off differently.
- Define abuse in writing (not handling `429`, writes without an inciting
  event) and reserve the right to throttle it.

### Webhooks

- Deliver to HTTPS, Google Cloud Pub/Sub or Amazon EventBridge.
- Keep payloads minimal (store and event identifiers); the receiver fetches
  details. Include a `hash` that is identical for duplicate deliveries of the
  same event — the dedupe key.
- Let the subscriber set custom headers you send back on every callback (for
  Basic auth).
- Success is `200`; retry for a little over 48 hours, then **mark the webhook
  inactive** and email the app owner. Expose an `active` property so the
  owner can check. Delete an app's webhooks when it is uninstalled.

---

## Recognisable markers

1. `/stores/{store_hash}/v3/...` with `X-Auth-Token`.
2. `?price:min=10&categories:in=1,2` filter syntax.
3. `include=`, `include_fields=`, `exclude_fields=` on reads.
4. `meta.pagination` with `total`, `total_pages` and `links`.
5. `X-Rate-Limit-Requests-Left` / `X-Rate-Limit-Time-Reset-Ms`.

---

## Do not copy

- **v2 and v3 side by side for years.** Responses can still be selected by a
  `.json` extension (`customers.json`) as well as by `Accept`. When you ship
  v2 of your API, publish the sunset date with it.
- **Page numbers and totals on every list.** `total` and `total_pages` cost a
  count on each request and drift as data changes. Use cursors and make
  counts opt-in.
- **`501 Not Implemented` for `PATCH`.** An unsupported method on an existing
  resource is `405` with `Allow`. Better, support `PATCH` for partial updates.
- **Two retry headers.** `X-Retry-After` (seconds) and
  `X-Rate-Limit-Time-Reset-Ms` (milliseconds) say the same thing in different
  units. Send the standard `Retry-After`.
- **A SHA1 `hash` instead of a signature.** It identifies duplicates but proves
  nothing about the sender; custom Basic-auth headers are a secret in transit.
  Sign the body (see [Standard Webhooks](../standard-webhooks/API.md)).
- **A `400` description that is about ports.** The status table explains `400`
  as "a URL restriction"; keep `400` for malformed requests and say so.

---

## Sources

BigCommerce documentation, read 2026-12-29:
[REST API overview](https://docs.bigcommerce.com/developer/api-reference/rest/overview) ·
[about our APIs](https://docs.bigcommerce.com/developer/api-reference/about-our-apis) ·
[API rate limits](https://docs.bigcommerce.com/developer/docs/overview/api-fundamentals/rate-limits) ·
[integration design](https://docs.bigcommerce.com/developer/docs/overview/api-fundamentals/integration-design) ·
[deprecations and sunsets](https://docs.bigcommerce.com/developer/docs/overview/api-fundamentals/deprecations-sunsets) ·
[webhooks overview](https://docs.bigcommerce.com/developer/docs/beta/webhooks/overview) ·
[Catalog Products v3 OpenAPI](https://docs.bigcommerce.com/openapi/catalog-products/products.v3.yaml)
(`servers`, `X-Auth-Token` scopes, `pagination_Full`, `error_Base`,
`errorResponse_422`, `errorMultiStatus`)

Not verified: the `title`, `type` and `errors` values in the `422` example
(the schema defines the fields, not the values); the webhook payload fields
other than `hash`; that every v3 endpoint shares the products spec's error
schema; v2 response conventions beyond what the overview mentions; the
`previous` / `next` link values (shown as placeholders).
