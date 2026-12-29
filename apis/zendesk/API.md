# API.md — Zendesk style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Zendesk Support
> (Ticketing) API.
>
> **Pick this style when** each customer gets their own subdomain, records are
> edited concurrently by many agents and automations, and bulk changes are
> big enough to run as background jobs.
>
> **Do not pick it when** you are starting clean and want one pagination model:
> Zendesk carries an offset model it now caps and a cursor model it
> recommends. Take the cursor half.

## Identity in one line

`https://{subdomain}.zendesk.com/api/v2/tickets.json`, bodies wrapped in the
resource name (`{"ticket": {...}}`), `page[size]`/`page[after]` cursors with
`meta.has_more`, `create_many`/`update_many` that return a `job_status`, and
`Idempotency-Key` on ticket creation.

---

## Rules

### URLs and bodies

- One host per customer, one version for the platform:
  `https://{subdomain}.zendesk.com/api/v2/...`.
- **Wrap single objects in their singular name, lists in their plural**:

  ```json
  { "ticket": { "subject": "My printer is on fire!", "comment": { "body": "The smoke is very colorful." } } }
  ```

  ```json
  { "tickets": [ ], "meta": { "has_more": true } }
  ```

  The wrapper names the type, and the same wrapper is used for request and
  response.
- Every object carries `id` and its own `url`. Timestamps are ISO 8601 in UTC
  (`"created_at": "2012-04-04T09:14:57Z"`).
- Property names are case-sensitive and documented as such: `"Body"` is not
  `"body"`.
- Require `Accept: application/json` on all requests and
  `Content-Type: application/json` on writes.
- `200` for `GET` and `PUT`, `201` for most `POST`s (with `Location`), `204` for
  `DELETE`.

### Pagination: cursor first

- Opt into cursor paging with `page[size]` (max 100 on most endpoints); go on
  with `page[after]` or `page[before]`:

  ```json
  {
    "tickets": [ ],
    "meta":  { "has_more": true, "after_cursor": "xxx", "before_cursor": "yyy" },
    "links": { "next": "https://example.zendesk.com/api/v2/tickets.json?page[size]=100&page[after]=xxx",
               "prev": "https://example.zendesk.com/api/v2/tickets.json?page[size]=100&page[before]=yyy" }
  }
  ```

- Stop when `meta.has_more` is `false`. Mirror `links.next` in a `Link` header
  where you can (Zendesk does in the Help Center API).
- If you must keep offset paging (`page`, `per_page`, `next_page`,
  `previous_page`, `count`), **cap its depth**: Zendesk fails requests beyond the
  first 100 pages / 10,000 records with `400` and a body explaining how to switch
  to cursors. Cursor paging has no depth limit.
- For syncing, offer incremental exports (records changed since a time) rather
  than asking clients to page the whole collection repeatedly.

### Idempotency on creation

- Accept `Idempotency-Key: {unique_key}` on ticket creation.
- Replay the cached response for a repeated key and the same body, and say
  whether you did in a response header:
  `x-idempotency-lookup: miss` on the first call, `hit` on the replay.
- Reject the same key with a different body:

  ```json
  { "error": "IdempotentRequestError", "description": "Request parameters don't match the given idempotency key" }
  ```

- Expire keys after a stated window (two hours). Do not store the key on the
  resource.

### Concurrent edits

- Offer an opt-in optimistic lock on updates: send `safe_update: true` with the
  `updated_stamp` you last read, and get a collision error instead of a silent
  overwrite.
- Use `409` for "two requests changed the same resource at once" and tell
  clients to serialise writes to one record.
- Use `422` for a well-formed request that makes no sense in the current state
  ("trying to close a ticket that's already closed").
- Let bulk updates add and remove list members without replacing the list:
  `additional_tags` and `remove_tags`.

### Bulk operations as jobs

- Provide `POST /api/v2/tickets/create_many` and
  `PUT /api/v2/tickets/update_many?ids=1,2,3` (same change to many) or with a
  `tickets` array (different change to each).
