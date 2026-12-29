# API.md — GoCardless style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the GoCardless API.
>
> **Pick this style when** your domain runs on slow, scheme-driven
> timelines — direct debit, bank transfers, anything that takes days to
> settle and can fail later for reasons the caller must explain to a human —
> and you want errors that tell the integrator *who should act*.
>
> **Do not pick it when** you need partial updates. GoCardless rejects
> `PATCH`; every update is a `PUT`.

## Identity in one line

A required `GoCardless-Version` date header, bodies wrapped in the resource
name, two-letter-prefixed IDs related through `links`, state changes as
`POST /{resource}/{id}/actions/{verb}`, and errors whose `type` says who
should handle them.

---

## Rules

### Hosts, versions and headers

- Live `https://api.gocardless.com/`, sandbox `https://api-sandbox.gocardless.com/`.
  HTTP is refused with `tls_required`.
- An unauthenticated, unthrottled `GET /health_check` per environment.
- **Every request must carry a version**: `GoCardless-Version: 2015-07-06`.
  Missing is `missing_version_header`; unknown is `version_not_found`. One
  released version can last a decade if you hold the line on compatibility.
- `Authorization: Bearer <access_token>`; publishable tokens for client-side
  flows.
- `Accept: application/json` on every request; `Content-Type` and
  `Content-Length` on `POST`/`PUT` (a missing length is `411`).
- Methods are `GET`, `POST`, `PUT`, `DELETE`, with `X-HTTP-Method-Override` for
  clients that cannot send `PUT`/`DELETE`. **`PATCH` is rejected** with
  `method_not_allowed`.
- Omit optional properties rather than sending `null`.

### Envelopes and IDs

- **Wrap request and response bodies in the resource name**:

  ```jsonc
  // POST /payments
  {
    "payments": {
      "amount": 100,
      "currency": "GBP",
      "charge_date": "2014-05-19",
      "reference": "WINEBOX001",
      "metadata": { "order_dispatch_date": "2014-05-22" },
      "links": { "mandate": "MD123" }
    }
  }
  ```

  A body not nested under the resource name is `invalid_document_structure`.
- IDs begin with a two-letter type code: `PM` payment, `MD` mandate, `CU`
  customer, `CR` creditor, `BA` bank account, `EV` event. Reserve the right to
  change ID format and length, and promise a ceiling (255 characters).
- **Relate resources through a `links` object** of IDs
  (`"links": { "mandate": "MD123" }`), keeping references apart from the
  resource's own fields.
- `metadata`: up to 3 keys, key names up to 50 characters, values up to 500.
- Amounts are integers in the lowest denomination (pence, cents). Timestamps
  ISO 8601 with zone (`2014-02-27T15:05:06.123Z`); dates `YYYY-MM-DD`.

### State changes are actions

- A transition that is not a plain field edit is a `POST` to an `actions`
  sub-path: `POST /payments/{payment_id}/actions/cancel`,
  `POST /payments/{payment_id}/actions/retry`.
- Give each stateful resource a documented status lifecycle. Payments:
  `pending_customer_approval`, `pending_submission`, `submitted`, `confirmed`,
  `paid_out`, `cancelled`, ... — and publish the per-scheme **timings** that
  move it (Bacs: collected 2 working days after submission, customer notified
  3 working days before).
- An action rejected because of state is an `invalid_state` error naming the
  reason (`cancellation_failed`, `mandate_is_inactive`), not a generic `400`.

### Lists

- Reverse-chronological, cursor-paginated by object ID: `after`, `before`,
  `limit` (default 50, min 1, max 500).
- The list sits under the plural resource name, cursors under `meta`:

  ```jsonc
  {
    "payments": [ { "id": "PM0001", "amount": 1000, "currency": "GBP" } ],
    "meta": { "cursors": { "before": "PM0001", "after": "PM0002" }, "limit": 50 }
  }
  ```

### Errors that say who should act

The idea most worth stealing.

- One body under `error`, with a `type` that maps to a **handling owner**:

  | `type` | Who acts |
  |---|---|
  | `gocardless` | Us — retry, report with `request_id` |
  | `invalid_api_usage` | The integrator's developers |
  | `invalid_state` | The end user is told; **do not retry** |
  | `validation_failed` | The end user corrects their input |

- Each item in `errors` is either a **named error** (`reason`, `message`, maybe
  `links` / `metadata`) or a **field error** (`field`, `message`,
  `request_pointer`):

  ```jsonc
  // 422
  {
    "error": {
      "documentation_url": "/docs/api-reference/responses-and-errors#validation-failed",
      "message": "Validation failed",
      "type": "validation_failed",
      "code": 422,
      "request_id": "dd50eaaf-8213-48fe-90d6-5466872efbc4",
      "errors": [
        { "message": "must be a number", "field": "branch_code",
          "request_pointer": "/customer_bank_accounts/branch_code" }
      ]
    }
  }
  ```

