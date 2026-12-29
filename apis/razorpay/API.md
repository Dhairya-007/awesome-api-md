# API.md — Razorpay style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Razorpay's v1 API.
>
> **Pick this style when** payment happens in a browser or app you do not
> control, so the server creates an intent first, the client completes it, and
> the server must prove the client's "it worked" before trusting it. It also
> suits APIs where failures need to say *who* failed — the customer, the
> bank, the gateway or you.
>
> **Do not pick it when** you need cursor pagination over large, changing
> collections or a versioning story. Razorpay offers neither.

## Identity in one line

`entity` on every object, integer subunits and Unix seconds, `count` / `skip`
lists in a `collection`, an order created server-side before every payment,
and errors that name the `source`, `step` and `reason` of a failure.

---

## Rules

### URLs and objects

- One version segment, plural nouns: `POST https://api.razorpay.com/v1/orders`,
  `GET /v1/payments/:id`, `POST /v1/payouts`.
- **Every object says what it is** in an `entity` field — `"order"`,
  `"payment"`, `"event"`, and `"collection"` for lists.
- IDs are type-prefixed (`order_`, `pay_`, `acc_`, `fa_`) and documented as
  "14 characters, alphanumeric and case-sensitive". Publish
  the length so clients can validate.
- Amounts are **integers in currency subunits**: ₹299 is `29900`. "Amounts and
  fees are not floats."
- Timestamps are integer Unix seconds: `"created_at": 1756455561`.
- Give objects a `notes` map for the merchant's own data, with limits stated:
  at most 15 key-value pairs, 256 characters each.
- Let the merchant attach a unique reference of their own (`receipt`, max 40
  characters, must be unique).

### Server-created intent, client completion

The shape that defines this style.

1. The **server** creates an order with the amount:

   ```jsonc
   // POST /v1/orders  { "amount": 5000, "currency": "INR", "receipt": "receipt#1" }
   {
     "id": "order_RB58MiP5SPFYyM",
     "entity": "order",
     "amount": 5000,
     "amount_paid": 0,
     "amount_due": 5000,
     "currency": "INR",
     "receipt": "receipt#1",
     "status": "created",
     "attempts": 0,
     "notes": { "key1": "value3", "key2": "value2" },
     "created_at": 1756455561
   }
   ```

2. The client completes payment against that order and receives three values:
   `razorpay_payment_id`, `razorpay_order_id`, `razorpay_signature`.
3. The **server** verifies before fulfilling:

   ```text
   generated_signature = hmac_sha256(order_id + "|" + razorpay_payment_id, key_secret)
   ```

   using **its own stored `order_id`**, never the one the client sent back.
   "Skipping this step is the most common cause of fraudulent orders."

- Track the money on the intent: `amount`, `amount_paid`, `amount_due`, and a
  count of `attempts`. Order states are `created` → `attempted` → `paid`.
- Separate authorisation from settlement on the payment: `status` moves through
  `created`, `authorized`, `captured`, `refunded`, `failed`, with a
  `captured` boolean. Capture automatically when the payment belongs to an
  order; allow manual capture otherwise; say what happens to uncaptured
  payments (Razorpay auto-refunds them after a fixed period).

### Lists

- Filter by time window and page by offset: `from` and `to` (Unix seconds),
  `count` (default 10, max 100) and `skip` (default 0).
- The envelope is minimal:

  ```jsonc
  { "entity": "collection", "count": 2, "items": [ /* ... */ ] }
  ```

  `count` is the number of items returned, not a total.

### Errors: who, where, why

- Nest under `error`, and say **where in the flow** the failure happened:

  ```jsonc
  {
    "error": {
      "code": "BAD_REQUEST_ERROR",
      "description": "Authentication failed due to incorrect otp",
      "source": "customer",
      "step": "payment_authentication",
      "reason": "invalid_otp",
      "metadata": { "payment_id": "pay_...", "order_id": "order_..." },
      "field": null
    }
  }
  ```

- `code` is the broad class; `reason` is the specific, programmatic cause;
  `description` is for humans; `field` names a bad request parameter.
- **`source` says whose fault it was** — the customer, Razorpay, the gateway,
  the bank, the network, the business — and `step` says at which stage
  (`payment_authentication`). Support and UX branch on these, not on text.
- Copy the same diagnosis onto the failed object itself, flattened:
  `error_code`, `error_description`, `error_source`, `error_step`,
  `error_reason` on a payment, `null` when it succeeded. A client reading a
  payment later sees why it failed without the original response.
- `429` means throttled; back off exponentially or in steps, with jitter.

### Idempotency for payouts

