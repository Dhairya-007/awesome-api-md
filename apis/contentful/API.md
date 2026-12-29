# API.md — Contentful style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Contentful's Content
> Delivery and Content Management APIs.
>
> **Pick this style when** you serve a graph of structured content — entries
> that link to other entries and assets — to many read-heavy front ends from a
> CDN, while editors write through a separate, stricter API, and clients need
> to keep a local copy in sync.
>
> **Do not pick it when** reads and writes share one audience, or when your
> data is not a link graph. The value is in the read side; the write side is a
> conventional CRUD API with version locking.

## Identity in one line

Every object — entry, asset, list, link, error — carries a `sys` block;
links are `{"sys": {"type": "Link", ...}}` resolved into a side-loaded
`includes`; separate hosts for delivery, preview and management; and a sync
endpoint that returns deltas, deletions included.

---

## Rules

### Take this: one metadata block on everything

- Put system metadata under `sys` on **every** resource and keep user content
  out of it. `sys` holds `type`, `id`, `space`, `environment`, `contentType`,
  `revision`, `createdAt`, `updatedAt`; user-defined content lives beside it,
  never inside it.
- Use `sys.type` to say what a JSON object is, even when it is not a stored
  resource: `"Array"` for a collection, `"Link"` for a reference, `"Error"` for
  an error, `"DeletedEntry"` in a sync. A client dispatches on one key.
- A user-defined field can never collide with a system field, because they are
  in different objects.

### Take this: links as typed references, side-loaded on request

The single best idea in this API.

- Represent a reference as a link object, never as a bare ID or an embedded
  copy:

  ```json
  { "sys": { "type": "Link", "linkType": "Entry", "id": "il-doges-nice-menu" } }
  ```

- Let the caller choose how deep to resolve: `include=0` to `include=10`,
  default `1`.
- Return resolved items **once**, in an `includes` object grouped by type, "when
  not already fetched in the `items` array":

  ```jsonc
  {
    "sys": { "type": "Array" },
    "total": 1256, "skip": 0, "limit": 100,
    "items": [ /* entries, with Link objects in their fields */ ],
    "includes": { "Entry": [ /* ... */ ], "Asset": [ /* ... */ ] }
  }
  ```

- A graph with shared nodes stays a graph: an author linked from fifty posts
  appears once in `includes`, not fifty times.
- When a link cannot be resolved (the target is unpublished), leave it out of
  `includes` and report it in an `errors` array on the same `200` response, so
  the client knows the gap is deliberate.

### Take this: separate APIs for separate audiences

- **Delivery**: `https://cdn.contentful.com`, published content only, cached at
  the edge, read-only.
- **Preview**: the same shape, resolving links against drafts.
- **Management**: `https://api.contentful.com`, reads and writes, uncached.
- Different hosts let each have its own tokens, caching and limits. Delivery's
  limit — 55 requests per second — applies to "requests that do hit the
  Content Delivery API," so cached responses are free; Management's is 7 per
  second.
- Accept the token as `Authorization: Bearer <token>` (or an `access_token`
  query parameter on delivery, for static sites).

### Take this: a sync endpoint with deletions

- `GET .../sync?initial=true` returns the whole space, page by page. Follow
  `nextPageUrl` until it is absent; the last page carries `nextSyncUrl`, which
  embeds a sync token.
- Calling `nextSyncUrl` later returns **only what changed** — including
  `DeletedEntry` and `DeletedAsset` items for what was removed.
- Without tombstones, a client can learn about new and changed content but
  never about removals, and its copy silently diverges. Send them.
- Allow `limit` up to 1000 per sync page.

### Take this: two pagination modes, for two jobs

- `skip` and `limit` with `total` are for "random access into a bounded result
  set" — page 7 of a search result. Say plainly: "Don't use `skip` to iterate
  through an entire collection."
- `cursor=true` is for iteration: follow `pages.next` until it is omitted, and
  `pages.prev` to go back. The response "does not include a total count or a
  skip property." A changed `limit` persists to later pages.

### Take this: optimistic locking on every write

- Every resource has `sys.version`. To update, send it back:
  `X-Contentful-Version: <current version>`. If someone else wrote first, the
  update is rejected, and the error is `409 VersionMismatch`.
- Use a vendor media type on writes:
  `Content-Type: application/vnd.contentful.management.v1+json`. The version of
  the body format is then explicit in every request.

### Errors

- Errors are objects with `sys.type: "Error"`, a `sys.id` naming the error, a
  `message`, and `details` when the input was at fault:

  | Status | `sys.id` |
  |---|---|
  | `400` | `BadRequest`, `InvalidQuery` |
  | `401` | `AccessTokenInvalid` |
  | `403` | `AccessDenied` |
  | `404` | `NotFound` |
  | `409` | `VersionMismatch` |
  | `422` | `ValidationFailed`, `UnknownField`, `InvalidEntry` |
  | `429` | `RateLimitExceeded` |
  | `500` | `ServerError` |
  | `502` | `Hibernated` |

- `Hibernated` is the one worth noticing: an idle environment that has been
  suspended is a real state, and naming it saves a support ticket.

### Rate limits

- Report per-second quota in headers: `X-Contentful-RateLimit-Second-Limit`,
  `X-Contentful-RateLimit-Second-Remaining`, and on `429`,
  `X-Contentful-RateLimit-Reset` — "the number of seconds until the next
  request can be made."

---

## Recognisable markers

1. A `sys` object on every resource, list, link and error.
2. `{"sys": {"type": "Link", "linkType": "Entry", "id": ...}}` references.
3. `include=N` with an `includes` object of `Entry` and `Asset` arrays.
4. `initial=true`, `nextPageUrl`, `nextSyncUrl` and `DeletedEntry` items.
5. `X-Contentful-Version` on every update.

---

## Do not copy

- **Errors inside a `200`.** Unresolved links reported in `errors` on a
  successful response are easy to miss. If you keep partial success, name the
  member for what it is (`unresolved`) and document that clients must check it.
- **Inconsistent names for one condition.** The links guide calls it an
  `unresolvableLink` error while its example uses `"id": "notResolvable"`.
  One condition, one identifier.
- **Tokens in query strings.** `access_token=` ends up in CDN and proxy logs.
  It is tolerable for public, read-only delivery tokens; never accept it for
  preview or management.
- **`502` for a hibernated environment.** `502` means an upstream failed. A
  suspended environment is `503` with `Retry-After`, or a `409` with an action.
- **`skip` pagination that is still the default.** If iterating with `skip` is
  wrong, make the cursor mode the default and opt in to offsets.
- **Two pagination envelopes.** `total`/`skip`/`limit` in one mode and `pages`
  in the other means two code paths in every client.

---

## Sources

Contentful developer documentation, read 2026-12-29:
[Content Delivery API reference](https://www.contentful.com/developers/docs/references/content-delivery-api/) ·
[Content Management API reference](https://www.contentful.com/developers/docs/references/content-management-api/) ·
[errors](https://www.contentful.com/developers/docs/references/errors/) ·
[links](https://www.contentful.com/developers/docs/concepts/links/) ·
[synchronization](https://www.contentful.com/developers/docs/concepts/sync/)

Not verified: the Preview API host name; the maximum `limit` for ordinary
collection queries (sync allows 1000); whether `requestId` appears in error
bodies; the exact path of the sync endpoint (shown here as `.../sync`); whether
`409 VersionMismatch` is what a stale `X-Contentful-Version` returns (the
management reference says only that the update is rejected; the status and
ID come from the errors page); and the Management API's publish endpoints.
The reference pages are long and were read in parts.
