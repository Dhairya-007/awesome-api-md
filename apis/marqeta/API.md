# API.md — Marqeta style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Marqeta's Core API
> for card issuing.
>
> **Pick this style when** your platform is infrastructure that customers
> build products on — card programs, accounts, ledgers — so each customer
> gets its own environment, its own records are keyed by tokens it chose,
> and your system sometimes has to *call the customer* synchronously for a
> decision (fund this authorisation or not).
>
> **Do not pick it when** you need a consistent error body or decimal-safe
> money. Both are weak spots, as *Do not copy* explains.

## Identity in one line

`/v3` on a per-program host, client-chosen `token`s as primary keys and
idempotency keys at once, `count` / `start_index` / `is_more` lists,
`fields=` and `expand=` to shape reads, six-digit error codes whose first
three digits are the HTTP status, and batched webhooks with Basic auth.

---

## Rules

### Hosts and versions

- One shared sandbox, and **one production host per customer program**:

  ```text
  https://sandbox-api.marqeta.com/v3
  https://programname-api.marqeta.com/v3/users
  ```

- The version is a path segment, incremented only for backwards-incompatible
  releases; minor changes ship in place.
- Methods are `POST` (create), `PUT` (update) and `GET`. Treat all input as
  case-sensitive unless stated otherwise.
- `Content-Type: application/json` on `POST`/`PUT`; `Authorization` on every
  request.

### Tokens: the client names the record

The idea that defines this style.

- Every resource's identifier is a `token`, and **the client may choose it** on
  create: `POST /users` with `"token": "my_user_01"`, `POST /cards` with
  `"token": "my_user_01_card_02"`. If the client omits it, the platform
  generates one.
- That same token is the **idempotency key**: "All Core API `POST` calls are
  idempotent capable when the primary token is set in the request object." A
  retry with identical content and token returns `201` again instead of a
  duplicate.
- Relationships are token fields named after the target type: `user_token`,
  `card_product_token`.
- The integrator's own IDs become the platform's IDs, so no mapping table is
  needed and every log line is readable on both sides.

### Shaping reads

- **Sparse fieldsets** on most `GET`s: `?fields=field_1,field_2`; commas also
  separate nesting levels (`field_1.field_2`).
- **Expansion** of related objects where supported: `GET /cards/{token}?expand=user`
  embeds the `user` object next to `user_token`. Allowed values are listed per
  endpoint (`user`, `cardproduct` on `/cards`).

### Lists

- Offset paging with explicit indices: `count` (1–100, default 5),
  `start_index` (default 0), `sort_by` (default `-lastModifiedTime`; prefix
  `-` for descending).
- The envelope reports exactly which slice was returned:

  ```jsonc
  { "count": 10, "start_index": 0, "end_index": 9, "is_more": true, "data": [ /* ... */ ] }
  ```

- Sort by the **system** field names `lastModifiedTime` and `createdTime`
  (camelCase), even though responses spell them `last_modified_time` and
  `created_time`. See *Do not copy*.

### Errors

- Six-digit error codes **whose first three digits are the HTTP status**:
  `400001` "Invalid input(s) detected", `400008` "Missing a required field",
  `400013` "Card not found". A code alone tells you the status class.
- Keep **errors** (your request was wrong) separate from **transaction
  response codes** (an issuer or network decided), and document them in
  different places.
- Status codes used: `200`, `201`, `204` (on `DELETE`), `400` validation,
  `401`, `403`, `405` (e.g. `PUT` on a read-only resource), `413` (body or
  `count` too large), **`422` for velocity-rule violations or insufficient
  funds**, `429`, `500`, `502`, `503`, `504`.

### Authentication levels in one header

- HTTP Basic, always with the **application token as username**. What goes in
  the password sets the authority of the call:

  | Password | Authority |
  |---|---|
  | (none) | Public endpoints only |
  | Admin access token | Everything in the program |
  | User access token | Everything belonging to one user (expires after 2 hours) |
  | Single-use access token | One request as one user |
  | Client access token | Displaying one card's sensitive data (expires after 5 minutes) |

- Issue user and single-use tokens through API calls (`POST /users/auth/login`,
  `/users/auth/onetime`, `/users/auth/clientaccesstoken`), and throttle them:
  at most three token requests in 60 seconds, then `401`.
- Let customers mint and revoke admin tokens themselves (up to 20 per
  application), with configurable expiry.

### Rate limits

