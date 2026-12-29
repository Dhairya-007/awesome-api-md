# API.md — Jira Cloud style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Jira Cloud
> platform REST API (v3).
>
> **Pick this style when** your records have a human key (`PROJ-123`) as well as
> an internal ID, when customers add their own fields to your objects, and when
> an update is more naturally "add this label, remove that one" than "here is
> the whole new object".
>
> **Do not pick it when** your schema is fixed and small. Jira's field
> machinery — `customfield_10000`, edit metadata, screens — pays off only when
> every customer's object looks different.

## Identity in one line

`issueIdOrKey` in every path, a `fields` map with `customfield_NNNNN` keys,
an `update` map of `set`/`add`/`remove` operations, `expand=` for the heavy
parts, and an `errorMessages`/`errors` collection on failure.

---

## Rules

### URLs and identifiers

- Version in the path: `/rest/api/3/<resource>`. Keep the same operations
  across majors where you can — Jira's v2 and v3 have the same collection of
  operations, and v3 differs mainly in accepting rich-text documents.
- Give records **both a numeric ID and a human key**, and accept either in the
  same path segment, named for both: `GET /rest/api/3/issue/{issueIdOrKey}`
  works with `10000` or `ED-24`. Return both, plus `self`:

  ```json
  { "id": "10000", "key": "ED-24", "self": "https://your-domain.atlassian.net/rest/api/3/issue/10000" }
  ```

- Identify people by an opaque account ID (`"id": "5b109f2e9729b51b54dc274d"`),
  never by username or email. Return the caller's own ID in a response header
  (`X-AAccountId`) so a client never has to ask "who am I?".
- Route the same API through different hosts by client type, without changing
  paths: `https://<site-url>/rest/api/3/...` for basic auth and Connect apps;
  `https://api.atlassian.com/ex/jira/<cloudId>/rest/api/3/...` for OAuth 2.0
  (3LO), where one token may reach several tenants.

### Fields and updates

- Put an object's data under one `fields` map. Customer-defined fields sit
  beside built-in ones with **generated, stable keys**: `customfield_10000`.
  The key never changes when an admin renames the field.
- Offer **two ways to change a record in the same request body**:

  ```json
  {
    "fields": { "summary": "Completed orders still displaying in pending" },
    "update": {
      "labels":   [ { "add": "triaged" }, { "remove": "blocker" } ],
      "summary":  [ { "set": "Bug in business logic" } ],
      "timetracking": [ { "edit": { "originalEstimate": "1w 1d", "remainingEstimate": "4d" } } ]
    }
  }
  ```

  `fields` replaces a value. `update` applies a list of verbs (`set`, `add`,
  `remove`, `edit`) to one field, so a client can add a label without reading
  and rewriting the whole list — and without racing another writer.
