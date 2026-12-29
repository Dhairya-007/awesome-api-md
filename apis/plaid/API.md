# API.md — Plaid style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Plaid's API.
>
> **Pick this style when** your API brokers access to data the user holds
> somewhere else — a bank, a payroll system, a health record — so the
> integration is a token exchange followed by long-lived reads of a
> connection that can break at any time for reasons outside anyone's control.
> It also fits when you want an incremental sync feed rather than lists.
>
> **Do not pick it when** you want REST semantics, HTTP caching or a resource
> URL a browser can open. Every Plaid call is a `POST` with a JSON body.

## Identity in one line

RPC-style `POST /noun/verb` calls, credentials in the body, a connection
("Item") behind a non-expiring `access_token`, `added` / `modified` / `removed`
sync cursors, and errors you branch on by `error_type` + `error_code`.

---

## Rules

### Transport and paths

- **Every endpoint is `POST`** with `Content-Type: application/json`; every
  response is JSON. Paths read as `noun/verb`:

  ```text
  POST /link/token/create
  POST /item/public_token/exchange
  POST /item/get
  POST /item/remove
  POST /transactions/sync
  POST /transfer/authorization/create
  ```

- One host per environment, not a flag: `https://sandbox.plaid.com`,
  `https://production.plaid.com`.
- HTTPS with TLS 1.2 only. Say what you refuse, not just what you accept.
- Fields are `snake_case`; event and error identifiers are `UPPER_SNAKE`.

### Credentials and the token exchange

- Authenticate with `client_id` and `secret` **in the body**, or in the
  `PLAID-CLIENT-ID` and `PLAID-SECRET` headers. Prefer the headers in your
  own design; see *Do not copy*.
- Model the user's connection to the third party as a first-class object (an
  **Item**, "a login at a financial institution") with an `item_id` that is
  always unique.
- Connect through a three-token handshake, each with a different lifetime:
  1. The server creates a `link_token` (`/link/token/create`).
  2. The client-side flow returns a `public_token` that **expires after 30
     minutes** and is safe to pass through a browser.
  3. The server swaps it for an `access_token` and `item_id`
     (`/item/public_token/exchange`) and stores both.
- The `access_token` does not expire. Give callers a rotation endpoint
  instead (`/item/access_token/invalidate` returns a new token and kills the
  old one) and a removal endpoint that invalidates it for good
  (`/item/remove`).
- Make the environment visible in the token: sandbox tokens begin
  `access-sandbox-`.

### Request IDs

- Put a `request_id` in **every** response body — success and failure — and in
  a header for binary responses. It is the support handle.

### Sync instead of list

- For data that changes underneath the client, replace "list since date" with
  a cursor feed that reports **deltas**:

  ```jsonc
  // POST /transactions/sync  { "access_token": "...", "cursor": "...", "count": 100 }
  {
    "added":    [ /* new since cursor */ ],
    "modified": [ /* changed since cursor */ ],
    "removed":  [ /* deleted since cursor */ ],
    "next_cursor": "tVUUL15lYQN5rBnfDIc1I8xudpGdIlw9nsgeXWvhOfkECvUeR663i3Dt1uf/94S8ASkitgLcIiOSqNwzzp+bh89kirazha5vuZHBb2ZA5NtCDkkV",
    "has_more": false,
    "request_id": "45QSn"
  }
  ```

- An omitted `cursor` means "from the beginning of history." `count` defaults
  to 100, maximum 500. Each array is ordered by ascending last-modified time.
- Tell clients what to do when the data moves mid-pagination: track the cursor
  from the **first** page of an update, and if any page fails (Plaid's
  `TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION`), restart the whole loop from
  that cursor rather than retrying one page.
- Return empty arrays, not an error, when data is not ready yet.
- Pair the feed with a webhook (`SYNC_UPDATES_AVAILABLE`) that tells the
  client *when* to sync, so it never polls.

### Money and signs

- Document the sign convention once, in words. Plaid's: `amount` is
  **positive when money moves out** of the account and negative when it comes
  in.
- In money-movement endpoints, amounts are decimal strings with two digits
  (`"10.00"`).

### Idempotency where money moves

- Accept an `idempotency_key` in the body of money-moving creates
  (`/transfer/authorization/create`): client-generated, at most 50 characters,
  expiring after **48 hours**, after which it may be reused.
- Make the second step idempotent by construction: `/transfer/create` takes the
  `authorization_id` and returns the existing transfer if one already exists.
- Split risky writes into **authorise, then execute**. The authorisation
  returns a `decision` of `approved`, `declined` or `user_action_required`,
  with a `decision_rationale` that is always set when declined.

### Errors

- One flat object, branched on by **two** fields:

  ```jsonc
  // HTTP 400
  {
    "error_type": "ITEM_ERROR",
    "error_code": "ITEM_LOGIN_REQUIRED",
    "error_code_reason": null,
    "error_message": "the login details of this item have changed ...",
    "display_message": null,
    "request_id": "HNTDNrA8F1shFEW",
    "causes": [],
    "status": 400,
    "documentation_url": "https://plaid.com/docs/errors/item/#item_login_required",
    "suggested_action": null
  }
  ```