- Tell integrators the mapping key: `type` + `reason` when there is a reason,
  `type` + `request_pointer` when there is not. `message` may be reworded or
  localised.
- Point at the conflicting object from the error: `bank_account_exists`
  carries `links.creditor_bank_account`; `mandate_replaced` carries
  `links[new_mandate]`; `available_refund_amount_insufficient` carries
  `metadata.available_refund_amount`.

### Idempotency

- `Idempotency-Key` on creates, at most 128 characters (`idempotency_key_too_long`
  otherwise), honoured for **at least 30 days**.
- A repeat after success is `409 idempotent_creation_conflict` with
  `links.conflicting_resource_id` — the client fetches the existing resource.
- Warn in the docs: retries without a key can take a payment twice. Let the
  SDKs generate keys automatically.

### Limits

- 1,600 requests a minute (per merchant for partners), with stricter limits on
  named endpoints. `429 rate_limit_exceeded` is safe to retry; send
  `ratelimit-limit`, `ratelimit-remaining`, `ratelimit-reset` (an HTTP date).
- Publish timeouts: 29 seconds per request, 10 minutes keep-alive.

### Compatibility promise

- List what may change without notice: new endpoints, new response
  properties, property order, new optional parameters, **ID format and
  length**, error `message` text, webhook retry counts and timing, new event
  types. Everything else needs a new version.

### Webhooks

- `POST` a **batch** of events (`events: [...]`), each identical to what
  `GET /events` returns: `id` (`EV...`), `created_at`, `resource_type`,
  `action`, `details` (with a normalised, scheme-independent `cause` and an
  `origin`), `metadata`, `resource_metadata`, `links`.
- Sign with HMAC-SHA256 of the raw body, hex, in `Webhook-Signature`; send
  `Origin` to tell live from sandbox.
- Define the receiver's status codes: `2xx` accepted; **`498` bad signature,
  do not retry**; `204` unknown event type, do not retry; anything else
  retries — 9 attempts in all. The receiver has 10 seconds.
- Dedupe on each `event.id`, not `meta.webhook_id` (that identifies the
  delivery). Order is not guaranteed: re-fetch the resource before acting.

---

## Recognisable markers

1. `GoCardless-Version: 2015-07-06` on every request.
2. `{ "payments": { ... } }` envelopes and `links: { mandate: "MD123" }`.
3. `POST /payments/{id}/actions/cancel`.
4. Errors with `type` ∈ `gocardless` / `invalid_api_usage` / `invalid_state`
   / `validation_failed` and `request_pointer`.
5. `409 idempotent_creation_conflict` with `links.conflicting_resource_id`.

---

## Do not copy

- **No `PATCH`.** Full-replacement `PUT` for every update forces clients to
  round-trip whole resources. Support `PATCH` with JSON Merge Patch.
- **`409` instead of the original response** on an idempotent replay. The
  client must make a second call to learn the result. Return the stored
  response, as [Stripe](../stripe/API.md) does.
- **`498 Token Invalid`.** It is not a registered HTTP status code. Use `401`
  and document that you will not retry it.
- **A rate-limit page that disagrees with itself.** The table says 1,600 per
  minute, the example headers and advice say 1,000. Generate limits docs from
  the limiter's configuration.
- **`links[new_mandate]` and `links.conflicting_resource_id` in one page.**
  Bracket and dot notation for the same structure. Use JSON Pointer.
- **Two error item shapes under one `type`.** `validation_failed` can hold a
  named error or a field error, so clients must sniff fields. Give each shape
  its own `type`.

---

## Sources

GoCardless documentation, read 2026-12-29:
[making requests](https://docs.gocardless.com/docs/api-reference/making-requests) ·
[data conventions](https://docs.gocardless.com/docs/api-reference/data-conventions) ·
[limits and safeguards](https://docs.gocardless.com/docs/api-reference/limits) ·
[responses and errors](https://docs.gocardless.com/docs/api-reference/responses-and-errors) ·
[backwards compatibility](https://docs.gocardless.com/docs/api-reference/backwards-compatibility) ·
[anatomy (timings)](https://docs.gocardless.com/docs/api-reference/anatomy) ·
[webhooks](https://docs.gocardless.com/docs/api-reference/webhooks) ·
[event](https://docs.gocardless.com/docs/api-reference/event) ·
[payment](https://docs.gocardless.com/docs/api-reference/payment)

Not verified: the webhook retry intervals (only "increasing"); the full
payment status list beyond those quoted; whether `ratelimit-*` headers appear
on every response or only on `429`; the shape of the webhook `meta` object
beyond `webhook_id`; the `CU` / `CR` / `BA` prefixes are taken from examples
(`CU123`, `CR123`, `BA123`), not from a documented prefix table.
