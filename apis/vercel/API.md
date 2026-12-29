# API.md — Vercel style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Vercel REST API.
>
> **Pick this style when** you want to version **each endpoint independently**
> rather than the whole API, when one token can act for several teams, and when
> large uploads should be content-addressed so nothing is sent twice.
>
> **Do not pick it when** you want clients to track one version number, or
> need a modern webhook signature.

## Identity in one line

`https://api.vercel.com/v13/deployments` next to `/v9/projects` — a version
per endpoint — with `teamId` or `slug` on every call, timestamp cursors in a
`pagination` object, `{ "error": { "code", "message" } }`, and files uploaded
by SHA before the deployment that references them.

---

## Rules

### Per-endpoint versions

- Put a version in every path, and **increment it per endpoint** when that
  endpoint breaks:

  ```http
  POST   /v13/deployments
  GET    /v13/deployments/{idOrUrl}
  GET    /v7/deployments
  PATCH  /v12/deployments/{id}/cancel
  GET    /v10/projects
  POST   /v11/projects
  PATCH  /v9/projects/{idOrName}
  ```

- A client upgrades one call at a time; an unchanged endpoint keeps its number.
  Document the current version of each endpoint in one index, as Vercel's REST
  overview does.
- Accept a human handle wherever it is unambiguous: `{idOrUrl}` for a
  deployment, `{idOrName}` for a project.

### Team scoping

- A token belongs to a user who may be in several teams. Default to the user's
  default team, and let every endpoint take **`teamId` or `slug`** in the query
  string to act on another:

  ```http
  GET https://api.vercel.com/v6/deployments?teamId=[teamID]
  ```

- `Authorization: Bearer <TOKEN>` for everything.

### Pagination by timestamp

- Page time-ordered collections by creation time: `limit`, plus `since` and
  `until` as millisecond JavaScript timestamps.
- Return a `pagination` object whose cursors **are timestamps**:

  ```json
  "pagination": { "count": 20, "next": 1540095775951, "prev": 1540095775951 }
  ```

  `count` is the number of items on this page, not a total. `next` and `prev`
  are timestamps "that must be used to request the next [or previous] page",
  and `null` at the ends.
- Let callers fetch an exact set: `ids` repeated, with `limit` set to the
  number of IDs. Only objects the token can list are returned.

### Content-addressed uploads

- Upload each file **before** the resource that uses it:
  `POST /v2/files` with the raw bytes (`application/octet-stream`), its size in
  `Content-Length`, and its SHA-1 in `x-vercel-digest`. Success is `200` with an
  empty body.
- Then create the deployment from the uploaded files. If files it names were
  never uploaded, fail with a list of what is missing:

  ```json
  { "error": { "code": "missing_files", "message": "Missing files", "missing": [] } }
  ```

- The client uploads only what the server lacks, and a retry of a large
  deployment re-sends nothing.

### Errors

- One envelope, with a snake_case `code`, a human `message`, and
  code-specific fields beside them:

  ```json
  {
    "error": {
      "code": "env_key_invalid_characters",
      "message": "The env key \"KEY\" contains invalid characters. Only letters, digits and `_` are allowed",
      "key": "KEY"
    }
  }
  ```

- Generic codes, the same on every endpoint: `forbidden`, `rate_limited`,
  `bad_request`, `internal_server_error`, `not_found`, `method_unknown`
  (whose message names the methods the endpoint does accept).
- Domain codes, grouped by area: `missing_files`, `no_files`,
  `env_too_many_keys`, `env_key_invalid_characters`, `env_key_invalid_length`.
- Put the offending value in a field (`"key": "KEY"`) as well as in the
  message, so a client can highlight it.

### Rate limits

- Rate-limit **per endpoint**, with a named limit, a duration and a scope
  (`owner`, `user`, `team` or `project`). Hitting one endpoint's limit leaves
  the others usable.
