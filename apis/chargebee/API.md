# API.md — Chargebee style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Chargebee's Billing
> API v2.
>
> **Pick this style when** you run a subscription or billing system — many
> long-lived, frequently mutated resources (subscriptions, invoices,
> customers) that change in the background, where clients must sync state
> from webhooks that arrive late, twice, or out of order.
>
> **Do not pick it when** you want REST semantics for updates and deletes.
> Every Chargebee write is a `POST`, and the error statuses lean heavily on
> `400`.

## Identity in one line

A tenant subdomain, `GET` to read and `POST` for everything else, list
entries that bundle related objects, opaque `next_offset` paging, a
millisecond `resource_version` for ordering, and errors typed by how the
client should handle them.

---

## Rules

### URLs and verbs

- One host per tenant, version in the path:
  `https://{site}.chargebee.com/api/v2/customers`. The test site and live site
  are separate tenants with separate keys.
- **Two verbs.** `GET` reads and lists; `POST` creates, updates, cancels and
  deletes. Actions are sub-paths, not methods.
- Requests are form-encoded; responses are JSON. Nested parameters use
  bracket notation, and list filters put the operator in brackets:
  `first_name[is]=John&email[is]=john@test.com`.

### Response envelopes

- **Wrap every resource in a key named after its type**:
  `{ "customer": { ... } }`. A response can carry several related resources
  side by side (`customer` and `card`).
- Lists are `{ "list": [ ... ], "next_offset": "..." }`, where **each entry is
  itself a map of resources**:

  ```jsonc
  {
    "list": [
      { "customer": { "id": "__test__KyVnHhSBWlC1T2cj", "object": "customer", "email": "john@test.com" },
        "card": { /* ... */ } }
    ],
    "next_offset": "[\"1517505747000\",\"230000000137\"]"
  }
  ```

  The client gets the related object without a second call, and the shape is
  identical whether one or three resources come back.
- Every object carries `object` (its type), `created_at` and `updated_at`
  (Unix seconds) and a `resource_version` (**milliseconds**), plus a
  `deleted` flag for soft-deleted records.

### Pagination

- `limit` (default 10, min 1, max 100) and an opaque `offset` (up to 1000
  characters). Echo `next_offset` only when more results exist; the client
  passes it back as `offset` unchanged.
- Hide soft-deleted resources by default; let clients opt in with
  `include_deleted=true`, and mark those with `deleted: true`.

### Errors typed by handling routine

- A flat JSON body:

  ```jsonc
  {
    "message": "Subscription cannot be created as the payment collection failed. Gateway Error: Card declined.",
    "type": "payment",
    "api_error_code": "payment_processing_failed",
    "param": "card[number]",
    "error_cause_id": "<gateway-normalised cause>",
    "http_status_code": 400
  }
  ```

- **`type` groups errors by what the client should do**, not by where they
  came from: `payment` (show the customer a message), `invalid_request`
  (a bug in the integration), `operation_failed` (temporary; retry). Errors
  with no `type` are setup problems (authentication, site configuration).
  SDKs map each type to an exception class.
- `api_error_code` is the specific cause and always present:
  `payment_processing_failed`, `resource_not_found` (404), `param_wrong_value`,
  `duplicate_entry`, `invalid_state_for_request` (409), `lock_timeout` (429),
  `api_request_limit_exceeded` (429), `site_read_only_mode` (503).
- `param` names the offending parameter exactly as written in the cURL docs.
  A bad path parameter is `resource_not_found` without `param`.
- `error_cause_id` normalises **gateway** errors across payment providers, so
  a decline from any gateway maps to one code.
- `message` is for developers, never for end customers.
- Tell clients to keep a default branch: new codes may be added.

### Idempotency

- `chargebee-idempotency-key` on `POST`, up to 100 characters; recommend a
  UUID. Ignore it on `GET`.
- A replay returns the saved response with `chargebee-idempotency-replayed:
  true`.
- Compare the **URI path, body and headers** of a retry with the original;
  a mismatch is `422` (`unable_to_process_request`). A request still in flight
  is `409` with `retry-after`. An empty or over-long key is `400`.
- **Cache `5xx` results** within the window too, so a retry returns the same
  error; a client that wants a fresh attempt sends a new key.
- The window is **30 minutes**. State which endpoints are excluded (estimates).

