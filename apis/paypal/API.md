# API.md — PayPal style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like PayPal's REST APIs
> (Orders v2 and the conventions shared across them).
>
> **Pick this style when** your resources move through a state machine whose
> next legal steps depend on the current state, and you want the server to
> tell the client which steps are available instead of making it hard-code
> the transitions. It also suits APIs used by partners acting on behalf of
> someone else.
>
> **Do not pick it when** your clients are simple scripts that will never read
> a `links` array, or when you want one error shape across every endpoint —
> PayPal has two.

## Identity in one line

A per-product major version in the path, `links` arrays that say what you may
do next, `UPPER_SNAKE` names for states and errors, money as a decimal string,
and a `debug_id` on every failure.

---

## Rules

### URLs and versions

- Version **each product separately** in the path: `/v2/checkout/orders`,
  `/v1/oauth2/token`. One API can be on v2 while another is still v1.
- Collections are plural nouns; actions on a resource are verbs as a final
  segment under it, always `POST`:

  ```text
  POST  /v2/checkout/orders
  GET   /v2/checkout/orders/{id}
  PATCH /v2/checkout/orders/{id}
  POST  /v2/checkout/orders/{id}/authorize
  POST  /v2/checkout/orders/{id}/capture
  ```

- Fields are `snake_case`. Enum values and error names are `UPPER_SNAKE_CASE`:
  `intent: "CAPTURE"`, `status: "PAYER_ACTION_REQUIRED"`,
  `name: "UNPROCESSABLE_ENTITY"`.

### Hypermedia: tell the client what it can do next

The defining idea of this style.

- Every response that has a next step carries a `links` array. Each link has
  `href` (required, the complete URL), `rel` (required) and `method`
  (optional; absent means `GET`):

  ```jsonc
  "links": [
    { "href": "https://api.example.com/v2/checkout/orders/5O190127TN364715T",
      "rel": "self", "method": "GET" },
    { "href": "https://www.example.com/checkoutnow?token=5O190127TN364715T",
      "rel": "payer-action", "method": "GET" },
    { "href": "https://api.example.com/v2/checkout/orders/5O190127TN364715T/capture",
      "rel": "capture", "method": "POST" }
  ]
  ```

- **Only include the links that are legal in the current state.** A `refund`
  link appears on a capture that can be refunded; a `capture` link appears on
  an approved order. The client follows `rel`, not a URL it built.
- Use plain, stable `rel` names: `self`, `up`, `edit`, `approve`,
  `payer-action`, `capture`, `authorize`, `void`, `refund`, `reauthorize`.
- Make `href` a full absolute URL (it may be a URI Template), including links
  that leave your API — the approval page is a link like any other.

### State machines in the open

- Give each stateful resource a closed `status` enum and document every value.
  Orders use `CREATED`, `SAVED`, `APPROVED`, `VOIDED`, `COMPLETED`,
  `PAYER_ACTION_REQUIRED`.
- When the resource is waiting on a human, say so in the status and hand over
  the link: `PAYER_ACTION_REQUIRED` plus a `payer-action` link.
- State the time limits a state carries. Orders give the caller 6 hours from
  creation to send the payer to approve (configurable to 24/48/72 hours).
- Warn where a terminal status is not the whole story: a `COMPLETED` order can
  hold a declined payment, so the docs tell you to check
  `purchase_units[].payments.captures[].status` before fulfilling.
- Restrict mutations by state and say which: `PATCH` updates "an order with a
  CREATED or APPROVED status."

### Request shape

- JSON bodies. `Authorization: Bearer <token>`, `Content-Type` on requests with
  a body, `Accept` on requests with a response body.
- **Let the client choose the response size** with `Prefer` (RFC 7240):
  `return=minimal` returns `id`, `status` and `links`; `return=representation`
  returns the whole resource. Default to `return=minimal`.
- Partial updates are **JSON Patch** arrays (`op`, `path`, `value`, with `op`
  one of `add`, `remove`, `replace`, `move`, `copy`, `test`) and return `204`:

  ```jsonc
  [
    { "op": "replace",
      "path": "/purchase_units/@reference_id=='PUHF'/amount",
      "value": { "currency_code": "USD", "value": "200.00" } }
  ]
  ```

  Address array elements by a stable key (`@reference_id=='PUHF'`), not by
  index, so a patch does not depend on array order.
- Money is an object of `currency_code` and `value`, where `value` is a
  **decimal string** with the currency's own number of decimals: `"90.00"`
  USD, an integer string for JPY, three places for TND.

### Idempotency

- Accept a client-generated `PayPal-Request-Id` header on `POST`. Store it for a
  period and return the **latest status** of the original request on a replay —
  a retried capture returns `201` with the existing capture rather than
  capturing twice.
- Recommend UUIDs. If two requests with the same ID arrive at once, process the
  first; the second may fail.
- Tell clients exactly when to retry with the same ID: network timeouts and
  `5xx` on `/capture` and `/execute`, where a transaction "may still have been
  created."
- Document per endpoint whether the header is supported. PayPal's general
  guidance is "Not all APIs support this header" — see *Do not copy*.

### Errors

