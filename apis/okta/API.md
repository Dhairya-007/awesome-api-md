# API.md — Okta Management API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an identity-administration API the way Okta's
> Management API works: entities with an explicit **status** that only
> `POST .../lifecycle/{verb}` endpoints can change, HAL `_links` that publish
> which transitions are currently allowed, cursor pagination through `Link`
> headers, and errors with stable `E0000xxx` codes.
>
> **Pick this style when** your core objects (users, devices, accounts) move
> through a governed lifecycle — staged, active, suspended, deprovisioned —
> and you want illegal transitions impossible to express, with every request
> traceable in an audit log.
>
> **Do not pick it when** your resources are plain records with no lifecycle.
> Status-guarded verbs and two-step deletes are friction without one.
>
> **Compared with `apis/auth0`**, the other identity admin API here: Auth0
> leans on metadata buckets and Lucene search; Okta leans on lifecycle state
> machines, SCIM-style filters and hypermedia.

## Identity in one line

`POST /api/v1/users/{id}/lifecycle/suspend` is only legal on an `ACTIVE`
user; `GET /api/v1/users?search=profile.lastName sw "Sm"` pages via
`Link: <...after=...>; rel="next"`.

---

## Rules

### Base, format, tracing

- `https://{yourOktaDomain}/api/v1/...` — the customer's own org subdomain or
  custom domain. HTTPS only.
- JSON only: `Content-Type` and `Accept` are `application/json`. `POST` or
  `PUT` without a body sends `Content-Length: 0`.
- `camelCase` fields; dates in ISO 8601 with milliseconds:
  `YYYY-MM-DDTHH:mm:ss.SSSZ` (`"lastUpdated"`, `"statusChanged"`).
