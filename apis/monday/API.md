# API.md — monday.com style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a GraphQL API that behaves like the monday.com
> platform API.
>
> **Pick this style when** you ship a public GraphQL API on a fixed release
> train, want several versions live at once with dates attached to each, and
> need mutations that are safe to retry.
>
> **Do not pick it when** you want HTTP status codes to carry meaning on their
> own: most application errors come back as `200`. Read
> [`graphql`](../graphql/API.md) for the generic mechanics; this file is what
> monday.com adds.

## Identity in one line

One `POST /v2` endpoint, a required `API-Version: 2026-10` header on a
quarterly release train, a per-minute complexity budget, `Idempotency-Key` on
mutations with `Idempotency-Replayed`, and IETF `RateLimit` /
`RateLimit-Policy` headers naming each limit.

---

## Rules

### Versioning: a quarterly train

- Name versions `YYYY-MM`, where the month is always `01`, `04`, `07` or `10`:
  the quarter in which the version becomes current.
- Keep **at least three versions live at once**, each with a role:

  | Type | Meaning |
  |---|---|
  | Release candidate | Early access; unstable; not for production |
  | Current | Bug fixes only; stable; unchanged for at least six months |
  | Maintenance | Bug fixes only; stable; for clients not yet migrated |

- Move each version along a fixed life cycle: new RC every quarter → current
  after three months → maintenance after three more → deprecated, announced at
  least six months ahead. Publish the table of dates.
- **Require the version header** on every request:

  ```http
  API-Version: 2026-10
  ```

  Accept a dated name or a role alias (`current`, `release_candidate`,
  `maintenance`). Warn loudly that `current` moves every quarter and is not a
  pin. Treat anything else (`2024-02`, `2023`, `default`) as missing.
- Reject a missing version with `400` and `API_VERSION_REQUIRED`. While
  migrating legacy callers, serve them with a **warning in the response**
  rather than a silent default:

  ```json
  {
    "data": { },
    "extensions": {
      "request_id": "...",
      "warnings": [
        { "message": "This request sends no valid API-Version. ...",
          "extensions": { "code": "API_VERSION_REQUIRED_SOON",
                          "docs": "https://developer.monday.com/api-reference/docs/api-versioning" } }
      ]
    }
  }
  ```

- Keep reference docs on the current version, and mark upcoming changes inline.

### Idempotent mutations

- Accept `Idempotency-Key` on any mutation `POST`; ignore it on queries.
- Store only `2xx` responses, for a fixed 30 minutes from storage (replays do
  not extend it). A `200` that carries GraphQL `errors` is still a `2xx` and is
  stored.
- Mark replays: `Idempotency-Replayed: true`. A replay still counts against
  rate limits.
- If the first request is still running, return `409` with
  `IDEMPOTENCY_CONFLICT` and `Retry-After`:

  ```json
  { "errors": [ { "message": "A request with this idempotency key is currently being processed",
                  "extensions": { "code": "IDEMPOTENCY_CONFLICT" } } ] }
  ```

- Say what is **not** stored, so clients know a retry will run again:
  non-`2xx` responses, empty bodies, bodies over 1 MB, and responses beyond a
  per-user-and-app storage budget.
- Tell integrators how to build keys: once per intent and reused on retry —
  `${webhookEventId}-create-item`, `${importBatchId}-row-${rowIndex}`.

### Pagination

- Page large collections with an opaque `cursor`: the first call takes
  filters, later calls take only the `cursor`, never both.

  ```graphql
  query { boards(ids: 1234567890) { items_page(limit: 25) { cursor items { id name } } } }
  query { next_items_page(cursor: "CURSOR_FROM_PREVIOUS_RESPONSE") { cursor items { id } } }
  ```

- `cursor: null` means no more pages. Default page size 25; cap it (500 when
  nested under `boards`).

### Errors

- Return GraphQL errors with `extensions.code`, and put a `request_id` in
  top-level `extensions` on every response:

  ```json
  {
    "errors": [
      { "message": "User unauthorized to perform action",
        "path": ["me"],
        "extensions": { "code": "UserUnauthorizedException", "error_data": {}, "status_code": 403 } }
    ],
    "account_id": 123456
  }
  ```

