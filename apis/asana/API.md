# API.md — Asana style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Asana REST API.
>
> **Pick this style when** your objects form a dense work graph (tasks link to
> people, projects, comments and custom fields), when callers need to choose
> how much of that graph comes back, and when you want to roll out breaking
> changes per feature rather than per API version.
>
> **Do not pick it when** you need typed, machine-readable error codes. Asana's
> errors are messages only.

## Identity in one line

`data` in, `data` out; string `gid`s; compact objects widened with
`opt_fields` paths; `next_page` offsets; and breaking changes announced in an
`Asana-Change` header and toggled per request with `Asana-Enable` /
`Asana-Disable`.

---

## Rules

### Envelope and identifiers

- Wrap every response body in `data`:

  ```json
  { "data": { "gid": "12345", "name": "Example User", "email": "..." } }
  ```

- Wrap JSON request bodies the same way, with request options in a sibling
  `options` object:

  ```json
  { "data": { "name": "Feed the cat" }, "options": { "fields": ["followers", "assignee"] } }
  ```

- Identify every object by a **string** `gid` and say what it is with
  `resource_type` (`"task"`, `"webhook"`). Some types add `resource_subtype`
  (`"milestone"`).
- Return `201 Created` with the new object in `data` **and** its URL in
  `Location`.
- Version once, in the path, and keep it: `https://app.asana.com/api/1.0/...`.
  Evolve by feature flag instead (see *Deprecations*).

### Choosing fields

- Return **compact** representations by default — `gid`, `resource_type`, a
  `name` — and let the caller name what else they want.
- On `GET`, options are `opt_`-prefixed query parameters:
  `?opt_fields=name,email&opt_pretty=true`. In a JSON body they go in
  `options` without the prefix.
- `opt_fields` takes **paths** through the graph: `followers.email` selects the
  email of every follower; the group operator selects several at once —
  `(followers|assignee).email`.
- Always return `gid`, whatever the field list says.
- Tie the cost model to this: a request that traverses more of the graph costs
  more, and `opt_fields` is the client's main lever for staying under the limit.

### Pagination

- `limit` (1–100) and `offset`, an opaque token you issued. Clients may only
  send back an `offset` they received.
- Return the next page as an object with three ways to use it:

  ```json
  "next_page": {
    "offset": "yJ0eXAiOiJKV1QiLCJhbGciOiJIRzI1NiJ9",
    "path": "/tasks?project=1337&limit=5&offset=yJ0eXAiOiJKV1QiLCJhbGciOiJIRzI1NiJ9",
    "uri": "https://app.asana.com/api/1.0/tasks?project=1337&limit=5&offset=yJ0eXAiOiJKV1QiLCJhbGciOiJIRzI1NiJ9"
  }
  ```

  `next_page: null` is the end.
- Let offsets **expire**; data changes under them.
- Require pagination on every new endpoint. Asana's older endpoints are
  "grandfathered" unpaginated and silently truncate around 1,000 objects —
  which is the reason to require it from the start.
- Cap result sets. When a query would exceed the cap even with paging, fail the
  last page with `400` and a message saying the set was truncated, and document
  how to split the query by container (teams → projects, sections → tasks).
- For stream-like endpoints (audit log events), keep returning `next_page` even
  when there is nothing new, and tell clients an empty `data` means "caught up".

### Errors

- Return an `errors` array, at least one entry, each with a `message`:

  ```json
  { "errors": [ { "message": "workspace: Missing input" } ] }
  ```

- On `500`s add a **`phrase`** — a random, memorable incident handle
  (`"6 sad squid snuggle softly"`) that support can look up in logs. It is
  easier to read over the phone than a UUID.
- Status codes:

  | Status | Asana's meaning |
  |---|---|
  | `200` | Success; result in `data` |
  | `201` | Created; result in `data`, URL in `Location` |
  | `400` | Missing or malformed parameter, or a truncated result set |
  | `401` | No valid token, or the app is disabled in that workspace |
  | `402` | Valid request for a feature only premium workspaces have |
  | `403` | Authenticated but not allowed to read or write that object |
  | `404` | Unknown route or object |
  | `429` | Rate limited |
  | `451` | Blocked for legal reasons (e.g. embargoed IPs) |
  | `500` | Our fault; includes `phrase` |

### Rate limits

- Return `429` with a standard `Retry-After` in seconds for every limiter, and
  allocate limits **per token**.