- Return `X-Okta-Request-Id` on **every** response, and record the same ID in
  the audit log (Okta's System Log), so support can trace any call.

### Methods

- `GET` read, `POST` create **or perform a custom action**, `PUT` replace,
  `PATCH` partial update, `DELETE` delete.

### Status is a state machine; verbs change it

The idea worth stealing.

- Entities have a `status`. Users move between `STAGED`, `PROVISIONED`,
  `ACTIVE`, `RECOVERY`, `LOCKED_OUT`, `SUSPENDED` and `DEPROVISIONED`.
- **Status is never written directly.** Each transition is its own `POST`
  under `/lifecycle/`, guarded by the current status:

| Endpoint | Allowed from | Result |
|---|---|---|
| `POST /api/v1/users/{id}/lifecycle/activate` | `STAGED`, `DEPROVISIONED` | `ACTIVE` (asynchronous) |
| `POST .../lifecycle/reactivate` | `PROVISIONED`, `RECOVERY` | `ACTIVE` after the user completes setup |
| `POST .../lifecycle/suspend` | `ACTIVE` | `SUSPENDED` |
| `POST .../lifecycle/unsuspend` | `SUSPENDED` | `ACTIVE` |
| `POST .../lifecycle/unlock` | `LOCKED_OUT` (or blocked `ACTIVE`) | `ACTIVE` |
| `POST .../lifecycle/deactivate` | anything but `DEPROVISIONED` | `DEPROVISIONED` |
| `POST .../lifecycle/reset_factors` | enrolled users | factors unenrolled, status unchanged |

- Side effects are parameters, not separate calls: `?sendEmail=false` on
  activate returns an activation token instead of emailing the user.
- "Only the permitted operations are published as lifecycle operations":
  each user's `_links` lists the transitions valid **now**.

### Deletion takes two steps

- `DELETE /api/v1/users/{id}` on a user that is not `DEPROVISIONED`
  **deactivates** it. A second `DELETE` deletes it permanently.
- Permanent delete is irrecoverable; say so in the docs. Offer
  `Prefer: respond-async` for asynchronous deletion.
- Default list views hide `DEPROVISIONED` users; a filter or search includes
  them.

### Hypermedia

- Objects publish link relations based on their state, as HAL `_links`:
  `"_links": { "self": { "href": "..." }, "next": { "href": "..." } }`.
- Links on items inside a collection "may not reflect the total set of
  operations"; fetch the object by its `self` link before changing state.

### Pagination

- **Cursor-based**, not page numbers: `limit` plus opaque `after` (and
  `before`) cursors.
- The next page is in a `Link` header with `rel="next"`; the current one has
  `rel="self"`. No `next` link means the end.
- Clients **must follow the `Link` URLs** rather than build their own.

### Filtering and search

- `filter` takes a SCIM-style expression on a small set of indexed
  properties: `filter=lastUpdated gt "2013-06-01T00:00:00.000Z"` (URL-encode
  it). On users only `status`, `lastUpdated`, `id`, `profile.login`,
  `profile.email`, `profile.firstName` and `profile.lastName`, mostly with
  `eq`.
- `search` covers any profile attribute plus `id`, `status`, `created`,
  `activated`, `statusChanged`, `lastUpdated`, with `eq`, `sw` and `co`, and
  `sortBy` / `sortOrder`. It is **eventually consistent**; say so.
- Operators: `eq`, `ne`, `gt`, `ge`, `lt`, `le`, `sw`, `ew`, `co`, `pr`;
  logic `and`, `or`, `not`, with `()` grouping. Property names are
  case-sensitive, operators are not.
- Document per endpoint which operators work. Okta's users `search` has no
  `ne`; it suggests `(status lt "STAGED" or status gt "STAGED")`.

### Errors

```json
{
  "errorCode": "E0000001",
  "errorSummary": "Api validation failed",
  "errorLink": "E0000001",
  "errorId": "…",
  "errorCauses": [ { "errorSummary": "…" } ]
}
```

- `errorCode` is a stable, documented code — and the **only** field clients
  may use for control flow.
- `errorSummary` is for people; `errorCauses` lists field-level problems,
  each with its own `errorSummary`.
- `errorId` identifies the failing request.
- Publish the code catalogue.

### Authentication

- Prefer scoped OAuth 2.0 access tokens: `Authorization: Bearer <token>`.
- Legacy API tokens use a custom scheme, `Authorization: SSWS <token>`, are
  unscoped, and carry the full permissions of the admin who created them.

### Rate limits

- Limits apply per **bucket** — a group of endpoints sharing a quota — and
  buckets nest, so one call can count against several.
- Over quota is `429` until the counter resets, typically every 60 seconds and
  not aligned to wall-clock minutes.
- Send `X-Rate-Limit-Limit`, `X-Rate-Limit-Remaining` and
  `X-Rate-Limit-Reset`. Warn the customer (log event, email) when they
  approach a limit, before they hit it.
- Exempt discovery endpoints (`/.well-known/openid-configuration`,
  `/oauth2/v1/keys`) from limits.

---

## Recognisable markers

1. `POST /users/{id}/lifecycle/{activate|suspend|unlock|deactivate}`.
2. Upper-case `status` values guarding those transitions.
3. `errorCode: "E0000001"` with `errorSummary` and `errorCauses`.
4. `Link: <...?after=...>; rel="next"` cursor pagination.
5. `X-Okta-Request-Id` on every response, and `SSWS` tokens.

---

## Do not copy

- **`SSWS` and unscoped API tokens.** A custom auth scheme that inherits the
  creator's full admin rights. Okta itself recommends scoped OAuth tokens.
- **`errorLink` that "currently returns the same value as the `errorCode`".**
  A field promising a link that holds a code. Ship a real URL or drop it.
- **Delete that sometimes deactivates.** The same call doing two different
  things depending on state surprises people. Make deactivate and delete
  separate, and make delete fail on an active object.
- **`filter` and `search` with different property sets and operators.** Two
  query languages on one endpoint. Offer one.
- **`X-Rate-Limit-Reset` as an epoch timestamp.** Okta's own Go SDK computes
  the wait as reset minus the `Date` header, so clients need both and a
  trustworthy clock. Send delta-seconds (`apis/rfc6585`).
- **Three-byte UTF-8 only.** Okta does not currently support four-byte
  characters. Accept all of Unicode.

---

## Sources

Okta developer documentation, read 2026-12-29:
[Core Okta API conventions](https://developer.okta.com/docs/api/)
(pagination, filter, operators, errors, hypermedia, verbs, media types,
character sets, request debugging) ·
[Management API overview](https://developer.okta.com/docs/api/openapi/okta-management/guides/overview/)
(OAuth and `SSWS` authentication) ·
[User Lifecycle](https://developer.okta.com/docs/api/openapi/okta-management/management/tag/UserLifecycle/) ·
[Rate limits](https://developer.okta.com/docs/reference/rate-limits/)

Endpoint paths, status preconditions, delete semantics and parameter
descriptions were read from Okta's generated Go SDK,
[okta/okta-sdk-golang](https://github.com/okta/okta-sdk-golang) (`okta/api_user_lifecycle.go`,
`okta/api_user.go`, `okta/model_error.go`, `okta/model_error_cause.go`,
and `Get429BackoffTime` in `okta/client.go` for the `X-Rate-Limit-*` headers).

Not verified:

- The live API.
- The `X-Rate-Limit-*` header names come from the SDK code; the rate-limit
  page read does not name them.
- Response status codes for each lifecycle call, and the code returned for an
  illegal transition, were not read.
- The `errorId` value in the example is elided; `errorCauses` entries are
  shown with `errorSummary` only, as in the SDK model.
- The complete user status list was assembled from lifecycle descriptions,
  not from an enum definition.
