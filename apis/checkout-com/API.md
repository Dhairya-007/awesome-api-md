# API.md — Checkout.com style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Checkout.com's
> Unified Payments API.
>
> **Pick this style when** a request can succeed at the HTTP level and still
> be declined by someone else, so you need two separate vocabularies — one
> for "your request was wrong" and one for "the bank said no" — and when each
> customer should get its own API hostname.
>
> **Do not pick it when** you need versioned, dated releases. Checkout.com
> has no version in the URL or a header; it relies on a written list of
> what counts as backward-compatible.

## Identity in one line

A per-merchant subdomain, `201` / `202` / `422` that each mean something
precise, a five-digit `response_code` banded by outcome, snake_case
`error_codes` you can grep for, and `Cko-` prefixed headers.

---

## Rules

### Hosts and paths

- Give **every customer its own hostname**, derived from their client ID:

  ```text
  https://{prefix}.api.checkout.com/{path}
  https://{prefix}.api.sandbox.checkout.com/{path}
  https://{prefix}.access.checkout.com/connect/token
  ```

  `{prefix}` is the first eight characters of the `client_id` without its
  `cli_` prefix: `cli_vkuhvk4vjn2edkps7dfsq6emqm` → `vkuhvk4v.api.checkout.com`.
- Reject the wrong host loudly: a request to a non-merchant host returns `403`
  with `error_type: "base_url_invalid"`.
- Put token issuance on its own host (`access.`), separate from the resource
  API.
- Unversioned, plural paths: `POST /payments`, `GET /payments/{id}`,
  `POST /payments/{id}/captures`, `POST /payments/{id}/voids`,
  `GET /payments/{id}/actions`.
- Tell clients not to pin your certificates or allowlist your IPs for
  outbound calls; you will rotate both.

### IDs

- Prefix by type: `pay_` payment, `act_` action, `cus_` customer, `src_`
  source, `tok_` token, `pc_` processing channel, `ent_` entity, `wf_`
  workflow, `cli_` client.
- Separate the **object** from the **operations on it**. A payment has an `id`;
  every authorisation, capture, refund or void creates an action with its own
  `action_id`, listed at `/payments/{id}/actions`.
- Declare up front that **ID formats may change**, prefixes included, and that
  this is not breaking. Clients must treat IDs as opaque strings.

### Status codes that carry meaning

- `201` — processed synchronously; read `approved` and `status`.
- `202` — accepted, further action needed; the body has `status: "Pending"`
  and a `redirect` link (for example to 3DS).
- `422` — the request was invalid; the body has `error_type` and
  `error_codes`.
- `401` bad credentials, `403` forbidden (including the wrong base URL), `404`,
  `409` idempotency conflict, `429` rate limited, `502` upstream failure.

### Successful responses: outcome fields

- A processed payment says three things in three fields:

  ```jsonc
  {
    "id": "pay_mbabizu24mvu3mela5njyhpit4",
    "action_id": "act_mbabizu24mvu3mela5njyhpit4",
    "amount": 6540,
    "currency": "USD",
    "approved": true,               // the boolean to branch on
    "status": "Authorized",         // the lifecycle state
    "response_code": "10000",       // the precise outcome
    "response_summary": "Approved", // its text
    "reference": "ORD-5023-4E89",   // the merchant's own reference
    "processed_on": "2024-09-10T10:11:12Z",
    "_links": {
      "self":    { "href": "https://{prefix}.api.checkout.com/payments/pay_mbab..." },
      "action":  { "href": "https://{prefix}.api.checkout.com/payments/pay_mbab.../actions" },
      "capture": { "href": "https://{prefix}.api.checkout.com/payments/pay_mbab.../captures" },
      "void":    { "href": "https://{prefix}.api.checkout.com/payments/pay_mbab.../voids" }
    }
  }
  ```

- **Band the `response_code` by outcome class**, five digits, and publish the
  table:

  | Range | Meaning |
  |---|---|
  | `10xxx` | Approved (`10000` Approved, `10010` partial approval, `10200` deferred capture) |
  | `20xxx` | Soft decline — a later attempt may succeed (`20005` Do not honour) |
  | `30xxx` | Hard decline — the issuer or cardholder must fix something first |
  | `4xxxx` | Risk responses from fraud rules |
  | `50xxx` | Payout and refund declines |

  A client can decide "retry, ask for another card, or stop" from the first
  digit alone.
- Include links to the follow-up operations (`capture` and `void` on an
  authorised payment; `redirect` on a pending one).
- Echo the merchant's `reference` and accept a `metadata` object of their own
  keys.

### Errors: request problems, not declines

- A small body with a list, because one request can be wrong in several ways:

  ```jsonc
  // 422
  {
    "request_id": "0HL80RJLS76I7",
    "error_type": "request_invalid",
    "error_codes": ["payment_source_required"]
  }
  ```

- `error_codes` are stable `snake_case` strings shaped `<field>_<problem>`:
  `amount_invalid`, `card_expired`, `card_expiry_month_required`,
  `capture_value_greater_than_authorized`. Parameterised families are allowed
  and documented as such: `{CURRENCY}_currency_not_configured` →
  `usd_currency_not_configured`.
- **A decline is not an error.** A declined card is a `201` with
  `approved: false` and a `2xxxx`/`3xxxx` `response_code`, not a `4xx`.
