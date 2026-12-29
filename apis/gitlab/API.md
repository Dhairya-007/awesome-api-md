# API.md — GitLab style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like GitLab's REST API.
>
> **Pick this style when** your API is self-hosted as well as offered as a
> service, when resources live inside human-readable namespaces
> (`group/subgroup/project`), and when your users count things within a
> container — issue 5 of this project — more than they count things globally.
>
> **Do not pick it when** you want one error shape everywhere or a single
> pagination model. GitLab has two of each, for history's sake, and this file
> says which one to take.

## Identity in one line

`/api/v4`, a `PRIVATE-TOKEN` header, URL-encoded namespace paths in place of
IDs, a global `id` beside a per-project `iid`, and paging metadata in
`x-` response headers rather than in the body.

---

## Rules

### URLs and identifiers

- Every path starts with a single major version: `/api/v4/projects`. The root is
  the host the customer installed you on, so never hard-code a hostname in a
  client — `https://gitlab.example.com/api/v4/...`.
- Accept **either a numeric ID or a URL-encoded path** wherever a namespaced
  resource is addressed. Encode `/` as `%2F`:

  ```http
  GET /api/v4/projects/diaspora%2Fdiaspora
  GET /api/v4/projects/42
  ```

  The same encoding applies to branch, tag and file-path segments
  (`my%2Fbranch`). People remember paths; scripts store IDs; serve both.
- Give container-scoped resources **two identifiers**:

  | Field | Unique within | Used for |
  |---|---|---|
  | `id` | the whole instance | joins, foreign keys, global lookups |
  | `iid` | one project | the number a human types: `#5`, `!12` |

  Route by the one the human sees: `GET /projects/42/issues/5` uses the `iid`.
  Passing the global `id` (`/projects/42/issues/46`) is a 404. Say in each
  endpoint's docs which one it takes — GitLab warns that not every resource with
  an `iid` is fetched by it.
- When a namespace is renamed, **redirect `GET` and `HEAD`** from the old path
  with `301` and a `Location` header. Refuse writes to the old path with `405`
  and a message naming why:

  ```json
  { "message": "Non GET methods are not allowed for moved projects" }
  ```

  A redirected read is harmless; a redirected write is a surprise.
- Timestamps are ISO 8601 with offset: `2017-10-17T23:11:13.000+05:30`.
  Document that `+` must be sent as `%2B` in a query string.
- Booleans are `true` or `false`. Do not accept `null` for a boolean parameter;
  GitLab treats a `null` in a response as `false`, which is a reason to never
  emit one.

### Authentication

- Take personal, project and group access tokens in a custom header:
  `PRIVATE-TOKEN: <token>`. Also accept `Authorization: Bearer <token>` so
  generic HTTP tooling works.
- Take OAuth 2.0 tokens as `Authorization: Bearer`. If a request carries both
  the header and the `access_token` query parameter, reject it with `400` —
  ambiguity about who is calling is not something to resolve silently.
- Give CI jobs their own short-lived credential and header: `JOB-TOKEN`.
- Missing or invalid credentials return `401` with
  `{ "message": "401 Unauthorized" }`. A valid token that lacks the scope
  returns `403` with `"error": "insufficient_scope"`.
- **Offer admin impersonation explicitly**, not via shared passwords: an admin
  token with the `sudo` scope may send `Sudo: <user id or username>` and act as
  that user. Without admin, `403` — `"403 Forbidden - Must be admin to use
  sudo"`; unknown user, `404`.

### Pagination

Two models. Default to the second for anything that can grow large.

**Offset (the default on most endpoints):**

- `page` (default `1`) and `per_page` (default `20`, maximum `100`).
- Paging state goes in **response headers**, not the body, so the body stays a
  bare JSON array:

  ```http
  x-next-page: 3
  x-page: 2
  x-per-page: 20
  x-prev-page: 1
  x-total: 8
  x-total-pages: 1
  Link: <...&page=3>; rel="next", <...&page=1>; rel="first", <...>; rel="last"
  ```

- Tell clients to follow `Link` rather than build URLs.
- **Stop counting past a threshold.** Above 10,000 records GitLab omits
  `x-total`, `x-total-pages` and the `rel="last"` link. Promise the total only
  when it is cheap.
- Cap the offset. GitLab enforces a maximum offset (configurable on
  self-managed) and has deprecated offset paging on `users`, forcing keyset
  paging past 50,000 records.

**Keyset (opt-in per endpoint):**

- Request with `pagination=keyset`, and require `order_by` and `sort`
  (`asc` | `desc`) — a cursor is meaningless without a stable order.
- Return the next page as a `Link` header whose URL carries the cursor
  (`id_after=42` or `cursor=...`), and expose it in `X-NEXT-CURSOR` /
  `X-PREV-CURSOR`.
- The end is signalled by **no `Link` header and an empty array**.

### Errors

- Every error is a JSON object with a `message` key.
- A missing required attribute is `400` with a string message:

  ```json
  { "message": "400 (Bad request) \"title\" not given" }
  ```

- A failed validation is `400` with `message` as an **object keyed by
  attribute**, each holding a list of human-readable problems, nesting for
  embedded entities:

  ```json
  {
    "message": {
      "bio": ["is too long (maximum is 255 characters)"]
    }
  }
  ```

