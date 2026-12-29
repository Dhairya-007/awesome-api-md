# API.md — Wise style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Wise Platform API.
>
> **Pick this style when** your API moves money across borders or anything
> else priced at a moment in time, where a caller must lock a price before
> committing, where the fields a request needs depend on the route it takes,
> and where regulators can demand a second factor in the middle of a call.
>
> **Do not pick it when** your request shapes are fixed and known at compile
> time. The requirements-discovery half of this style is a lot of machinery
> for an API that does not need it.

## Identity in one line

A quarterly calendar version in the path, quote-then-transfer with a
client-chosen UUID for idempotency, server-described form requirements, and
strong customer authentication as a `403` with a one-time token.

---

## Rules

### Versions: a calendar quarter in the path

- Name versions by year and quarter and put them first in the path:

  ```text
  https://api.wise.com/2026Q4/transfers
  https://api.wise-sandbox.com/2026Q4/transfers
  ```

- Release **quarterly**, with three named states: *Preview* (where breaking
  changes land), *Latest*, and *Active*. Each quarter Preview becomes Latest
  and the old Latest becomes Active.
- Breaking changes — removing or renaming a field, changing its type or
  meaning, adding a required parameter — go into Preview only.
- Active versions have no fixed lifespan. Give **at least 6 months' notice**
  of a sunset, by email and changelog.
- For the rare emergency break of an Active version (security, compliance),
  send `Sunset` (RFC 8594) with the end of the grace period, and let clients
  opt in early with a named header:
  `X-Wise-Api-Breaking-Change: post-quotes-location-required`.
- State what the policy does not cover. Wise's excludes webhooks and
  sensitive card-details endpoints.

### Price first, commit second

- Split a priced operation into **a quote and an execution**. A quote is its
  own resource with a UUID `id`, `sourceCurrency`, `targetCurrency`,
  `sourceAmount`, `targetAmount`, `rate`, `rateType` (`FIXED` or `FLOATING`),
  `rateExpirationTime`, `expirationTime` and `status`
  (`PENDING`, `ACCEPTED`, `FUNDED`, `EXPIRED`).
- Return the options the caller can pick from inside the quote
  (`paymentOptions`), with fees per option, so the caller chooses before
  committing.
- The execution references the quote by ID and **consumes it**: "You can only
  create one transfer per one quote."

  ```jsonc
  // POST /2026Q4/transfers
  {
    "targetAccount": 8692237,
    "quoteUuid": "8fa9be20-ba43-4b15-abbb-9424e1481050",
    "customerTransactionId": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "details": { "reference": "Invoice 2026-001" }
  }
  ```

### Idempotency as a required body field

- Make the idempotency key **required** on the money-moving create:
  `customerTransactionId`, a UUID. On error or timeout, retry with the same
  value; repeats are "treated as repeat messages and will not create duplicate
  transfers." Tell clients to cap retries and back off.
- Where a header is more natural (profile creation), Wise uses
  `X-idempotence-uuid`. Pick one mechanism for your API; see *Do not copy*.

### Let the server describe the form

The idea most worth stealing for any API whose inputs vary by context.

- Offer a requirements endpoint that takes the **same body** as the real call
  and returns the fields that body still needs:
  `POST /2026Q4/transfer-requirements`.
- Describe each field as data:

  ```jsonc
  [{
    "type": "transfer",
    "fields": [{
      "name": "Source of funds",
      "group": [{
        "key": "sourceOfFunds",
        "type": "select",
        "required": true,
        "refreshRequirementsOnChange": true,
        "valuesAllowed": [
          { "key": "verification.source.of.funds.salary", "name": "Salary" },
          { "key": "verification.source.of.funds.other",  "name": "Other" }
        ]
      }]
    }]
  }]
  ```

- Include validation the client can run locally: `validationRegexp`,
  `minLength`, `maxLength`, `validationAsync`, and display hints
  (`displayFormat`, `example`).
- `refreshRequirementsOnChange: true` means "re-POST once this is set — more
  fields may appear." The client loops until nothing new appears.
- Tell integrators not to hard-code the result: requirements change per
  currency route and over time.

### Strong customer authentication mid-request

- When an action needs a second factor, reject it with `403` and hand back a
  token in headers rather than an error body:

  ```text
  HTTP/1.1 403 Forbidden
  x-2fa-approval: bb676aeb-7c4d-4930-bb55-ab949fd3fd87
  x-2fa-approval-result: REJECTED
  ```

- The token has its own status resource listing the challenges to clear
  (`PIN`, `SMS`, `WHATSAPP`, `VOICE`, `FACE_MAP`, device fingerprint), each
  with `required` and `passed`, plus a `validity` in seconds (3600).
- The client clears challenges against per-factor verify endpoints, then
  **replays the original request** with the cleared token in `x-2fa-approval`.
  The original operation never needs a separate "confirm" endpoint.

### Tracing

- Accept an optional `X-External-Correlation-Id` (UUID, max 36 characters,
  ignored if longer) and echo it on the response. Say that you do not store it,
  so callers keep PII out of it.
