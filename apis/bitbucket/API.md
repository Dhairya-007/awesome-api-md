# API.md — Bitbucket Cloud style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Bitbucket Cloud
> 2.0 REST API.
>
> **Pick this style when** your objects are large and deeply related, when
> different callers need very different slices of the same object, and when you
> want one filter language shared by every collection instead of a bespoke set
> of query parameters per endpoint.
>
> **Do not pick it when** your callers are simple scripts that would rather pass
> `?status=open` than learn a query grammar, or when you need idempotent
> retries on writes — Bitbucket documents nothing for that.

## Identity in one line

A `values`/`next` page envelope, a `fields` parameter that adds and removes
parts of the response, an SQL-like `q=` on every list, `links` on every
object, and brace-wrapped UUIDs that survive renames.

---

## Rules

### URLs and identifiers

- One version prefix for the whole surface: `https://api.bitbucket.org/2.0/...`.
- Address resources by their human path — `/2.0/repositories/{workspace}/{repo_slug}`
  — and **also by UUID**, interchangeably. A UUID is distinct from the
  username, team name and repository name, and stays the same when those
  change. Integrations that store UUIDs do not break on a rename.
- Serialize UUIDs **inside curly braces** and expect them URL-encoded in paths:

  ```http
  GET /2.0/users/%7Bc788b2da-b7a2-404c-9e26-d3f077557007%7D
  ```

  ```json
  "uuid": "{c788b2da-b7a2-404c-9e26-d3f077557007}"
  ```

- Put a `type` field on every object (`"type": "user"`, `"type": "error"`), so
  a client can dispatch on any JSON it receives.
- Use the four verbs plainly: `GET` reads, `POST` creates, `PUT` updates,
  `DELETE` removes.
- Timestamps are ISO 8601. Return UTC (`+00:00`) unless the original local
  offset is meaningful, in which case keep it.

### Links on every object

- Every object carries a `links` element of named `href`s to itself, its
  related collections and its HTML page:

  ```json
  "links": {
    "self":         { "href": "https://api.bitbucket.org/2.0/users/tutorials" },
    "repositories": { "href": "https://api.bitbucket.org/2.0/repositories/tutorials" },
    "html":         { "href": "https://bitbucket.org/tutorials" }
  }
  ```

- Wrap each link in an object rather than mapping the name straight to a
  string — it leaves room to add fields to a link later.

### Condensed and full objects

- An object fetched from its own `self` URL or from its collection is **full**.
  The same object embedded in another (a repository's `owner`, a pull request's
  `destination.repository`) is **condensed**: a fixed, standard subset of
  fields, the same wherever it is embedded.