- One aggregated limit **per program**, sized from its history, across all
  Core API calls — with authorisation traffic excluded so card spending is
  never throttled by back-office jobs. `429` means resubmit later.

### Calling the customer: Gateway JIT Funding

- When a cardholder spends on a JIT-funded account, the platform sends a
  **funding request to the customer's gateway endpoint** and waits for an
  approve or deny decision based on the customer's own rules. The customer
  keeps its own ledger.
- Record who decided when the normal path failed: `standin_by`
  (`NETWORK`, ...) and `standin_reason` (`issuer_timeout`,
  `issuer_unavailable`, `acquirer_issue`) on the transaction.

### Webhooks

- Subscribe by event type, by base-type wildcard (`transaction.*`,
  `cardtransition.*`) or all events (`*`).
- **Batch** notifications of the same type, at most 10 per message, keyed by
  the resource type:

  ```jsonc
  { "transactions": [ { "type": "authorization", "state": "DECLINED", "token": "...", "created_time": "..." } ] }
  ```

- Authenticate deliveries with **Basic auth credentials the customer sets**
  on the webhook (`basic_auth_username`, `basic_auth_password`), and optionally
  sign them with HMAC-SHA256 (or legacy SHA-1) in `X-Marqeta-Signature`,
  choosing the algorithm per webhook (`signature_algorithm`).
- Only `200` is success. Retry 10 times with intervals growing by powers of
  four (4 s, 16 s, 64 s, ...) up to just over 12 days. Notifications may
  repeat or arrive out of order: order by `created_time`.
- Offer a ping endpoint for health checks that is never retried.

---

## Recognisable markers

1. Client-chosen `token` as both primary key and idempotency key.
2. `programname-api.marqeta.com/v3`.
3. `{ count, start_index, end_index, is_more, data }`.
4. Six-digit codes like `400013` beginning with the HTTP status.
5. Basic auth where the password type sets the access level.

---

## Do not copy

- **An error body that is just a key named after the status.** The documented
  validation error is `{ "bad request": "Card product not found." }` — a key
  with a space, no code field. Return the six-digit code in a structured body
  (`{ "error_code": "400016", "error_message": "..." }`) or use
  [RFC 9457](../rfc9457/API.md).
- **Money as a JSON float.** `"amount": 3.50` in a transaction. Use integer
  minor units or a decimal string.
- **Sort fields that do not match response fields.** `sort_by=lastModifiedTime`
  for a field returned as `last_modified_time`. One name per field.
- **`422` for insufficient funds.** It is a business refusal of a valid
  request; [Stripe's](../stripe/API.md) `402` fits better, and `422` stays for
  invalid content.
- **Idempotency only when the client sets the token.** Clients that let you
  generate IDs get no retry safety. Also accept an `Idempotency-Key` header.
- **A default page size of 5.** Every list call returns almost nothing unless
  the client remembers `count`. Default to 50 or more.
- **Basic auth as the primary webhook defence.** A static shared password
  proves nothing about the body. Make the signature mandatory.

---

## Sources

Marqeta documentation, read 2026-12-29:
[Core API introduction](https://www.marqeta.com/docs/core-api/introduction) ·
[authentication](https://www.marqeta.com/docs/core-api/authentication) ·
[versioning](https://www.marqeta.com/docs/core-api/versioning) ·
[request headers](https://www.marqeta.com/docs/core-api/headers) ·
[sorting and pagination](https://www.marqeta.com/docs/core-api/sorting-and-pagination) ·
[field filtering](https://www.marqeta.com/docs/core-api/field-filtering) ·
[object expansion](https://www.marqeta.com/docs/core-api/object-expansion) ·
[idempotency](https://www.marqeta.com/docs/core-api/idempotency) ·
[rate limiting](https://www.marqeta.com/docs/core-api/rate-limiting) ·
[error codes](https://www.marqeta.com/docs/core-api/errors) ·
[about webhooks](https://www.marqeta.com/docs/developer-guides/about-webhooks) ·
[signature verification](https://www.marqeta.com/docs/developer-guides/signature-verification) ·
[about JIT funding](https://www.marqeta.com/docs/developer-guides/about-jit-funding)

Not verified: how a six-digit error code appears in a response body (the
errors page lists codes but its only body example has none — the structured
body suggested in *Do not copy* is a recommendation, not Marqeta's format);
the Gateway JIT Funding response deadline and message format; the webhook
event payload beyond the batched `transactions` example; whether `DELETE` is
used beyond the `204` row in the status table; program rate-limit numbers.