- Report it in headers when a limit was checked, and add `Retry-After` on
  `429`:

  ```http
  X-RateLimit-Limit: 60
  X-RateLimit-Remaining: 59
  X-RateLimit-Reset: 1735689660
  Retry-After: 60
  ```

  `X-RateLimit-Reset` is Unix seconds. Tell clients to check a header is
  present before reading it.
- Repeat the limit in the error body, naming the limit that fired:

  ```json
  {
    "error": {
      "code": "rate_limited",
      "message": "The rate limit of 6 exceeded for 'api-www-user-update-username'. Try again in 7 days",
      "limit": { "remaining": 0, "reset": 1571432075, "resetMs": 1571432075563, "total": 6 }
    }
  }
  ```

- Publish the table of limits — name, limit, duration, scope — so long
  windows (like seven days for a username change) are no surprise.

### Webhooks

- Deliver a small envelope: `type` (`deployment.created`), `id` (the delivery),
  `createdAt`, and `payload` (event-specific: `payload.team.id`,
  `payload.user.id`, `payload.deployment.id`, ...).
- Never include secret values in payloads ("The webhook payload does not
  include environment variable values").
- Time out after 30 seconds; retry non-`2xx` with exponential backoff for up to
  24 hours, then discard.
- When an event type is replaced, stop accepting new subscriptions to it but
  keep delivering it to existing ones.

---

## Recognisable markers

1. Different version numbers on neighbouring paths: `/v13/deployments`, `/v9/projects`.
2. `?teamId=` or `?slug=` on every request.
3. `pagination: { count, next, prev }` with millisecond timestamps as cursors.
4. `POST /v2/files` with `x-vercel-digest`, then `missing_files`.
5. `{ "error": { "code": "rate_limited", "limit": { ... } } }`.

---

## Do not copy

- **HMAC-SHA1 webhook signatures.** `x-vercel-signature` is "the `sha1` of the
  request body using your secret key", with no timestamp. Use HMAC-SHA256 over a
  timestamp and the body (see [`standard-webhooks`](../standard-webhooks/API.md)).
- **SHA-1 content digests.** Fine for deduplication, weak for integrity. Use
  SHA-256 for new designs.
- **Legacy header aliases.** `x-now-digest` and `x-now-size` survive beside
  `x-vercel-digest` from a product rename. Pick one name and retire the other.
- **A version number per endpoint with no lifecycle.** `/v6/deployments` in the
  team-scoping example and `/v7/deployments` in the list reference are both in
  the docs. If every endpoint versions on its own, publish which old numbers
  still work and until when.
- **Timestamps as cursors.** Two items created in the same millisecond can
  fall between pages. Use an opaque cursor that includes a tiebreaker.
- **`resetMs` beside `reset`.** One clock, one unit.
- **`200` with an empty body on upload.** Return `201`, or `204`, and say which.

---

## Sources

Vercel documentation, read 2026-12-29:
[Using the REST API (basics, auth, team scoping, endpoint index)](https://vercel.com/docs/rest-api) ·
[Errors](https://vercel.com/docs/rest-api/errors) ·
[List deployments (paging parameters and `pagination` schema)](https://vercel.com/docs/rest-api/deployments/list-deployments) ·
[Upload deployment files](https://vercel.com/docs/rest-api/deployments/upload-deployment-files) ·
[Limits (rate-limit table and headers)](https://vercel.com/docs/limits) ·
[Webhooks API (payload, signature, retries)](https://vercel.com/docs/webhooks/webhooks-api)

Not verified: which query parameter `pagination.next` is passed back in (the
schema says only that it "must be used to request the next page"); the
create-deployment body that references uploaded files (only the upload page
and the `missing_files` error were read); whether old per-endpoint versions are retired, and on what
schedule (no versioning policy page was read); the HTTP status codes paired
with each error code (the errors page gives bodies, not statuses, except by
analogy). The list-deployments example in the reference shows `"count": "20"`
as a string while the schema says number; the example above follows the
schema. Nothing here was checked against the live API.
