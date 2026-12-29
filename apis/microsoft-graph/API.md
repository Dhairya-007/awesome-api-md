# API.md — Microsoft Graph style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design one API surface over many back-end services, with
> a stable and a preview version side by side, change tracking you can sync
> from, and webhooks that prove the receiver owns its URL.
>
> **Pick this style when** you are putting one front door on a family of
> products — mail, files, directory, calendars — and clients need to keep a
> local copy in sync rather than re-read everything.
>
> **Do not pick it when** you have one small service. Much of Graph exists to
> paper over the fact that different teams own different resources, and the
> seams show (see *Do not copy*).
>
> **Different from `apis/microsoft-azure`** (Azure data-plane guidelines,
> long-running operations) **and `apis/odata`** (the OASIS standard). This file
> is the production API built on top of both.

## Identity in one line

One host for everything, `v1.0` beside `beta`, OData query options, and
`@odata.nextLink` / `@odata.deltaLink` links that a client follows without ever
opening.

---

## Rules

### URLs and resources

- One URL template for the whole surface:

  ```http
  {HTTP method} https://graph.microsoft.com/{version}/{resource}?{query-parameters}
  ```

- Reach related data by walking relationships (`me/messages`, `me/drive`), and
  model verbs as methods on a resource (`me/sendMail`), not as new top-level
  endpoints.
- Give the signed-in caller an alias: `/me` stands for the current user, so a
  client never has to look up its own ID first.
- Every entity has an `id`; complex types do not. IDs are strings and are
  **opaque**: changing their length or format is listed as a non-breaking
  change, so never let a client parse one.
- Names are `lowerCamelCase`, including namespaces (`microsoft.graph`).
  Booleans take an `is` prefix unless it reads badly. No abbreviations, no
  redundant words, no type suffixes such as `Bool` or `Int` (dates and times
  excepted).
- `GET` reads, `POST` creates or performs an action, `PATCH` updates **or
  upserts** when the client supplies the key in the URL, `PUT` replaces,
  `DELETE` removes.