- Run several limiters at once: requests per minute (150 free, 1,500 paid),
  a lower cap for search (60 per minute), **concurrent** requests (50 `GET`,
  15 writes, counted separately), concurrent heavy jobs (5 duplications,
  instantiations or exports per user), and a **cost** limit computed after the
  response is built from how much of the graph it traversed.
- Count rejected requests against the quota, so clients that ignore
  `Retry-After` slow themselves down.
- Size `Retry-After` to the limiter: for concurrency, just long enough for
  in-flight requests to clear.

### Deprecations: per-feature flags, not versions

- When a breaking change is coming, announce it on affected responses:

  ```http
  Asana-Change: name=security_headers;info=https://asa.na/api-sh;affected=true
  ```

  `affected=true` means this request will behave differently. Never claim
  `affected=false` — scope can grow during a deprecation.
- Let clients opt in or out **per request**:

  ```http
  Asana-Enable: security_headers,another_change
  Asana-Disable: a_third_change
  ```

- Publish three dates per change: **start** (opt-in possible), **activation**
  (new behaviour becomes default; opt-out still possible), **end** (old
  behaviour gone). Dates may move later, never earlier. A client that missed
  the notice and breaks on activation day can send `Asana-Disable` and use the
  second half of the window to fix itself.

### Webhooks

- Create with a `resource` gid and a `target` URL. **Handshake before
  answering**: POST to the target with an `X-Hook-Secret` header; the receiver
  must echo it back in its own `X-Hook-Secret` with `200` or `204`. Only then
  does the create call return `201`.
- Sign deliveries: `X-Hook-Signature`, an HMAC-SHA256 of the body keyed by that
  secret.
- Deliver `{ "events": [ ... ] }` — compact events, batched since the last
  delivery. Send an **empty** `events` array periodically as a heartbeat.
- Propagate events up the containment tree (a comment's change reaches hooks
  on its task and that task's projects), and let subscribers narrow with
  `filters`: `resource_type`, `resource_subtype`, `action` (`added`,
  `changed`, `deleted`, `removed`, `undeleted`), `fields`. Require filters on
  workspace-, team-, portfolio- and goal-level hooks.
- Expose delivery health on the webhook object: `last_success_at`,
  `last_failure_at`, `last_failure_content`, `delivery_retry_count`,
  `next_attempt_after`, `failure_deletion_timestamp`.
- Expect a `2xx` within 10 seconds; retry for up to 24 hours.

---

## Recognisable markers

1. `Asana-Change` / `Asana-Enable` / `Asana-Disable` feature-flag headers.
2. `{ "data": ... }` on both requests and responses.
3. `opt_fields=followers.email` — graph paths in a field list.
4. `next_page` with `offset`, `path` and `uri`.
5. `"phrase": "6 sad squid snuggle softly"` on server errors.

---

## Do not copy

- **Errors without codes.** `{ "message": "workspace: Missing input" }` makes
  clients parse English to learn which field failed. Add a stable `code` and a
  separate field name.
- **Unpaginated "grandfathered" endpoints** that truncate silently near 1,000
  results. Paginate from the first release.
- **`400` for "your result set is too big".** The request was valid; the
  server chose not to finish. Use a specific error code and say so.
- **`offset` for a cursor.** The value is an opaque token, but the name invites
  callers to treat it as a number. Call it `cursor`.
- **`opt_pretty`.** Pretty-printing is a client concern; every HTTP tool can do
  it.
- **A handshake that blocks the create request.** The client's `POST` hangs
  until your callback to its own server succeeds, which deadlocks
  single-threaded servers — Asana's docs call this a common failure. Create the
  hook in a pending state and verify asynchronously.
- **A signature with no timestamp.** `X-Hook-Signature` covers only the body.
  Sign a timestamp too, so captured deliveries cannot be replayed.

---

## Sources

Asana developer documentation, read 2026-12-29:
[Pagination](https://developers.asana.com/docs/pagination) ·
[Errors](https://developers.asana.com/docs/errors) ·
[Rate limits](https://developers.asana.com/docs/rate-limits) ·
[Input/output options](https://developers.asana.com/docs/inputoutput-options) ·
[Deprecations](https://developers.asana.com/docs/deprecations) ·
[Webhooks guide](https://developers.asana.com/docs/webhooks-guide)

Not verified: the `data` wrapper on **request** bodies is inferred from the
input/output page's description of `options` as "a sibling of the data
object"; the batch API was not read. Asana's rate-limit page says all limiters
return the same generic message, so there is no machine-readable way to tell
them apart — the table above is Asana's own heuristic. Nothing here was
checked against the live API.