- One body for API errors: `name`, `message`, `debug_id`, `details[]`, `links[]`:

  ```jsonc
  {
    "name": "UNPROCESSABLE_ENTITY",
    "message": "The requested action could not be performed, semantically incorrect, or failed business validation.",
    "debug_id": "f200264a4e02a",
    "details": [
      { "field": "/purchase_units/@reference_id=='PUHF'/shipping/address",
        "issue": "MISSING_SHIPPING_ADDRESS",
        "description": "The shipping address is required when `shipping_preference=SET_PROVIDED_ADDRESS`." }
    ],
    "links": [
      { "href": "https://developer.paypal.com/api/rest/reference/orders/v2/errors/#MISSING_SHIPPING_ADDRESS",
        "rel": "information_link", "method": "GET" }
    ]
  }
  ```

- `name` is the category; each `details[].issue` is the specific, stable cause;
  `field` is a JSON Pointer into the request; `location` (`body`, `query`,
  `path`) and `value` are added when useful.
- Link each issue to its own documentation page.
- `debug_id` is what a support engineer asks for. Put one on every error.
- Status codes: `400` invalid request, `401`/`403` authorization, `404` not
  found, `409` conflict (retry later), **`422` failed business validation**,
  `429` rate limited, `500`, `503`. `202` means accepted and will run later.

### Authentication

- OAuth 2.0 client credentials. `POST /v1/oauth2/token` with HTTP Basic
  (`client_id:secret`) and `grant_type=client_credentials`; the response has
  `access_token`, `token_type`, `expires_in`, `scope`, `app_id`, `nonce`.
- Tell clients to **cache the token** and refresh it on expiry, not fetch one per
  call — PayPal names per-transaction token requests as a rate-limit trigger.
- Separate sandbox and live hosts (`api-m.sandbox.paypal.com` /
  `api-m.paypal.com`).
- For acting on behalf of someone, use headers, not path segments:
  `PayPal-Auth-Assertion` (a JWT naming the merchant, only with consent) and
  `PayPal-Partner-Attribution-Id` (who the partner is).
- Offer a test-only header to force errors: `PayPal-Mock-Response`.

### Webhooks

- Events have `id`, `event_version`, `create_time`, `resource_type`,
  `resource_version`, `event_type`, `summary`, `resource` and `links`.
- Sign with an asymmetric key: send `paypal-transmission-id`,
  `paypal-transmission-time`, `paypal-transmission-sig` and `paypal-cert-url`,
  so receivers verify with a public certificate rather than a shared secret.
  Also offer a server-side verify endpoint for those who cannot.
- The receiver must return `2xx` every time; otherwise retry up to 25 times over
  3 days.

---

## Recognisable markers

1. `links` arrays with `rel` and `method`, changing with the resource's state.
2. `UPPER_SNAKE` statuses and error names (`PAYER_ACTION_REQUIRED`,
   `UNPROCESSABLE_ENTITY`) with a `details[].issue` per cause.
3. `debug_id` in every error body.
4. `Prefer: return=minimal` / `return=representation`.
5. `{ "currency_code": "USD", "value": "90.00" }` money.

---

## Do not copy

- **Two error formats.** OAuth/identity errors come back as
  `{ "error": "invalid_client", "error_description": "..." }`; everything else
  uses `name`/`message`/`debug_id`. Use one shape everywhere, including your
  token endpoint's non-OAuth fields — or adopt
  [RFC 9457](../rfc9457/API.md).
- **Idempotency "for a period of time," on some endpoints.** PayPal does not
  publish a retention window, and the general docs say the ID's limit is 38
  characters while the Orders schema allows up to 10,000. Support the key on
  every `POST`, publish one length limit and one retention window.
- **`429 Unprocessable Entity`.** The rate-limiting page labels `429` with the
  reason phrase of `422`. Use the standard phrase and send
  `Retry-After`. No rate-limit headers are documented; send them.
- **No published rate limits.** "We do not publish a rate limiting policy" means
  clients learn the limit in production. Publish yours.
- **Quantities as strings.** Line items carry `"quantity": "1"`. Money as a
  decimal string is a deliberate choice; a count as a string is not. Emit
  integers.
- **Page-based list parameters.** The shared parameters (`page`, `page_size`,
  `total_count_required`, `start_index`, `start_id`) vary between APIs. Pick
  one cursor scheme.

---

## Sources

PayPal documentation, read 2026-12-29:
[REST requests](https://developer.paypal.com/api/rest/requests/) ·
[REST responses](https://developer.paypal.com/api/rest/responses/) ·
[idempotency](https://developer.paypal.com/api/rest/reference/idempotency/) ·
[authentication](https://developer.paypal.com/api/rest/authentication/) ·
[rate limiting](https://developer.paypal.com/api/rest/reference/rate-limiting/) ·
[webhooks](https://developer.paypal.com/api/rest/webhooks/rest/) ·
[Orders v2 reference](https://developer.paypal.com/docs/api/orders/v2/) ·
[Orders v2 OpenAPI schema](https://developer.paypal.com/api/orders/v2/schema.json)
(version 2.36: `Prefer`, `PayPal-Request-Id`, `order_status`, `money`,
`link_description`, `patch`, and the `UNPROCESSABLE_ENTITY` example)

Not verified: how long `PayPal-Request-Id` values are retained; which non-Orders
APIs accept the header; the live host for API calls (`api-m.paypal.com` appears
only inside scope URLs of the sample token response); the webhook signing
algorithm beyond the `SHA256withRSA` value shown in the postback example; and
whether pagination parameters behave the same in every API. The order ID in the
links example is illustrative.