- Publish what can be edited per record and per user ("Get edit issue
  metadata"), rather than letting clients learn it from `400`s.
- Let the caller control side effects with query flags: `notifyUsers=false` to
  suppress notifications, `returnIssue=true` to get `200` with the updated
  object instead of `204 No Content`.
- Accept an optional `historyMetadata` object on writes (`activityDescription`,
  `actor`, `cause`, `generator`) so an integration can say *why* it changed
  something, and the record's history shows it.
- Keep state changes out of plain edits. Jira ignores a transition sent to
  "Edit issue"; workflow moves go through a dedicated transition endpoint that
  enforces the workflow's rules.

### Expansion

- Leave heavy or derived parts out unless asked: `?expand=names,renderedFields`.
  Comma-separate multiple expansions; use `.` for nested ones.
- Advertise what is expandable **in the object itself**:

  ```json
  { "expand": "widgets", "self": "https://.../resource/KEY-1", "widgets": { "widgets": [], "size": 5 } }
  ```

### Pagination

- Wrap collections in a page object:

  ```json
  { "startAt": 0, "maxResults": 10, "total": 200, "isLast": false, "values": [ ] }
  ```

- `startAt` is a zero-based index; `maxResults` is the page size the server
  actually applied. If a caller asks for more than you allow, **echo the lower
  number** — Jira tells clients to discover the cap by requesting over 1,000 and
  reading `maxResults` back.
- `total` may change between pages, so clients must expect an empty page. Omit
  `total` and `isLast` where computing them is expensive.
- For search over large sets, move to token paging: the enhanced JQL search
  takes `nextPageToken` and returns `isLast`, and counting is a separate
  "Count issues" call rather than a field on every page.
- Order with `orderBy`: `?orderBy=name` or `+name` ascending, `-name`
  descending. Ascending is the default.

### Errors

- Return the standard HTTP status and, where there is detail, an error
  collection:

  ```json
  {
    "errorMessages": ["<request-level message>"],
    "errors": { "<field name>": "<message for that field>" },
    "status": 400
  }
  ```

  `errorMessages` holds request-level problems; `errors` maps a field name to
  one message; `status` repeats the HTTP status.
- The statuses an edit can return, as documented: `200` (with `returnIssue`),
  `204`, `400`, `401`, `403`, `404`, `409`, `422`.

### Long-running work

- If an operation is expensive, schedule a task and return **`303 See Other`**
  with the task's URL in `Location`. The task resource reports progress and, when
  finished, a `result` field whose shape depends on the operation.
- Say plainly that tasks are not guaranteed to run in order.

### Headers

- Require `X-Atlassian-Token: no-check` on `multipart/form-data` requests, as a
  CSRF guard.
- Respond in the user's profile language by default; honour `Accept-Language`
  only when the client also sends `X-Force-Accept-Language: true`.
- Return top-level timestamps (`created`, `updated`) in ISO 8601.

### Rate limits

- Return `429 Too Many Requests` with `Retry-After` for every kind of limit,
  and say **which** limit fired in `RateLimit-Reason`:

  ```http
  HTTP/1.1 429 Too Many Requests
  Retry-After: 1
  X-RateLimit-Limit: 350
  X-RateLimit-Remaining: 0
  X-RateLimit-Reset: 2026-01-01T01:01:01Z
  RateLimit-Reason: jira-burst-based
  ```

  Jira's reasons: `jira-quota-global-based` / `jira-quota-tenant-based`
  (hourly points), `jira-burst-based` (per-second, per endpoint),
  `jira-per-issue-on-write` (one record written too often).
- Price requests by work, not by count: Jira charges a base point plus points
  per object returned (more for identity objects), and a flat point per write.
- Limit writes **per record** as well as per client — Jira allows 20 writes per
  issue per 2 seconds and 100 per 30 seconds — so a runaway sync loop cannot
  hammer one hot object.

### Webhooks

- Send `X-Atlassian-Webhook-Identifier`, unique per tenant and **the same across
  retries**, so receivers can deduplicate; add `X-Atlassian-Webhook-Retry` with
  the retry count on redeliveries.
- Retry up to five times, 5–15 minutes apart with random back-off, on `408`,
  `409`, `425`, `429`, `5xx`, or a connection failure.
- Sign with the secret: `X-Hub-Signature: sha256=<hex HMAC of the body>`.
- Label deliveries caused by bulk or cascade operations
  (`X-Atlassian-Webhook-Flow: Secondary`) and give them a looser delivery
  target than direct ones (`Primary`, within 30 seconds).

---

## Recognisable markers

1. `{issueIdOrKey}` — a path segment that takes `10000` or `ED-24`.
2. `"update": { "labels": [ { "add": "triaged" } ] }` beside `"fields"`.
3. `customfield_10000` keys living next to `summary` in `fields`.
4. `startAt` / `maxResults` / `isLast` around `values`.
5. `errorMessages` plus an `errors` map keyed by field.

---

## Do not copy

- **`orderBy` spelled `orderby` in the same paragraph.** Jira's intro page
  writes both. Pick one parameter name and never document it two ways.
- **Offset paging that admits it lies.** `total` "may change as the client
  requests the subsequent pages", and Jira is retiring offset search for token
  search. Start with cursors.
- **Discovering a page-size cap by overshooting.** Document `maxResults` limits
  per endpoint instead of telling clients to ask for 1,000 and see what comes
  back.
- **Two JSON shapes for one field in one version.** In v3, `description` takes
  an Atlassian Document Format tree while a single-line custom field takes a
  string. If rich text is a type, give it a distinct field type and say so in
  the schema.
- **`Accept-Language` ignored unless a second header says to honour it.** It is
  a standard header; honour it.
- **A CSRF token header on a token-authenticated API.** `X-Atlassian-Token:
  no-check` exists because the same endpoints serve the browser. Keep cookie
  and API-token surfaces apart.
- **`errors` as a map to a single string.** A field can fail two rules at once.
  Map each field to a list.

---

## Sources

Atlassian developer documentation, read 2026-12-29:
[Jira Cloud REST API v3 intro (versions, auth URIs, expansion, pagination, ordering, headers, async, error schema)](https://developer.atlassian.com/cloud/jira/platform/rest/v3/intro/) ·
[Issues API group (edit issue, `update` operations, responses)](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/) ·
[Issue search API group (`nextPageToken`, `isLast`)](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/) ·
[Rate limiting](https://developer.atlassian.com/cloud/jira/platform/rate-limiting/) ·
[Webhooks](https://developer.atlassian.com/cloud/jira/platform/webhooks/)

Not verified: real `errorMessages` / `errors` strings — the intro page
publishes only the error-collection schema, so the example uses placeholders.
The `{ "add": ... }` / `{ "remove": ... }` shape is from the edit-issue request
sample, not from a normative description. The full list of `update` verbs each field supports is in
edit metadata, which was not read. The rate-limiting page also lists beta
headers that were not read in detail. Nothing here was checked against a live
site.