- Return your own `x-trace-id` on every response for support.

### Errors (newer endpoints)

- RFC 9457 problem details with a **relative** `type` from a short fixed set:
  `/errors/types/validation`, `/errors/types/domain`, `/errors/types/access`,
  `/errors/types/internal`. Add `code` for domain and access errors and an
  `errors` array of `{ code, ref }` for validation:

  ```jsonc
  {
    "type": "/errors/types/domain",
    "title": "Conflict",
    "status": 409,
    "detail": "Cannot submit message for case in final state: RESOLVED",
    "instance": "/public/v2/cases/12345678/messages",
    "code": "operation_not_supported"
  }
  ```

- Field-level codes are a small vocabulary: `parameter_missing`,
  `parameter_invalid`, `invalid_value`, `invalid_request`.

### Authentication

- Bearer JWTs throughout, from three sources: user tokens via OAuth 2.0
  (12 hours, refreshable), client-credentials tokens from `POST /oauth/token`
  (12 hours, no refresh), and personal tokens with deliberately limited
  access.
- For the most sensitive endpoints, require a **request signature in addition
  to** the bearer token: `X-Signature` plus `X-Signature-Timestamp`, accepted
  within 300 seconds of server time.

### Webhooks

- Envelope: `data`, `subscription_id`, `event_type` (`balances#update`),
  `schema_version` (semver, `"2.0.0"`), `sent_at`. Version the **event
  schema**, separately from the API.
- Sign the body with an RSA key and SHA-256, Base64, in `X-Signature-SHA256`;
  publish the public keys. Mark tests with `X-Test-Notification: true`.
- Give every delivery an `X-Delivery-Id` shared by all its automatic retries —
  the receiver's idempotency key.
- Success is `2xx` within 5 seconds. Retry with exponential backoff from 1
  minute up to a 24-hour cap, then daily; honour `Retry-After`; give up after
  three tries on `400`, `401`, `403`, `404`, `405`, `409`, `410`, `417`, `422`.
- Order is not guaranteed. Put an event-time field in the payload
  (`data.occurred_at`, millisecond precision from schema 4.0.0) and, where
  order within a transaction matters, a monotonic `step_id`.

---

## Recognisable markers

1. `/2026Q4/` as the first path segment.
2. Quote → transfer, with `quoteUuid` consumed once.
3. `customerTransactionId` as a required UUID on transfer creation.
4. Requirements endpoints returning `fields[].group[]` with
   `refreshRequirementsOnChange`.
5. `403` + `x-2fa-approval` one-time tokens replayed on the original request.

---

## Do not copy

- **Two generations of versioning at once.** Legacy endpoints still carry
  per-endpoint versions (`/v1/identity/one-time-token/status` next to
  `/2026Q4/one-time-token/sms/verify` in the same flow). If you adopt calendar
  versions, put every endpoint on them from day one.
- **Three idempotency mechanisms.** A body field on transfers, an
  `X-idempotence-uuid` header on profiles, and quote consumption elsewhere.
  Use one `Idempotency-Key` header everywhere.
- **Error formats that disagree with themselves.** The schema lists
  `/errors/types/internal`, while the server-error example uses
  `/errors/types/server`, and the spec carries several overlapping error
  schemas (`error-response`, `error-response-2`, `access-error`,
  `server-error`). Use one `type` list and one schema for every response.
- **Two names for one token.** The SCA token is `x-2fa-approval` on the
  original request and `One-Time-Token` on the challenge endpoints. One name.
- **Mixed ID types.** Quotes are UUID strings; accounts and profiles are
  `int64`. Choose opaque strings for every ID.

---

## Sources

Wise documentation, read 2026-12-29:
[API reference overview](https://docs.wise.com/api-docs/api-reference) ·
[global versioning](https://docs.wise.com/guides/developer/global-versioning) ·
[SCA over the API](https://docs.wise.com/guides/developer/auth-and-security/sca-over-api) ·
[transfer requirements](https://docs.wise.com/guides/developer/api-guides/transfer-requirements) ·
[correlation ID header](https://docs.wise.com/guides/developer/headers/correlation-id) ·
[webhooks](https://docs.wise.com/guides/developer/webhooks) ·
[webhook event handling](https://docs.wise.com/guides/developer/webhooks/event-handling) ·
[webhook event ordering](https://docs.wise.com/guides/developer/webhooks/event-ordering) ·
[OpenAPI bundle 2026Q4](https://docs.wise.com/_bundle/api-reference/@latest/index.yaml)
(`servers`, `POST /transfers` and its `customerTransactionId`, `quote`,
`error-response`, `validation-error-2`, `server-error`, `X-External-Correlation-Id`,
`x-trace-id`)

Not verified: the HMAC request-signing guide itself (the signing details above
come from the API reference overview); which endpoints require it; the error
format of legacy endpoints; whether `X-idempotence-uuid` replays a response or
only rejects a duplicate; rate-limit numbers and headers; the full list of SCA
challenge types (the guide points to a `ChallengeType` reference not read). The
transfer body above is assembled from the documented refresh example and the
spec.