- Money **out** requires an idempotency header: `X-Payout-Idempotency`
  with a v4 UUID, **mandatory** on payout creation (since 15 March 2025).
  Missing it is a `BAD_REQUEST_ERROR` with `field: "X-Payout-Idempotency"`.
- A retry with the same key maps to the same payout and returns its latest
  state.
- Tell clients the trap explicitly: retrying with a **new** key while the
  first attempt is still `processing` creates a second payout. A key whose
  payout `failed` is spent; generate a new one to try again.

### Authentication

- HTTP Basic: `key_id:key_secret`. Say exactly how the header must look:
  `Authorization: Basic <base64>` — Razorpay warns that variants like `BASIC`
  or a quoted token fail.
- Separate test and live key pairs; test mode simulates the whole flow.
- Show the secret once; allow rotation with the old key either killed at once
  or kept alive for 24 hours.

### Webhooks

- Envelope: `entity: "event"`, `account_id`, `event` (`payment.captured`,
  `payment.authorized`, `payment.failed`, `order.paid`), `contains` (the
  entity types inside), `payload` keyed by type, `created_at`:

  ```jsonc
  {
    "entity": "event",
    "account_id": "acc_BFQ7uQEaa7j2z7",
    "event": "payment.captured",
    "contains": ["payment"],
    "payload": { "payment": { "entity": { "id": "pay_DESlfW9H8K9uqM", "entity": "payment", "status": "captured" } } },
    "created_at": 1567674606
  }
  ```

- `contains` lets a receiver know which keys of `payload` to read without
  probing; order events carry both the order and the payment.
- Sign the raw body with HMAC-SHA256 (hex) in `X-Razorpay-Signature`, using a
  per-webhook secret.
- Put a unique `x-razorpay-event-id` on every event, kept across automatic
  retries, as the receiver's dedupe key.
- Any non-`2xx` is a failure. Retry with exponential backoff for 24 hours from
  event creation; then **disable the webhook**.

---

## Recognisable markers

1. `"entity": "payment"` / `"entity": "collection"` on everything.
2. Order → checkout → `hmac_sha256(order_id + "|" + payment_id)` verification.
3. Errors with `source`, `step` and `reason`, mirrored as `error_*` fields on
   the payment.
4. `count` + `skip` + `from` / `to` list parameters.
5. `X-Razorpay-Signature` and `x-razorpay-event-id` on webhooks.

---

## Do not copy

- **Empty maps as empty arrays.** `notes` is an object on an order
  (`{"key1": "value3"}`) and `[]` on the payment inside a webhook. Serialize
  empty maps as `{}`; a type that changes with emptiness breaks typed clients.
- **The string `"null"`.** The documented payout error has `"reason": "null"`
  beside a real `"step": null`. Emit JSON `null`.
- **Idempotency only where it hurt first.** Payouts got a mandatory key; orders
  and refunds rely on the merchant's `receipt` and order state. Accept one
  `Idempotency-Key` header on every create.
- **Offset pagination over time windows.** `skip` shifts when new records
  arrive. Use a cursor.
- **One success status.** "All successful Razorpay API responses return with
  HTTP Status code 200." Use `201` for creates and `202` for work that is
  only queued, so clients can tell them apart without reading `status`.
- **Unix seconds.** Compact and unreadable. Use RFC 3339.

---

## Sources

Razorpay documentation, read 2026-12-29:
[understand the API](https://razorpay.com/docs/api/understand/) ·
[authentication](https://razorpay.com/docs/api/authentication/) ·
[errors](https://razorpay.com/docs/errors/) ·
[create an order](https://razorpay.com/docs/api/orders/create/) ·
[fetch all payments](https://razorpay.com/docs/api/payments/fetch-all-payments/) ·
[standard checkout integration steps](https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps/) ·
[payout idempotency](https://razorpay.com/docs/api/x/payout-idempotency/) ·
[make an idempotent payout request](https://razorpay.com/docs/api/x/payout-idempotency/make-request/) ·
[webhooks](https://razorpay.com/docs/webhooks/) ·
[payments webhook payloads](https://razorpay.com/docs/webhooks/payments/) ·
[validate and test webhooks](https://razorpay.com/docs/webhooks/validate-test/)

Not verified: HTTP status codes for errors (the errors page lists only `200`);
the full list of `code`, `source`, `step` and `reason` values; the webhook
response timeout and ordering guarantees; rate-limit numbers; the
`rzp_test_` / `rzp_live_` key prefixes (not on the pages read); the auto-refund
period for uncaptured payments; whether "14 characters" includes the prefix.
The `metadata` values in the error example are placeholders; the webhook
payload is abridged.