- `error_type` is the broad category (`INVALID_REQUEST`, `INVALID_INPUT`,
  `ITEM_ERROR`, `INSTITUTION_ERROR`, `RATE_LIMIT_EXCEEDED`, `API_ERROR`,
  `IDEMPOTENCY_ERROR`, ...); `error_code` is the specific one. Both are "safe
  for programmatic use."
- **Separate the developer message from the user message.** `error_message`
  is for developers and "may change over time and is not safe for programmatic
  use"; `display_message` is text safe to show an end user, or `null`.
- `causes` breaks a multi-Item failure down per Item. `documentation_url` and
  `suggested_action` turn the error into an instruction.
- Status ranges carry ownership: `4xx` is the developer's or user's problem,
  `5xx` is yours. Tell clients to branch on `error_code`, not the status.
- **Model "the connection broke" as an error state of the Item**, not as a
  transport failure: `ITEM_LOGIN_REQUIRED` means "send the user back through
  the flow in update mode."

### Versioning

- Pin with `Plaid-Version: 2020-09-14`, a release date. A request without it
  uses the default configured in the dashboard.
- SDKs pin to the latest version at their release.
- **New enum values are non-breaking**, explicitly including new `error_type`s
  and `error_code`s, as are new response fields. Write that in your docs so
  clients build `default:` branches.

### Webhooks

- Configure the URL per connection, in the request that creates it (the
  `webhook` parameter of `/link/token/create`).
- Payloads are flat and typed by two fields: `webhook_type` (`TRANSACTIONS`)
  and `webhook_code` (`SYNC_UPDATES_AVAILABLE`), plus `item_id` and
  `environment`.
- Sign with a **JWT** in the `Plaid-Verification` header: `alg` must be
  `ES256`, `kid` names a key fetched from `/webhook_verification_key/get`, the
  `request_body_sha256` claim binds the body, and `iat` must be under 5
  minutes old.
- Receivers answer `2xx` within 10 seconds. Retry for up to 24 hours, each
  delay four times the last, starting at 30 seconds; honour `Retry-After` on
  `429` (up to 4 hours); treat other `4xx` (except `408`, `425`, `429`) as
  permanent. Promise neither order nor uniqueness.

---

## Recognisable markers

1. `POST /noun/verb` for everything, including reads.
2. `added` / `modified` / `removed` with `next_cursor` and `has_more`.
3. `error_type` + `error_code` with a separate `display_message`.
4. The `link_token` → `public_token` → `access_token` exchange around an Item.
5. `webhook_type` + `webhook_code` payloads signed by an ES256 JWT.

---

## Do not copy

- **Reads as `POST`.** Nothing can be cached, linked or retried by
  intermediaries, and logs show the same verb for a read and a transfer. Use
  `GET` for reads unless the request must carry secrets you cannot put in a
  header.
- **Secrets in the request body.** A body is logged by more tools than an
  `Authorization` header is redacted by. Use headers only.
- **Access tokens that never expire.** Rotation is opt-in, so most are never
  rotated. Issue expiring tokens with refresh, or force rotation on a
  schedule.
- **Forty-odd `error_type` values.** A category list that long is a code list.
  Keep categories to a handful and let `error_code` carry the detail.
- **Status codes you are told to ignore.** If clients should branch on
  `error_code`, the statuses are still read by every proxy and dashboard; make
  them precise anyway.

---

## Sources

Plaid documentation, read 2026-12-29:
[API overview](https://plaid.com/docs/api/) ·
[versioning](https://plaid.com/docs/api/versioning/) ·
[errors](https://plaid.com/docs/errors/) ·
[Item errors](https://plaid.com/docs/errors/item/) ·
[Items](https://plaid.com/docs/api/items/) ·
[Transactions](https://plaid.com/docs/api/products/transactions/) ·
[Transactions webhooks](https://plaid.com/docs/transactions/webhooks/) ·
[initiating transfers](https://plaid.com/docs/api/products/transfer/initiating-transfers/) ·
[webhooks](https://plaid.com/docs/api/webhooks/) ·
[webhook verification](https://plaid.com/docs/api/webhooks/webhook-verification/) ·
[OpenAPI spec 2020-09-14](https://github.com/plaid/plaid-openapi/blob/master/2020-09-14.yml)
(`PlaidError` fields, `SyncUpdatesAvailableWebhook`, the
mutation-during-pagination guidance)

Not verified: the documented `ITEM_LOGIN_REQUIRED` example has only five fields;
the fuller error above adds the other `PlaidError` fields from the spec with
placeholder values, and its `documentation_url` value is illustrative; the
`next_cursor` and `request_id` values in the sync example are illustrative;
the HTTP status of most error codes; rate-limit numbers and headers;
`link_token` lifetime; whether production access tokens carry an
`access-production-` style prefix.