### Concurrency and rate limits

- **Serialise concurrent writes to one resource** and fail the excess with
  `lock_timeout` (`429`) rather than interleaving them.
- Publish per-plan limits per minute (live: 150 / 1000 / 3500; test: 150) and
  separate concurrency limits for `GET` and `POST`. `429` may carry
  `Retry-After`; back off with jitter.

### Authentication

- HTTP Basic, API key as username, empty password: `-u {site_api_key}:`.
- Offer key types by power — full-access, read-only, publishable — and tell
  customers to use one key per integration, named `<service>-<date>`, rotated
  at least every three months.
- Let the customer audit a key: every `POST` produces an event whose `source`
  is `api` and which names the key.

### Events and webhooks

- Every change is an **event** you can also read through the API:

  ```jsonc
  {
    "id": "ev_16BPgETyVrQbiGhA",
    "occurred_at": 1702645601,
    "source": "admin_console",
    "user": "sarah@sarah.com",
    "object": "event",
    "api_version": "v2",
    "event_type": "subscription_created",
    "content": { "subscription": { /* ... */ } },
    "webhooks": [ { "id": "whv2_Azz5aITsMVdKtVWV", "webhook_status": "not_applicable", "object": "webhook" } ]
  }
  ```

- `source` and `user` say **who** caused the change; `api_version` says how
  `content` is shaped. `content` uses the same type-keyed envelope as the API.
- Each event records the delivery status per configured webhook.
- Webhooks are `POST application/json`; success is any `2XX`; failures retry
  with increasing delays for up to 2 days. Dedupe on event `id` and keep IDs
  for about 3 days 7 hours.
- **Order with `resource_version`**: process an incoming resource only if its
  `resource_version` is greater than the one you stored.

---

## Recognisable markers

1. `https://{site}.chargebee.com/api/v2/...` and `POST` for every write.
2. `{ "list": [ { "customer": {...}, "card": {...} } ], "next_offset": ... }`.
3. Errors with `type` (`payment` / `invalid_request` / `operation_failed`) and
   `api_error_code`.
4. `resource_version` in milliseconds for ordering webhooks.
5. `chargebee-idempotency-key` and `chargebee-idempotency-replayed`.

---

## Do not copy

- **`POST` for deletes and updates.** Clients and proxies cannot tell a safe
  retry from an unsafe one by method. Use `PATCH`, `PUT` and `DELETE`.
- **"We predominantly use the `400` error code."** A `duplicate_entry`, a
  coupon limit and a declined card all arrive as `400`. Use `409`, `422` and
  `402` for what they mean.
- **`429` for a lock timeout.** Contention on one resource is not rate
  limiting; clients that back off globally slow everything down. Use `409`.
- **Webhook authentication by Basic auth or a secret in the URL.** Neither
  proves the body is intact; Chargebee's own advice is to re-fetch the event.
  Sign the body (see [Standard Webhooks](../standard-webhooks/API.md)).
- **A 30-minute idempotency window** next to webhook retries that span two
  days. Keep keys for at least as long as your own retries last.
- **Three time units.** `created_at` in seconds, `resource_version` in
  milliseconds. Use RFC 3339 for times and an integer counter for versions.
- **Deprecated attributes kept alongside new ones** (`error_code` beside
  `api_error_code`). Remove them in the next version instead.

---

## Sources

Chargebee API documentation, read 2026-12-29:
[getting started](https://apidocs.chargebee.com/docs/api/getting-started) ·
[authentication](https://apidocs.chargebee.com/docs/api/auth) ·
[error handling and rate limits](https://apidocs.chargebee.com/docs/api/error-handling) ·
[idempotency](https://apidocs.chargebee.com/docs/api/idempotency) ·
[events](https://apidocs.chargebee.com/docs/api/events) ·
[customers](https://apidocs.chargebee.com/docs/api/customers) ·
[list customers](https://apidocs.chargebee.com/docs/api/customers/list-customers)

Not verified: the documented error samples did not render, so the error body
above is assembled from the attribute list (`param` and `error_cause_id`
values are placeholders, and `http_status_code` is named only on the getting
started page); the `next_offset` value is illustrative; the full set of list
filter operators beyond `[is]`; the exact webhook retry schedule (on a
product-docs page not read); the concurrency limit numbers, which were cut off
in the page text.