- Cap write bodies (Graph's cap is 4 MB) and reject larger ones with `413`.

### Two versions, side by side

- Ship `https://graph.microsoft.com/v1.0` for generally available APIs and
  `https://graph.microsoft.com/beta` for previews. New APIs debut in `beta`.
- Say plainly that `beta` is not for production: breaking changes there come
  without notice, and promotion to `v1.0` is not guaranteed.
- Label anything whose behaviour differs between the two as "(preview)".
- Give a deprecated version or GA API **at least 24 months' notice** before
  retiring it. A new major version deprecates the old one on the day it ships.
- Publish your list of non-breaking changes, and make it generous. Graph's
  includes adding nullable properties, adding enum members, **introducing
  paging to an existing collection**, **changing error codes**, reordering
  properties, and changing the format of opaque strings. Clients must be
  written to tolerate all of them, including properties and derived types they
  have never seen.

### Query options

- Accept the OData system query options: `$select`, `$expand`, `$filter`,
  `$orderby`, `$top`, `$skip`, `$count`, `$search`, `$format`, `$skipToken`.
- Always write the `$`. It is optional on `beta` and only on some `v1.0` APIs,
  so the docs themselves say to include it everywhere.
- For expensive resources, return a default subset of properties and require
  `$select` for the rest (Graph does this for users and groups on `v1.0`).
- Gate expensive query shapes behind an explicit header: directory "advanced
  queries" require `ConsistencyLevel: eventual`, which tells the caller it is
  accepting a stale index.
- Bound `$expand`. On directory objects it returns at most 20 related items and
  no next link.

### Paging

- Return a page and, while more exist, an `@odata.nextLink` holding the full
  URL of the next page:

  ```json
  "@odata.nextLink": "https://graph.microsoft.com/v1.0/users?$top=5&$skiptoken=RFNwdAIAAQAAAD8...AAAAAAAA"
  ```

- Encode the original query options into that link. The client sends the
  whole URL back and must not extract the `$skiptoken` for use elsewhere.
- The absence of `@odata.nextLink` is the only end-of-data signal. A page may
  hold zero items and still have a next link.
- `$count=true` returns `@odata.count` on the first page only.

### Change tracking (delta query)

The reason to choose this style.

- Expose a `delta` function on syncable collections:
  `GET /v1.0/users/delta`.
- Each response ends with **exactly one** of two links, never both:
  `@odata.nextLink` (more of this round, with a `$skiptoken`) or
  `@odata.deltaLink` (round complete, with a `$deltatoken`). The client stores
  the delta link and calls it later to get only what changed.
- The state token encodes the original `$select` and filters. Clients must not
  repeat query options on later calls.
- Represent changes compactly: new items in full, updated items as their `id`
  plus at least the changed properties, removed items as `id` plus
  `"@removed": {"reason": "changed"}` (restorable) or `{"reason": "deleted"}`.
- Let a client skip the initial download: `$deltatoken=latest` returns only a
  delta link.
- When you must force a full resync, return `410 Gone` with a `Location` header
  pointing at a fresh delta query. Expire tokens on a stated schedule (seven
  days for directory objects) and fail with a code such as `syncStateNotFound`.
- Tell clients to expect replays and the same entity appearing more than once.

### Errors

- One envelope, with the specific code nested inside the general one:

  ```json
  {
    "error": {
      "code": "badRequest",
      "message": "Uploaded fragment overlaps with existing data.",
      "innerError": {
        "code": "invalidRange",
        "request-id": "request-id",
        "date": "date-time"
      }
    }
  }
  ```

- Make the top-level `code` the status text in camelCase. Put the precise code
  in `innererror`, which may nest further; clients walk the chain and act on the
  deepest code they understand.
- `message` is for developers, is not localised, and may change at any time.
  Never let clients branch on it.
- Use `details` for one error per operation in a bulk or batch request.
- Return a `request-id` header on every response.
- Use the full status vocabulary, including `402` for unmet payment
  requirements on metered APIs, `412` for a failed `If-Match`, `423` Locked,
  `507` out of storage and `509` bandwidth cap.

### Throttling

- Throttle with `429` and a `Retry-After` header in seconds:

  ```http
  HTTP/1.1 429 Too Many Requests
  Retry-After: 10
  ```

  with `"code": "TooManyRequests"` in the body.
- Keep counting usage while a client is throttled, so retrying immediately only
  makes things worse. Without a `Retry-After`, tell clients to back off
  exponentially.
- Point clients that poll toward delta query and change notifications instead.

### JSON batching

- `POST /v1.0/$batch` with up to 20 requests:

  ```json
  {
    "requests": [
      { "id": "1", "method": "GET", "url": "/me/memberOf" },
      { "id": "2", "dependsOn": ["1"], "method": "GET", "url": "/me/planner/tasks" }
    ]
  }
  ```

- `url` is relative. `id` must be unique in the batch or the batch fails with
  `400`. A `body` requires a `Content-Type` in `headers`.
- Answer with `responses`, each carrying the `id` and its own `status`. They may
  come back in any order. The batch itself returns `200` whenever it parses;
  the per-item `status` is the real result.
- `dependsOn` orders requests; if one fails, its dependents fail with `424`.
  A batch should be fully sequential or fully parallel.
- Throttle each inner request on its own, with its own `retry-after`.

### Change notifications (webhooks)

- Subscribe with `POST /subscriptions` and `changeType`, `notificationUrl`,
  `resource`, `expirationDateTime` and a required secret `clientState`, plus an
  optional `lifecycleNotificationUrl`. Answer `201`.
- **Prove the receiver owns the URL before creating the subscription:** POST to
  `notificationUrl?validationToken=...`; the receiver must answer `200`,
  `text/plain`, with the decoded token, within 10 seconds.
- Reject a duplicate `changeType` + `resource` pair with `409`.
- Deliver a `value` array of notifications, each with `subscriptionId`,
  `clientState`, `changeType`, `resource`, `resourceData` and
  `subscriptionExpirationDateTime`. Receivers check `clientState` first.
- Expect a `2xx` within 3 seconds; `202` means "queued". Retry with backoff for
  up to 4 hours. Mark endpoints that are often slow as "slow" (delayed) and then
  "drop" (discarded) on published thresholds.
- Subscriptions expire. Renew with `PATCH /subscriptions/{id}` and a new
  `expirationDateTime`; delete with `DELETE`, answered `204`.

---

## Recognisable markers

1. `@odata.deltaLink` and `@removed` for incremental sync.
2. `v1.0` and `beta` on the same host, with `/me` as the caller's alias.
3. `@odata.nextLink` URLs that clients must not take apart.
4. `error.code` plus a recursive `innererror` chain, and `request-id` headers.
5. `$batch` of at most 20 with `dependsOn`, and subscriptions validated by
   `validationToken`.

---

## Do not copy

- **Capabilities that vary by resource.** `/users` takes `$top` but not
  `$skip`; an oversized `$top` may be ignored, clamped or rejected, depending on
  the API; `directoryRole` does not page at all. That is the seam between teams
  showing through. Support the same query options everywhere, or reject the
  unsupported ones with the same error everywhere.
- **Headers that fall off the next link.** `ConsistencyLevel` is not carried
  into later page requests and must be resent by hand. Put anything a page needs
  into the link itself.
- **Page tokens that change on retry.** A token received while retrying a page
  can be invalid for the next page (`DirectoryPageTokenNotFoundException`). Make
  the token for a given page the same however many times it is fetched.
- **Error codes you may change at will.** Graph lists "changes to error codes"
  as non-breaking, which undermines telling clients to code against `code`.
  Treat codes as contract.
- **Two spellings of one field.** The errors page shows `innerError` in the
  example and `innererror` in the schema. Pick one.
- **`$` as optional on some APIs only.** Either require it or accept both
  forms everywhere.

---

## Sources

Microsoft Graph documentation, read 2026-12-29:
[use the API](https://learn.microsoft.com/en-us/graph/use-the-api) ·
[errors](https://learn.microsoft.com/en-us/graph/errors) ·
[paging](https://learn.microsoft.com/en-us/graph/paging) ·
[query parameters](https://learn.microsoft.com/en-us/graph/query-parameters) ·
[throttling](https://learn.microsoft.com/en-us/graph/throttling) ·
[versioning and support](https://learn.microsoft.com/en-us/graph/versioning-and-support) ·
[JSON batching](https://learn.microsoft.com/en-us/graph/json-batching) ·
[delta query](https://learn.microsoft.com/en-us/graph/delta-query-overview) ·
[webhooks delivery](https://learn.microsoft.com/en-us/graph/change-notifications-delivery-webhooks)

[Microsoft Graph REST API guidelines](https://github.com/microsoft/api-guidelines/blob/vNext/graph/GuidelinesGraph.md),
read 2026-12-29, for the casing, naming, `PATCH`/upsert and top-level error
code rules. That document was read through a summarising fetch, so treat its
rules as paraphrased.

Not verified: anything against the live API. The guidelines document says
deprecated elements are supported "for a minimum of 36 months", while the
versioning page says at least 24 months; this file uses the published 24. Not
read: the lifecycle notification payloads, the per-service throttling limits,
and the `unknownFutureValue` evolvable-enum sentinel, which the guidelines
summary did not mention.
