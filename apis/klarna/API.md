# API.md — Klarna style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Klarna's Payments
> and Order Management APIs.
>
> **Pick this style when** a purchase spans a front-end decision and a
> back-end commitment — a session, an approval in the browser, then an order
> your server places with a short-lived token — and when the API must stay
> honest about enums that will grow and fields that belong to the caller.
>
> **Do not pick it when** you want a single resource model. Klarna splits a
> purchase across a Payments API and an Order Management API, each with its
> own paths and lifecycles.

## Identity in one line

Regional hosts, per-product `/v1` paths, a session → authorization token →
order handshake, `_id` for yours and `_reference` for theirs, open enums in
`lower_snake_case`, and `ALL_CAPS` error codes you act on without parsing.

---

## Rules

### Hosts and paths

- One host **per region and environment**, chosen by the merchant:

  | | Production | Playground |
  |---|---|---|
  | Europe | `https://api.klarna.com/` | `https://api.playground.klarna.com/` |
  | North America | `https://api-na.klarna.com/` | `https://api-na.playground.klarna.com/` |
  | Oceania | `https://api-oc.klarna.com/` | `https://api-oc.playground.klarna.com/` |

- Version per product in the path: `/payments/v1/sessions`,
  `/ordermanagement/v1/orders/{order_id}`.
- State-changing actions on an order are verb sub-resources:
  `POST .../{order_id}/acknowledge`, `.../cancel`,
  `.../release-remaining-authorization`, `.../extend-authorization-time`,
  `.../captures`, `.../refunds`; partial updates are `PATCH` on a named part
  (`.../authorization`, `.../customer-details`, `.../merchant-references`).
- HTTPS with TLS 1.2 and SNI. Body at most 1 MB (`413`). Any single header at
  most 6 KB, all headers 20 KB — and tell clients to strip tracing headers
  their observability agents add.

### A purchase is a handshake

1. The server opens a **session** with the cart:
   `POST /payments/v1/sessions` with `purchase_country`, `purchase_currency`,
   `locale`, `order_amount`, `order_tax_amount`, `order_lines[]`, an `intent`
   (`buy`, `tokenize`, `buy_and_tokenize`, `buy_and_default_tokenize`) and
   `merchant_urls`. Sessions live **48 hours** or until an order is placed.
2. The customer approves in the browser; Klarna issues an
   `authorization_token` valid for **60 minutes**.
3. The server places the order with that token in the path:
   `POST /payments/v1/authorizations/{authorizationToken}/order`, and gets
   back an `order_id` and a `redirect_url`.

- **Do not rely on the browser** to carry the token. Also deliver it by
  server-side callback to `merchant_urls.authorization`, with
  `{ "authorization_token": "...", "session_id": "..." }`.
- Tell the receiver to persist the payload, answer `2xx` at once, and create
  the order from a background worker — and to answer `2xx` again for a
  session it already handled.
- Let the merchant secure the callback by embedding a one-time secret in the
  URL it gives you.
- Put an `intent` on the session so later steps know which flow they are in.

### Data types

- Currency: ISO 4217. **Amounts: integers in minor units**
  (`"order_amount": 1000` is USD 10.00).
