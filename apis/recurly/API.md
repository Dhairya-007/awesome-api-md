# API.md — Recurly style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Recurly's v3 API
> (`v2021-02-25`).
>
> **Pick this style when** you want media-type versioning done properly —
> a required version in `Accept`, an echo in the response, deprecation and
> sunset headers, and a `406` that tells the client what it may ask for —
> and when callers look records up by their own keys as often as by yours.
>
> **Do not pick it when** your clients cannot set custom `Accept` headers
> (some low-code tools and browsers via plain links cannot). Without the
> header nothing works.

## Identity in one line

`Accept: application/vnd.recurly.v2021-02-25`, `object: "list"` pages
followed by `next`, `HEAD` for counts, `code-` prefixed natural keys in the
path, and state changes as `PUT /resource/{id}/verb`.

---

## Rules

### Versioning in the media type

The reason to pick this style.

- **Require** a version in `Accept`; a request without one does not succeed:

  ```text
  Accept: application/vnd.recurly.v2021-02-25+json
  ```

- Name versions by approximate release date, `vYYYY-MM-DD`.
- Echo the version that served the request on **every** response:
  `Recurly-Version: recurly.v2021-02-25`.
- Offer an explicit opt-in to drift — `application/vnd.recurly.latest` — so
  "always newest" is a choice the caller makes and owns, never a default.
- Flag a deprecated version on each response, with an ISO 8601 cutoff:

  ```text
  Recurly-Deprecated: TRUE
  Recurly-Sunset-Date: 2017-06-01T00:00:00+00:00
  ```

- Answer an unsupported version with `406` and **list the acceptable values**
  in the body:

  ```jsonc
  {
    "error": {
      "type": "invalid_api_version",
      "message": "That accept header isn't in the format we use to specify an API version. Try one of these instead:",
      "acceptable_accept_headers": ["application/vnd.recurly.v2019-10-10", "application/vnd.recurly.v2021-02-25"]
    }
  }
  ```

- Map SDK major versions to API versions (4.x ↔ `v2021-02-25`), and keep the
  SDKs on semver.

### Hosts, paths and identifiers

- Regional hosts: `https://v3.recurly.com`, `https://v3.eu.recurly.com`.
- Plural `snake_case` collections, nested where ownership is real:
  `/accounts/{account_id}/subscriptions`, `/accounts/{account_id}/invoices`.
- Server IDs are short opaque strings (`e28zov4fw0v2`, max 13 characters).
- **Let a path segment carry either your ID or the caller's key, told apart
  by a prefix**:

  ```text
  GET /accounts/e28zov4fw0v2        # Recurly ID
  GET /accounts/code-bob            # the merchant's account code
  GET /invoices/number-1000         # invoice number
  GET /sites/subdomain-recurly      # site subdomain
  ```

  The caller never needs a lookup call to turn its key into yours. Make the
  natural key (`code`) immutable once set.

### State changes are verbs under the resource

- Use `PUT` on a named action for lifecycle transitions:
  `PUT /subscriptions/{id}/cancel`, `/pause`, `/resume`, `/reactivate`,
  `/convert_trial`; `PUT /invoices/{id}/collect`, `/void`, `/reopen`,
  `/mark_failed`, `/mark_successful`.
- Offer previews of consequential changes as their own endpoints:
  `POST /subscriptions/{id}/change/preview`,
  `GET /subscriptions/{id}/preview_renewal`, `POST /accounts/{id}/invoices/preview`.
- Pending changes are a sub-resource you can read, create and delete:
  `GET|POST|DELETE /subscriptions/{id}/change`.
- Expose summary booleans the client would otherwise compute:
  `has_active_subscription`, `has_past_due_invoice`,
  `has_canceled_subscription`.

### Lists

- One schema for every list:

  ```jsonc
  {
    "object":   "list",
    "has_more": true,
    "next":     "https://v3.recurly.com/accounts?cursor=...",
    "data":     [ /* ... */ ]
  }
  ```

  Clients call `next` until `has_more` is `false`.
- Common parameters: `limit` (1–200, default 20), `order` (`asc`/`desc`,
  default `desc`), `sort` (`created_at` or `updated_at`), `begin_time` and
  `end_time` (ISO 8601, inclusive; UTC when no zone is given).
- Warn about the trap in your own sort: Recurly says you "really only want to
  sort by `updated_at` in ascending order" — in descending order, updated
  records move behind the cursor and are missed.
- Allow fetching a known set in one call: `ids=` with up to 200 comma-separated
  IDs, not combinable with other filters, unknown IDs silently ignored.
- **Count with `HEAD`**: every list endpoint answers `HEAD` with an empty body
  and `Recurly-Total-Records`, honouring the same filters. Counting is then
  opt-in and never slows down a page.

### Errors

