# API.md — Linear style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a public GraphQL API that behaves like Linear's.
>
> **Pick this style when** you are exposing the same GraphQL schema your own
> apps use, your users think in short human identifiers (`ENG-123`), and you
> want one declarative filter language across every list instead of a
> different set of arguments per field.
>
> **Do not pick it when** you need a REST surface, or explicit API versions.
> For the generic GraphQL mechanics this file builds on, read
> [`graphql`](../graphql/API.md) first; this file is what Linear adds.

## Identity in one line

One endpoint, the in-house schema made public, Relay connections with a
`nodes` shortcut, a typed `filter` object with comparators and relative dates,
`success`-flagged mutation payloads, and cost-based rate limits in headers.

---

## Rules

### One endpoint, one schema

- Serve everything from `POST https://api.linear.app/graphql`, with
  introspection on. Publish **the same schema your own clients use** — Linear's
  is "the same API we use internally".
- Expose `viewer` as the entry point for "who am I":

  ```graphql
  query Me { viewer { id name email } }
  ```

### Identifiers

- Use UUIDs as `id`s, and **also accept the human identifier** wherever an
  issue ID is taken:

  ```graphql
  query { issue(id: "BLA-123") { id title } }
  mutation { issueUpdate(id: "BLA-123", input: { title: "New Issue Title" }) { success } }
  ```

- Return the human form as its own field (`identifier`) alongside `id`.
- Let users copy a UUID from the product UI ("Copy model UUID" in the command
  menu). An API whose IDs are invisible in the app forces a lookup query for
  every integration.

### Mutations

- Name mutations `<entity><Verb>`: `issueCreate`, `issueUpdate`,
  `webhookCreate`, `webhookDelete`.
- Take changes in a single `input` argument; take the target as a separate
  `id` argument on updates and deletes.
- Return a **payload with `success`** and the affected entity:

  ```graphql
  mutation IssueCreate {
    issueCreate(input: { title: "New exception", teamId: "9cfb482a-..." }) {
      success
      issue { id title }
    }
  }
  ```

- Apply sensible defaults server-side and document them: an issue created
  without `stateId` lands in the team's first Backlog state, or in Triage if
  the team uses it.
- Make template application explicit: `useDefaultTemplate: true` or a
  `templateId`, never both — the API "doesn't apply team default templates
  automatically".
- Treat the first few minutes after creation as part of creation. Linear
  folds edits made in the first 3 minutes into the creation rather than the
  activity log, so an integration that creates-then-patches does not spam
  history.

### Pagination

- Every list is a Relay connection: `first`/`after`, `last`/`before`,
  `edges { node cursor }`, `pageInfo { hasNextPage endCursor }`.
- Also expose a `nodes` shortcut so simple clients can skip `edges`:

  ```graphql
  query Teams { teams { nodes { id name } } }
  ```

- Default to 50 items when no `first` is given, and order by `createdAt`.
  Offer `orderBy: updatedAt` so a syncing client can fetch what changed most
  recently and stop early.
- Hide archived records from lists by default; include them with
  `includeArchived: true`.

### Filtering

- Every paginated field takes a `filter` input object whose shape mirrors the
  entity:

  ```graphql
  issues(filter: { priority: { lte: 2, neq: 0 } }) { nodes { id title } }
  ```

- Comparators — all types: `eq`, `neq`, `in`, `nin`. Numbers and dates add
  `lt`, `lte`, `gt`, `gte`. Strings add `eqIgnoreCase`, `neqIgnoreCase`,
  `startsWith`, `notStartsWith`, `endsWith`, `notEndsWith`, `contains`,
  `notContains`, `containsIgnoreCase`, `notContainsIgnoreCase`. Optional
  fields add `null: true | false`.
- Conditions at one level are ANDed; switch with `or: [ {...}, {...} ]`.
- Filter through relations by nesting: `assignee: { email: { eq: "..." } }`.
  On to-many relations, the default is "at least one matches"; `every:`
  demands all.
- **Accept relative dates as ISO 8601 durations**: `dueDate: { lt: "P2W" }`
  (within two weeks from now), `completedAt: { gt: "-P2W" }` (in the last two).
  Saved filters then stay correct without a client recomputing dates.

### Errors

- Follow the GraphQL error format: an `errors` array whose entries carry
  `message`, `path` and `extensions` (with a `code`).
- Document loudly that a `200` can carry partial data and errors; clients must
  check `errors` before assuming success.
- Rate limits are the exception to "always 200": return HTTP **`429`** with
  `extensions.code: "RATELIMITED"` and a `Retry-After` header in seconds.

  ```json
  { "errors": [ { "message": "...", "extensions": { "code": "RATELIMITED" } } ] }
  ```