- Return a `job_status` object immediately and do the work in the background;
  clients poll "Show Job Status" for the result.
- Limit how many jobs one account may have queued or running at once.

### Errors

- Return a JSON object with an `error` code, a `description`, and for
  validation failures a `details` map from field to a list of typed problems:

  ```json
  {
    "error": "RecordInvalid",
    "description": "RecordValidation errors",
    "details": {
      "value": [
        { "type": "blank", "description": "can't be blank" },
        { "type": "invalid", "description": " is not properly formatted" }
      ]
    }
  }
  ```

- Return `X-Zendesk-Request-Id` on every response and ask for it in support
  tickets.
- Use `503` **with** `Retry-After` for a transient database timeout or
  deadlock, and `503` without it for an outage — the header itself says
  whether retrying soon is sensible.

### Rate limits

- Limit per account per minute, by plan, and report it:

  ```http
  X-Rate-Limit: 700
  X-Rate-Limit-Remaining: 699
  ratelimit-limit: 700
  ratelimit-remaining: 699
  ratelimit-reset: 41
  zendesk-ratelimit-tickets-index: total=100; remaining=99; resets=41
  ```

  The last header names a **specific endpoint's bucket** in one structured
  value — total, remaining and reset together.
- Return `429` with `Retry-After`.
- Add per-record limits where hot records need protection: Zendesk allows 30
  updates per ticket per user per 10 minutes, counting every request that saves
  the ticket.

### Authentication

- Prefer OAuth: `Authorization: Bearer {access_token}`. Require
  **global** OAuth clients for apps distributed to many customers, so no
  customer has to hand over their own credentials.
- Support CORS only for OAuth tokens, never for password-equivalent API tokens.

---

## Recognisable markers

1. `{"ticket": {...}}` / `{"tickets": [...]}` wrappers in both directions.
2. `page[size]` and `page[after]` with `meta.has_more`.
3. `x-idempotency-lookup: hit`.
4. `create_many` / `update_many` returning a `job_status`.
5. `zendesk-ratelimit-<endpoint>: total=...; remaining=...; resets=...`.

---

## Do not copy

- **`.json` in every path.** `/api/v2/tickets.json` is a format suffix from the
  XML era. Use `Accept`.
- **API tokens as Basic-auth passwords** (`{email_address}/token:{api_token}`).
  Zendesk now calls them deprecated and warns they "can be used to impersonate
  anyone in the account, including admins". Ship OAuth only.
- **`text/plain` error bodies** for some `4xx`s. A client should be able to
  parse every error the same way.
- **Two rate-limit header families on the same response** (`X-Rate-Limit` and
  `ratelimit-limit`). If you adopt the IETF names, drop the old ones on a date.
- **`safe_update: false` meaning the same as `true`**, and "omit the property"
  meaning off. A boolean whose `false` is ignored is not a boolean. Use
  `If-Match` with an ETag.
- **Idempotency on one endpoint.** Keys only on ticket creation leaves every
  other create unsafe to retry. Accept them on every `POST`.
- **`422` as a state-machine error.** Fine, but give it a stable `error` code
  so clients do not parse `description`.

---

## Sources

Zendesk developer documentation, read 2026-12-29:
[Pagination](https://developer.zendesk.com/api-reference/introduction/pagination/) ·
[Rate limits](https://developer.zendesk.com/api-reference/introduction/rate-limits/) ·
[Requests, responses and status codes](https://developer.zendesk.com/api-reference/introduction/requests/) ·
[Security and authentication](https://developer.zendesk.com/api-reference/introduction/security-and-auth/) ·
[Ticketing API introduction (idempotency)](https://developer.zendesk.com/api-reference/ticketing/introduction/) ·
[Tickets (`safe_update`, `update_many`, `additional_tags`, jobs)](https://developer.zendesk.com/api-reference/ticketing/tickets/tickets/)

Not verified: the error body returned by a `safe_update` collision (the
linked "Protecting against ticket update collisions" article was not read);
the job limit's numbers; webhook signing (Zendesk webhooks were not read).
Nothing here was checked against a live account.