- Nest under `error` with a closed `type` enum and per-parameter detail:

  ```jsonc
  {
    "error": {
      "type": "validation",
      "message": "Email is invalid",
      "params": [ { "param": "email", "message": "is invalid" } ]
    }
  }
  ```

- `type` values include `bad_request`, `validation`, `not_found`,
  `unauthorized`, `invalid_api_key`, `invalid_permissions`,
  `invalid_api_version`, `unknown_api_version`, `unavailable_in_api_version`,
  `immutable_subscription`, `simultaneous_request`, `rate_limited`,
  `transaction`, `tax_service_error`, `service_not_available`,
  `internal_server_error`.
- For payment failures (`type: "transaction"`) attach a `transaction_error`
  with `transaction_id`, `category` (`soft`, `hard`, `fraud`,
  `three_d_secure_action_required`, ...), `code`, `decline_code`, `message`,
  `merchant_advice` and `three_d_secure_action_token_id`. The category tells
  the merchant whether to retry; the advice tells them what to do.

### Idempotency

- `Idempotency-Key` on `POST`, `PUT`, `PATCH` and `DELETE`, at most 255
  characters (`400` otherwise); recommend UUID v4.
- An identical request — same key, method, path **and API key** — within
  **1 hour** replays the stored response with `Idempotency-Prior: true`.
- A duplicate while the first is in flight: `409`, `Recurly-Should-Retry:
  true`, and `Retry-After` in seconds. Telling the client *whether* to retry,
  not just when, is worth copying.
- Never cache `429`s; a rate-limited request can be retried freely.

### Rate limits

- Count over a **sliding 5-minute window** against a per-minute figure
  (sandbox 400/min, production 1,000/min), so short bursts pass.
- In production, **only `GET`s count**. Writes that make money are never
  throttled by reads.
- `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` (Unix
  seconds); `429` when exceeded.

### Authentication

- HTTP Basic with the API key as username and an empty password.

### Webhooks

- Prefer JSON notifications; sign them in `recurly-signature` as
  `<unix-ms-timestamp>,<hex-sig>[,<hex-sig>...]`, where each signature is
  HMAC-SHA256 over `timestamp + "." + raw_body`.
- On key regeneration keep both keys valid for 24 hours and send a signature
  for each; the notification is valid if exactly one matches.
- Retry failures up to ten times at roughly `10 + x * 2^(x+5)` seconds.
- Say in the docs that webhooks are alerts, to be used together with API
  reads — not the only source of truth.

---

## Recognisable markers

1. `Accept: application/vnd.recurly.vYYYY-MM-DD` required, echoed as
   `Recurly-Version`.
2. `code-bob` / `number-1000` / `subdomain-x` in path segments.
3. `{ "object": "list", "has_more", "next", "data" }` and `HEAD` with
   `Recurly-Total-Records`.
4. `PUT /subscriptions/{id}/pause` style lifecycle verbs.
5. `Idempotency-Prior: true` and `Recurly-Should-Retry: true`.

---

## Do not copy

- **`DELETE` that does not delete.** `DELETE /accounts/{id}` deactivates the
  account and has a matching `/reactivate`. If it is reversible, make it a
  state change (`PUT .../deactivate`); keep `DELETE` for deletion.
- **Money as floats.** `unit_amount` is a `number` with `format: float`. Use
  integer minor units or a decimal string.
- **Unsigned XML webhooks.** The older format cannot be verified at all.
  Ship one signed format.
- **A sort order that silently drops records.** If `desc` by `updated_at` is
  unsafe, reject it instead of documenting the hazard.
- **`ids` that ignores unknown IDs.** A missing record should be visible —
  return it in an `errors` list or `404` the request.
- **Vendor-prefixed headers for standard concepts.** `Recurly-Sunset-Date`
  predates RFC 8594's `Sunset` and RFC 9745's `Deprecation`. Use those.

---

## Sources

Recurly documentation, read 2026-12-29:
[API v2021-02-25 reference](https://recurly.com/developers/api/v2021-02-25/index.html) and its
[OpenAPI spec](https://recurly.com/developers/api/spec/v2021-02-25.yaml)
(the "Getting Started" sections on versioning, pagination, counting with
`HEAD`, limits and idempotent requests; `securitySchemes`; the `Error` and
`ErrorMayHaveTransaction` schemas; the `account_id`, `invoice_id`, `site_id`,
`ids`, `limit`, `order`, `sort` and `begin_time` parameters; the path list) ·
[webhooks](https://docs.recurly.com/recurly-subscriptions/v2.29/docs/webhooks) ·
[signature verification](https://docs.recurly.com/recurly-subscriptions/v2.29/docs/signature-verification)

Not verified: the JSON webhook payload fields; the webhook timeout and
expected success status; the exact `message` text of a validation error and
the shape of each `params` item beyond `param` (the error example is
illustrative); whether `next` uses a `cursor` parameter (the URL above is
illustrative); the signature timestamp tolerance (the docs give none).