- Status codes, as GitLab documents them:

  | Status | Meaning |
  |---|---|
  | `200` | `GET`/`PUT`/`PATCH`/`DELETE` succeeded; resource returned |
  | `201` | `POST` succeeded; resource returned |
  | `202` | Accepted; the resource is scheduled for processing |
  | `204` | Done, nothing to return |
  | `304` | Not modified since the last request |
  | `400` | A required attribute is missing |
  | `401` | Not authenticated |
  | `403` | Authenticated, not allowed (e.g. deleting a project) |
  | `404` | Not found **or not visible to you** |
  | `405` | Method not supported |
  | `409` | A conflicting resource already exists |
  | `412` | Precondition failed, e.g. `If-Unmodified-Since` on a delete |
  | `414` | Query string too long — send a body instead |
  | `422` | The entity could not be processed |
  | `429` | Rate limited; wait for `Retry-After` |
  | `503` | Overloaded or auth temporarily unavailable; honour `Retry-After` |

- Return `404`, not `403`, for a private resource the caller cannot see.
  Confirming that a private project exists is itself a leak.

### Request encoding

- Accept JSON bodies with `Content-Type: application/json`. Also accept form
  and query encodings for scripts, with Rails-style brackets:
  `import_sources[]=github`, `override_params[visibility]=private`,
  `variables[0][key]=VAR1&variables[0][value]=hello`.
- If a filter list outgrows the URL, accept it in the body rather than raising
  the URL limit.

### Rate limits

- On every response send `RateLimit-Limit` and `RateLimit-Remaining`; on a
  throttled one also `Retry-After` (seconds) and `RateLimit-ResetTime` (the
  same moment as a date). Tell clients to watch `RateLimit-Remaining` and slow
  down before they hit zero.
- Name the limit that fired with `RateLimit-Name` (for example
  `unauthenticated_graphql_traffic_per_ip`) so a client knows which budget it
  exhausted.

### Webhooks

- Identify every delivery with headers: `X-Gitlab-Event` (`"Push Hook"`),
  `X-Gitlab-Webhook-UUID` (the hook), `X-Gitlab-Event-UUID` (the event),
  `X-Gitlab-Instance` (the sending host — essential when one receiver serves
  several self-managed installs).
- Sign with HMAC-SHA256 using a `whsec_`-prefixed signing token, in the
  Standard Webhooks shape: `webhook-id`, `webhook-timestamp`,
  `webhook-signature: v1,<base64>` over `{message_id}.{timestamp}.{body}`.
- Expect a `200` or `201` quickly (GitLab.com's timeout is 10 seconds).
  Receivers should return `4xx` only for a misconfigured hook.
- **Back off, then disable.** After four consecutive failures, pause the hook,
  starting at one minute and growing to 24 hours; after 40, disable it
  permanently until a test delivery returns `2xx`. Failures include `4xx`,
  `5xx` and timeouts.

---

## Recognisable markers

1. `iid` beside `id`, with routes keyed by the per-project number.
2. URL-encoded namespace paths (`group%2Fproject`) accepted wherever an ID is.
3. `x-total`, `x-next-page` and friends in headers, over a bare JSON array.
4. `PRIVATE-TOKEN` and `JOB-TOKEN` headers, and `Sudo` for admin impersonation.
5. `message` as either a string or an attribute-keyed object of error lists.

---

## Do not copy

- **A polymorphic `message`.** Sometimes a string, sometimes an object keyed by
  field, and for spam detection an object holding an `error` key. Every client
  has to type-check before reading it. Use one error envelope with a stable
  code and an optional per-field list.
- **The status code inside the message.** `"400 (Bad request) \"title\" not
  given"` and `"401 Unauthorized"` repeat the status line as prose. Put the
  human sentence in `message` and the machine-readable cause in its own field.
- **`401` for "authenticated but not allowed".** GitLab's own troubleshooting
  page admits some endpoints do this. `401` means "who are you"; `403` means
  "no". Keep them apart.
- **A plain-text shared secret in `X-Gitlab-Token`.** GitLab recommends against
  it for new hooks and added HMAC signing. Sign deliveries from day one.
- **An `Idempotency-Key` header on outbound webhooks** — kept "for legacy
  reasons" alongside `webhook-id`. Send one delivery ID, once.
- **Tokens in the query string** (`private_token`, `access_token`). They end up
  in proxy logs. Accept credentials in headers only.
- **Two pagination models chosen per endpoint.** If you start clean, ship
  keyset everywhere and skip the counted offsets you will later have to cap.

---

## Sources

GitLab documentation, read 2026-12-29:
[REST API overview](https://docs.gitlab.com/api/rest/) ·
[REST API authentication](https://docs.gitlab.com/api/rest/authentication/) ·
[REST API troubleshooting (status codes, validation errors)](https://docs.gitlab.com/api/rest/troubleshooting/) ·
[Webhooks](https://docs.gitlab.com/user/project/integrations/webhooks/) ·
[GitLab.com settings (webhook timeout)](https://docs.gitlab.com/user/gitlab_com/) ·
[GitLab.com rate limits](https://docs.gitlab.com/user/gitlab_com/rate_limits/)

Not verified: the rate-limits page lists `RateLimit-Limit` and
`RateLimit-Remaining` without defining their values, and defines
`RateLimit-Name` only through one example; the meanings above are the obvious
reading, not a quotation. The page also says `429`s from the Projects, Groups
and Users APIs omit these headers. Which endpoints support keyset pagination
is listed elsewhere and was not read. Nothing here was checked against a live
instance.