- Put `request_id` in every error body for support.

### Amounts

- `amount` is an integer in the currency's minor unit (`6500` USD = $65.00,
  `100` JPY = ¥100), greater than zero, no decimals, at most nine digits.
- Publish the per-currency rule as lists of currencies grouped by how to scale
  the amount, rather than a single exponent table.

### Idempotency

- `Cko-Idempotency-Key` header; recommend v4 UUIDs.
- Keys expire after **72 hours** in both environments (configurable in
  production).
- A replay of a successful request returns the same status and body. A
  request that failed with `4xx`/`5xx` is **not** saved, so retrying it is a
  real retry.
- Concurrent requests with one key: process one, answer the others `409`.
  Advise waiting at least 30 seconds before retrying.

### Authentication

- Secret keys as `Authorization: Bearer sk_...`, public keys for client-side
  tokenisation only; sandbox keys say so (`sk_sbox_...`).
- Let customers issue **multiple narrowly scoped keys** — one for payments, one
  for disputes — instead of one key for everything.
- OAuth 2.0 client credentials at `POST /connect/token` (Basic auth,
  `grant_type=client_credentials`, optional `scope` that must be a subset of
  the key's), returning a JWT `access_token`.

### Change policy without versions

- Publish the list of changes you will make **without notice**: new optional
  request fields, headers and response fields, new response headers, longer
  strings, changed ID formats, new webhook event types (opt-in) and new
  fields in webhook payloads.
- Promise advance contact for anything else.

### Rate limits

- Default 100 requests per second for reads and 100 for writes, across all
  APIs, per account (not per key); lower in sandbox. `429` means back off
  exponentially with jitter.

### Webhooks

- Configure deliveries as **workflows**: conditions (event types, entities)
  plus actions (a webhook URL, custom headers, a signing key).
- Event names are `snake_case` past tense: `payment_approved`,
  `payment_captured`, `payment_refund_declined`, `dispute_evidence_required`.
- Sign the raw body with HMAC-SHA256, hex-encoded, in `Cko-Signature`. Also let
  the receiver set a static `Authorization` header value.
- Acknowledge within 10 seconds. Retry up to eight times (5 min, 10 min,
  15 min, 30 min, 1 h, 4 h, 12 h, 12 h). At-least-once, unordered.

---

## Recognisable markers

1. `{prefix}.api.checkout.com` per-merchant hostnames.
2. `approved` + `status` + five-digit `response_code` on every payment.
3. `{ request_id, error_type, error_codes[] }` on `422`.
4. `pay_` objects with separate `act_` actions.
5. `Cko-Idempotency-Key` and `Cko-Signature`.

---

## Do not copy

- **`links` and `_links` in the same guide.** The documented `201` example
  uses `links`, the `202` example `_links`. Pick one key and enforce it with a
  schema test.
- **One `response_code` for several texts.** `20001` is both "Refer to card
  issuer" and "Contact card issuer"; `20019` is both "Re-enter transaction" and
  "Transaction has expired." A code should name exactly one condition.
- **`response_code` as a string of digits.** `"10000"` sorts and bands only
  if every client remembers to parse it. If it is numeric, emit a number; if
  it is a code, make it a word.
- **No version at all.** A compatibility promise is good; it is not a
  substitute for a way to ship the breaking change you will eventually need.
  Reserve a version header from day one.
- **A status table that mislabels `204`.** The response-codes page calls it
  "Non-Authoritative Information" (that is `203`). Generate status tables from
  the spec, never by hand.

---

## Sources

Checkout.com documentation, read 2026-12-29:
[API endpoints](https://www.checkout.com/docs/developer-resources/api/api-endpoints) ·
[idempotency](https://www.checkout.com/docs/developer-resources/api/idempotency) ·
[API rate limits](https://www.checkout.com/docs/developer-resources/api/api-rate-limits) ·
[API keys](https://www.checkout.com/docs/developer-resources/api/manage-api-keys/api-keys) ·
[OAuth 2.0 client credentials](https://www.checkout.com/docs/developer-resources/api/manage-api-keys/oauth-2-0-client-credentials) ·
[API changes](https://www.checkout.com/docs/developer-resources/api/api-changes) ·
[API response codes](https://www.checkout.com/docs/developer-resources/codes/api-response-codes) ·
[error codes](https://www.checkout.com/docs/developer-resources/codes/error-codes) ·
[accept a payment using the Payments API](https://www.checkout.com/docs/payments/accept-payments/accept-a-payment-using-the-payments-api) ·
[format the amount value](https://www.checkout.com/docs/payments/accept-payments/format-the-amount-value) ·
[receive webhooks](https://www.checkout.com/docs/developer-resources/event-notifications/receive-webhooks) ·
[configure your webhook server](https://www.checkout.com/docs/developer-resources/event-notifications/receive-webhooks/configure-your-webhook-server)

Not verified: the API reference site (api-reference.checkout.com) did not
render, so the authoritative schema — whether the link key is `links` or
`_links`, the full `error_type` list, any request-ID response header — is
unconfirmed; the payment example above normalises to `_links` and shortens
the IDs inside `href`; whether every capture, void and refund appears as its own action; behaviour
on reusing an idempotency key with a different body;
whether the 100 RPS defaults apply per endpoint or in total beyond "across all
APIs".