### Rate limits: requests and complexity

- Limit **requests per hour** and **complexity points per hour** separately,
  with a leaky bucket, per user (API keys) or per IP (unauthenticated).
- Score each query: 0.1 per property, 1 per object, and each connection
  multiplies its children by `first` (or the default 50). Reject any single
  query over a fixed ceiling (Linear's is 10,000 points).
- Report both budgets on every response:

  ```http
  X-RateLimit-Requests-Limit: 2500
  X-RateLimit-Requests-Remaining: 2499
  X-RateLimit-Requests-Reset: <UTC epoch ms>
  X-Complexity: 66
  X-RateLimit-Complexity-Limit: 3000000
  X-RateLimit-Complexity-Remaining: 2999934
  X-RateLimit-Complexity-Reset: <UTC epoch ms>
  ```

- For operations with their own tighter limit, add
  `X-RateLimit-Endpoint-Requests-Limit`, `-Remaining`, `-Reset` and
  `X-RateLimit-Endpoint-Name`.
- Tell clients that passing an explicit `first` lowers their cost — it is the
  cheapest optimisation they have.

### Evolution without versions

- Do not version the schema. Mark retiring fields with `@deprecated`, announce
  API changes with an `[API]` prefix in the changelog, and contact the
  integrators affected by a real break.

### Webhooks

- Deliver `POST`s to HTTPS, non-localhost URLs with these headers:

  | Header | Meaning |
  |---|---|
  | `Linear-Delivery` | UUID v4 identifying this payload |
  | `Linear-Event` | Entity type: `Issue`, `Comment` |
  | `Linear-Signature` | Hex HMAC-SHA256 of the raw body, keyed by the hook's secret |
  | `Linear-Timestamp` | Send time, Unix milliseconds |

- Every data-change body carries `action` (`create` | `update` | `remove`),
  `type`, `actor` (nullable if since deleted), `createdAt`, `data`, `url`,
  `webhookTimestamp`, `webhookId` — and on updates, **`updatedFrom`** with the
  previous value of every changed property. Receivers get the diff without
  keeping a copy.
- Tell receivers to reject a `webhookTimestamp` more than a minute old.
- Expect `200` within 5 seconds; retry three times, after 1 minute, 1 hour and
  6 hours; disable unresponsive hooks until re-enabled by hand.

---

## Recognisable markers

1. `issue(id: "BLA-123")` — human identifiers accepted where UUIDs are.
2. `filter: { dueDate: { lt: "P2W" } }` — relative dates as ISO 8601 durations.
3. `issueCreate(...) { success issue { id } }` payloads.
4. `X-Complexity` and `X-RateLimit-Complexity-*` on every response.
5. `updatedFrom` in webhook bodies.

---

## Do not copy

- **A raw API key in `Authorization`.** Personal keys go in as
  `Authorization: <API_KEY>`, OAuth tokens as `Authorization: Bearer <token>`.
  Two schemes in one header that differ only by a missing word is a parsing
  trap. Use `Bearer` for everything.
- **`success: true` beside a GraphQL `errors` array.** A boolean on the payload
  duplicates what `errors` already says and can disagree with it. Prefer typed
  error results in the payload (see [`graphql`](../graphql/API.md)).
- **Non-functioning stubs left in the schema.** Linear sometimes removes
  functionality and leaves a stub "to prevent breakage". A field that returns
  a plausible value and does nothing is worse than a deprecation that fails.
  Deprecate, then remove on a date.
- **Millisecond epochs in headers and `createdAt` ISO strings in bodies.** Pick
  one timestamp format per surface.
- **`webhookTimestamp` in the body as the replay guard.** It is inside the
  signed body, which is good, but `Linear-Timestamp` in a header is not
  signed. Sign the timestamp you tell receivers to check, as
  [`standard-webhooks`](../standard-webhooks/API.md) does.

---

## Sources

Linear developer documentation, read 2026-12-29:
[GraphQL getting started (endpoint, auth, errors, mutations, archived)](https://linear.app/developers/graphql) ·
[Pagination](https://linear.app/developers/pagination) ·
[Filtering](https://linear.app/developers/filtering) ·
[Rate limiting](https://linear.app/developers/rate-limiting) ·
[Deprecations](https://linear.app/developers/deprecations) ·
[Webhooks](https://linear.app/developers/webhooks)

Not verified: the full list of `extensions.code` values other than
`RATELIMITED`; the maximum `first`; whether the `identifier` field exists on
types other than `Issue` (the pagination page shows it on issues). The header
values in the rate-limit example are illustrative, built from the documented
API-key limits. Nothing here was checked against the live API.