- Application errors return HTTP `200` with partial `data` where possible;
  transport errors use real statuses (`400` bad request or JSON, `401`, `429`,
  `500`). Repeat the semantic status in `extensions.status_code` so clients do
  not lose it.
- Use specific codes for product limits a client can act on:
  `ItemNameTooLongException` (1–255 characters), `ItemsLimitationException`
  (10,000 items per board), `DeleteLastGroupException` (`409`), and `423` when
  a board is locked by a concurrent update.

### Rate limits: several budgets, one header

- Enforce several limits at once: a **complexity** budget per minute (and a
  5M-point ceiling per query), a daily call limit by plan, a per-minute request
  limit, a concurrency limit, a per-IP limit, and stricter per-mutation limits
  (40 board creations per minute).
- Report them in IETF structured headers on every response:

  ```http
  RateLimit-Policy: "minuteRate";q=5000;w=60, "concurrency";q=250;qu="concurrent-requests", "complexityMinute";q=5000000;w=60;qu="content-bytes"
  RateLimit: "minuteRate";r=0;t=38, "concurrency";r=249, "complexityMinute";r=4950000;t=45
  ```

  Each policy is named; `r` is remaining and `t` appears when a wait is needed.
- Let clients ask what a query costs: a `complexity { query before after }`
  field in the same request.
- Charge rate-limited and complexity-check calls a fraction of a call
  (0.1) against the daily limit, and return `retry_in_seconds` in every
  rate-limit error.
- Use distinct codes per limiter: `COMPLEXITY_BUDGET_EXHAUSTED`,
  `REQUEST_MAX_COMPLEXITY_EXCEEDED`, `DAILY_LIMIT_EXCEEDED`,
  `IP_RATE_LIMIT_EXCEEDED`, `maxConcurrencyExceeded`.

---

## Recognisable markers

1. `API-Version: 2026-10` — quarterly versions with RC / current / maintenance roles.
2. `RateLimit: "minuteRate";r=..., "complexityMinute";r=...;t=...`.
3. `Idempotency-Key` on GraphQL mutations, `Idempotency-Replayed: true` on replays.
4. `extensions.warnings` with `API_VERSION_REQUIRED_SOON`.
5. `items_page { cursor }` then `next_items_page(cursor: ...)`.

---

## Do not copy

- **`200` for application errors.** `UserUnauthorizedException` with
  `"status_code": 403` inside a `200` response defeats every HTTP-level monitor.
  If you must follow GraphQL convention, at least make the status in
  `extensions` mandatory and consistent.
- **Mixed error-code styles.** `UserUnauthorizedException`,
  `missingRequiredPermissions`, `COMPLEXITY_BUDGET_EXHAUSTED`,
  `Rate Limit Exceeded` and `Parse error on...` are all "codes". Pick one
  format (UPPER_SNAKE) and keep it.
- **Renaming codes by version.** `maxComplexityExceeded` became
  `REQUEST_MAX_COMPLEXITY_EXCEEDED` in versions after `2025-07`. Clients that
  span versions must match both.
- **`qu="content-bytes"` for complexity points.** The unit is wrong; the IETF
  draft lets you define your own. Say `qu="complexity-points"`.
- **Authorization with a bare token.** `Authorization: <token>` without a
  scheme. Use `Bearer`.
- **A `current` alias.** It is a footgun the docs have to warn against. If you
  offer moving aliases, do not let production keys use them.

---

## Sources

monday.com developer documentation, read 2026-12-29:
[API versioning](https://developer.monday.com/api-reference/docs/api-versioning) ·
[Rate limits](https://developer.monday.com/api-reference/docs/rate-limits) ·
[Error handling](https://developer.monday.com/api-reference/docs/error-handling) ·
[Idempotency](https://developer.monday.com/api-reference/docs/idempotency) ·
[Authentication](https://developer.monday.com/api-reference/docs/authentication) ·
[Items page (cursor pagination)](https://developer.monday.com/api-reference/reference/items-page)

Not verified: the exact `next_items_page` argument list beyond `cursor` and
`limit` (its own reference page was not read); the root-level `items_page`
added in `2027-01`, which allows up to 2,000 per page, is not covered above;
webhook delivery and signing (not read).
The "errors" page at `/docs/errors` returned "Page not found"; the error
material comes from `/docs/error-handling`. Nothing here was checked against
the live API.