- Order lines carry their own arithmetic: `quantity`, `unit_price`,
  `tax_rate`, `total_amount`, `total_discount_amount`, `total_tax_amount`
  (Klarna's example writes 25% as `"tax_rate": 2500`).
- Datetimes: ISO 8601 with timezone (`2015-08-10T07:45:00.098Z`); the single
  exception, `date_of_birth`, is `YYYY-MM-DD`.
- Countries: ISO 3166 alpha-2; locales: RFC 5646 language tags (`en-US`).
- Strings: at most 255 characters unless stated; reject HTML, CSS and
  JavaScript. All input UTF-8.

### Whose identifier is it?

- **Suffix by owner.** Identifiers you generate are exposed as `*_id`
  (`order_id`, `capture_id`); identifiers the partner generates are accepted
  as `*_reference` (`merchant_reference1`, `merchant_reference2`, an order
  line's `reference`).
- Give the caller two reference fields for its own order numbers and an opaque
  `merchant_data` field on the order **and on each order line**, returned
  whenever the order is read.

### Enums: open or closed, and say which

The idea most worth stealing.

- **Open enums** may gain values at any time; adding one is non-breaking, and
  clients must store unknown values as raw strings. Write them in
  `lower_snake_case`.
- **Closed enums** are final within a version; adding, removing or renaming a
  value is breaking. Write them in `UPPER_SNAKE_CASE`.
- The casing itself tells a client which kind it is looking at.

### Errors

- `4xx`/`5xx` with an error object that has an `error_code`, an array of
  `error_messages`, and a unique correlation ID for the request.
- `error_code` is `ALL_CAPS_SNAKE_CASE`, enumerable per service, and the
  **only** thing a client should branch on: `INVALID_POSTAL_CODE`,
  `CAPTURE_NOT_ALLOWED`, `NO_SUCH_ORDER`, `TEMPORARILY_UNAVAILABLE`.
- Name families by pattern so they are guessable: `XXX_NOT_ALLOWED` (`403`)
  for an action the order's state forbids, `NO_SUCH_XXX` (`404`) for a
  missing child resource.
- Messages are English, for logs only — "never meant to be in any way parsed"
  and never internationalised. If an end user needs text, the client maps
  `error_code` to its own copy.
- Tell clients to treat any `2xx` as success and any `4xx`/`5xx` as failure
  without coding for one specific status.

### Idempotency and the retry policy

- Accept `Klarna-Idempotency-Key` on every `POST` and `PATCH`; a request with
  the same key runs once within **24 hours**. Klarna's own example: two EUR 10
  captures with different keys capture EUR 20; with the same key, EUR 10.
- Publish a **retry schedule**, not just "retry with backoff": on `5xx`, retry
  reads (and keyed writes) after 5 seconds, 5 minutes and 5 hours, then
  escalate to a human.
- Say plainly that an unkeyed write that failed must **not** be retried, and
  that `3xx`/`4xx` go straight to escalation.

### Authentication

- Keys that describe themselves: `klarna_<live|test>_<api>_<random>`, sent as
  `Authorization: Basic <API key>`. For clients that only speak
  username/password, accept `Basic <UUID>:<API key>`.
- Several credentials per merchant ID; credentials are per merchant, not per
  person.
- **Disable credentials unused for two months** and delete them after ten.
- `401` when missing or wrong.

### Rate limits

- Limit per merchant and per operation category, publish the numbers (live:
  40 rps for session creation, 200 rps for other operations; playground lower),
  and return headers on every response:

  ```text
  X-Ratelimit-Limit: 40, 40;w=1
  X-Ratelimit-Remaining: 15
  X-Ratelimit-Reset: 1
  ```

- Forbid load testing in production; allow limited tests in playground, whose
  lower limits make `429` easy to provoke.

---

## Recognisable markers

1. `POST /payments/v1/authorizations/{authorizationToken}/order`.
2. `*_id` for Klarna's identifiers, `*_reference` for the merchant's.
3. Open enums in `lower_snake_case`, closed enums in `UPPER_SNAKE_CASE`.
4. `error_code` + `error_messages[]` + a correlation ID.
5. `klarna_live_api_...` keys and `Klarna-Idempotency-Key`.

---

## Do not copy

- **`error_messages` "or" `error_message`.** The spec allows either name. One
  field, always an array.
- **`400 NOT_FOUND`.** The order-management error table maps `NOT_FOUND` to
  both `400` and `404`. One code, one status.
- **"Do not code for a specific error response code."** Good advice for
  clients, but it excuses imprecise statuses. Make them precise anyway.
- **Secrets in callback query strings.** A token in the URL ends up in access
  logs. Sign callbacks instead (see [Standard Webhooks](../standard-webhooks/API.md)).
- **Two APIs for one purchase.** Payments and Order Management have different
  paths and retry rules for the same order. Model the order once.
- **`X-` prefixed rate-limit headers.** Use the IETF `RateLimit` fields.
- **UUIDv5 idempotency keys.** Klarna advises name-based v5, which is
  deterministic — two different requests built from the same input collide.
  Use random v4.

---

## Sources

Klarna documentation, read 2026-12-29:
[API URLs](https://docs.klarna.com/api/api-urls/) ·
[authentication](https://docs.klarna.com/acquirer/klarna/get-started/integration-resilience/authentication/) ·
[errors](https://docs.klarna.com/acquirer/klarna/get-started/integration-resilience/errors/) ·
[data types](https://docs.klarna.com/acquirer/klarna/get-started/integration-resilience/data-types/) ·
[API updates](https://docs.klarna.com/acquirer/klarna/get-started/integration-resilience/api-updates/) ·
[metadata](https://docs.klarna.com/acquirer/klarna/get-started/integration-resilience/metadata/) ·
[rate limit](https://docs.klarna.com/acquirer/klarna/get-started/integration-resilience/rate-limit/) ·
[request limits](https://docs.klarna.com/acquirer/klarna/get-started/integration-resilience/request-limits/) ·
[escalation and retry policy](https://docs.klarna.com/acquirer/klarna/get-started/integration-resilience/escalation-and-retry-policy/) ·
[callbacks](https://docs.klarna.com/acquirer/klarna/get-started/integration-resilience/callbacks/) ·
[order management error codes](https://docs.klarna.com/acquirer/klarna/resources/developer-tools/error-handling/error-codes-and-messages-for-order-management/) ·
[step 1: initiate a payment](https://docs.klarna.com/acquirer/klarna/web-payments/integrate-with-klarna-payments/integrate-via-sdk/step-1-initiate-a-payment/) ·
[step 3: create an order](https://docs.klarna.com/acquirer/klarna/web-payments/integrate-with-klarna-payments/integrate-via-sdk/step-3-create-an-order/) ·
[authorization callback](https://docs.klarna.com/acquirer/klarna/web-payments/integrate-with-klarna-payments/other-actions/authorization-callback/)

Not verified: the JSON field name of the correlation ID (the errors page
describes it without naming it), so no error example is given; the meaning of
`tax_rate` units beyond the example; whether Order Management idempotency
replays the original response or only suppresses the duplicate; webhook-style
notifications beyond the authorization callback; versioning beyond "a version
bump" for breaking changes.