- Some expensive fields are returned only from `self`, not from the collection
  (a pull request's `reviewers` and `participants`). Document which.

### Partial responses: `fields`

- One `fields` query parameter, comma-separated, never repeated:
  `?fields=owner.display_name,uuid,links.self.href`.
- Three modes, combinable left to right:

  | Syntax | Effect |
  |---|---|
  | `-links` | remove a field from the default response |
  | `+reviewers` | add a field not normally returned, keeping the defaults |
  | `owner.display_name` | return only the fields named |
  | `-links.*` | `*` matches every field at that level |
  | `-*,+foo,+bar` | clear the root, then add back `foo` and `bar` |

- Dot paths reach into embedded objects and through the page envelope:
  `+values.destination.repository.owner`.
- `fields=*` discovers every field an endpoint can return.
- Document that `+` must be sent as `%2B`, or it decodes to a space and silently
  matches nothing.

### Filtering and sorting: `q` and `sort`

- Every paginated collection accepts the **same** filter language in `q`:

  ```http
  GET /2.0/repositories/foo/bar/issues?q=state="new"&sort=-updated_on
  ```

  ```text
  (state = "open" OR state = "new") AND assignee = null
  source.repository.full_name != "main/repo" AND state = "OPEN"
  created_on > 2015-10-04T14:00:00-07:00
  ```

- Operators: `=`, `!=`, `~` (case-insensitive contains), `!~`, `>`, `>=`, `<`,
  `<=`, `IN`, `NOT IN`, joined with `AND` / `OR` and parentheses.
- Types: double-quoted strings, numbers, `null`, unquoted `true`/`false`,
  unquoted ISO 8601 datetimes (UTC unless an offset is given), and
  parenthesized lists `("a", "b")`.
- Any field in the object's schema is filterable, and dot paths traverse
  embedded objects (`parent.owner.nickname = "bitbucket"`). Do **not** make the
  caller write the envelope prefix: `q=state="new"`, not `q=values.state="new"`.
- `sort` takes one field; prefix `-` for descending. Compound sorts are not
  supported — say so rather than ignoring the second key.

### Pagination

- Every collection is paginated, always, in one envelope:

  ```json
  {
    "size": 5421,
    "page": 2,
    "pagelen": 10,
    "next": "https://api.bitbucket.org/2.0/repositories/pypy/pypy/commits?page=3",
    "previous": "https://api.bitbucket.org/2.0/repositories/pypy/pypy/commits?page=1",
    "values": [ ]
  }
  ```

- **Only `values` and `next` are guaranteed.** `size`, `page` and `previous` are
  optional because they can be expensive. The last page has no `next`.
- `pagelen` is 10 to 100 globally; an endpoint may set its own default.
- `next` is **opaque**. Clients must not construct it or assume it is
  predictable — it may hold a page number on a finite list or an unpredictable
  hash on an iterator (commits). Some collections are forward-only and never
  return `previous`.

### Errors

- One error layout across the API, with the right HTTP status:

  ```json
  {
    "type": "error",
    "error": {
      "message": "Bad request",
      "fields": { "src": ["This field is required."] },
      "detail": "You must specify a valid source branch when creating a pull request.",
      "id": "d23a1cc5178f7637f3d9bf2d13824258",
      "data": { "extra": "Optional, endpoint-specific data." }
    }
  }
  ```

- `message` is always present. `fields` maps each invalid input on a `POST` or
  `PUT` to its problems. `detail` explains. `id` identifies the failure in your
  logs — ask users to quote it to support. `data` carries endpoint-specific
  extras.

### Request bodies

- JSON is the default for requests and responses. On create and update, accept
  the object's normal representation and let the caller omit immutable fields
  (`created_on`).
- Flat bodies may also be form-encoded for command-line convenience; nested
  ones must be JSON.

### Authentication

- OAuth 2.0 access tokens as `Authorization: Bearer {access_token}`, expiring
  after one hour; refresh tokens rotate on use.
- Repository, project and workspace **access tokens** bound to a resource
  rather than a person, scoped at creation.
- Personal API tokens over HTTP Basic (Atlassian email as username), with a
  required expiry of at most one year, not viewable or editable after creation —
  "designed to be disposable".

### Rate limits

- Measure authenticated calls per user and anonymous calls per IP, in a
  one-hour rolling window. Anonymous traffic is capped at 60 requests per hour.
- Where limits scale with plan size, say so in headers: `X-RateLimit-Limit`
  (total per hour, not remaining), `X-RateLimit-Resource` (the resource group),
  `X-RateLimit-NearLimit` (`true` when under 20% remains).

### Webhooks

- Send `X-Event-Key` (`repo:push`), `X-Hook-UUID`, `X-Request-UUID` and
  `X-Attempt-Number` on every delivery. Retry twice after a failed first
  attempt.
- When the hook has a secret, sign the raw body with HMAC and send
  `X-Hub-Signature: sha256=<hex>`, in the WebSub `method=signature` form.
  Receivers must compare in constant time — "never use a plain `==`".

---

## Recognisable markers

1. `fields=-links,+reviewers` — subtractive and additive partial responses.
2. One `q=` filter grammar with `~`, `IN` and `AND`/`OR` on every list.
3. `{ "values": [...], "next": "..." }` with only those two guaranteed.
4. `"uuid": "{...}"` — curly-braced UUIDs, interchangeable with slugs in paths.
5. `"type"` on every object, including `"type": "error"`.

---

## Do not copy

- **Curly braces around UUIDs.** `{c788...}` has to be URL-encoded as
  `%7B...%7D` in every path and stripped before any UUID parser will take it.
  Emit the bare UUID.
- **`PUT` for partial updates.** Bitbucket uses `PUT` to update "existing
  information" and lets callers omit fields. That is `PATCH` semantics under
  the wrong verb. Use `PATCH` for partial change.
- **A hand-rolled query language inside one parameter.** It is powerful, but
  every client must URL-encode a whole expression, and `+` in `fields` silently
  breaks unencoded. If you need it, also offer simple equality parameters.
- **`X-RateLimit-Limit` with no remaining count.** The header tells you the
  ceiling and a boolean "near"; it never tells you how many calls are left.
  Send remaining and reset as well.
- **Form-encoded bodies "for convenience".** Two encodings, one of which
  cannot express nesting, double your parser surface. Accept JSON.
- **The 1.0 API still answering** at `/1.0`. Retire old majors on a date.

---

## Sources

Atlassian documentation, read 2026-12-29:
[Bitbucket Cloud REST API intro (pagination, partial responses, filtering, UUIDs, errors, links, authentication)](https://developer.atlassian.com/cloud/bitbucket/rest/intro/) ·
[Event payloads (webhook headers)](https://support.atlassian.com/bitbucket-cloud/docs/event-payloads/) ·
[Manage webhooks (secrets and `X-Hub-Signature`)](https://support.atlassian.com/bitbucket-cloud/docs/manage-webhooks/) ·
[API request limits](https://support.atlassian.com/bitbucket-cloud/docs/api-request-limits/)

Not verified: the status code a rate-limited request receives (the limits
page does not name one), any webhook delivery timeout, and whether
`X-RateLimit-*` headers appear on endpoints without scaled limits. There is no
documented idempotency mechanism for writes. Nothing here was checked against
the live API.
