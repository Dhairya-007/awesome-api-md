# API.md — Confluence Cloud (REST v2) style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Confluence Cloud
> REST API v2.
>
> **Pick this style when** your resources are documents: versioned, drafted
> before they are published, deleted to a trash before they are destroyed, and
> stored in more than one body format.
>
> **Do not pick it when** you need one rich error contract or a documented
> concurrency rule — the v2 reference pages read here show neither in detail.
> Pair it with [`rfc9457`](../rfc9457/API.md) for errors.

## Identity in one line

Cursor paging in a `Link` header mirrored in `_links.next`, kebab-case query
flags (`body-format`, `include-labels`), a `version` object on every write,
and `status` that moves a page from draft to current to trash.

---

## Rules

### URLs

- Version under the product path: `/wiki/api/v2/pages`, `/wiki/api/v2/pages/{id}`,
  `/wiki/api/v2/spaces/{id}/pages`, `/wiki/api/v2/labels/{id}/pages`.
- When a v2 replaces a v1, **redesign rather than rename**. Confluence v2 is
  described as an API "with definitions and performance intended to be an
  improvement over v1" — new paths, new paging, new parameter style.
- Serve a collection from every parent it belongs to (`/spaces/{id}/pages`,
  `/labels/{id}/pages`) as well as from the top-level `/pages` with a
  `space-id` filter.

### Query parameters

- Query parameters are kebab-case: `space-id`, `body-format`, `get-draft`,
  `root-level`. Body fields are camelCase: `spaceId`, `parentId`, `authorId`,
  `createdAt`. Keep the two worlds separate and consistent within each.
- Filters that take several values are arrays: `id`, `space-id`, `status`.
- **Use explicit `include-*` booleans instead of a free-form expand string.**
  `GET /pages/{id}` takes `include-labels`, `include-properties`,
  `include-operations`, `include-likes`, `include-versions`, `include-version`.
  Each extra is a named, typed, documentable flag.
- Let the caller choose the body representation with `body-format`; without it,
  the heavy body is not returned.

### The document object

```jsonc
{
  "id": "<string>",
  "status": "current",
  "title": "<string>",
  "spaceId": "<string>",
  "parentId": "<string>",
  "parentType": "page",
  "position": 57,
  "authorId": "<string>",
  "ownerId": "<string>",
  "createdAt": "<string>",
  "version": {
    "number": 19,
    "message": "<string>",
    "minorEdit": true,
    "authorId": "<string>",
    "createdAt": "<string>"
  },
  "body": { "storage": {}, "atlas_doc_format": {} },
  "_links": { "webui": "<string>", "editui": "<string>", "tinyui": "<string>" }
}
```

- Separate `authorId` (who created it) from `ownerId` (who is responsible for
  it now), and keep `lastOwnerId`.
- Embed the **current version** as an object, not a bare number: who made it,
  when, a message, and whether it was a minor edit.
- Key the body by representation (`storage`, `atlas_doc_format`), so one object
  can carry the same content in several formats.
- Give every object UI links — `webui`, `editui`, `tinyui` — and put the host in
  `_links.base` at the collection level, so links stay relative.

### Writes

- **Create** with `POST /pages`: `spaceId` is required; `status` defaults to
  published, and a published page must have a `title`. Send
  `"status": "draft"` to create a draft instead.
- The write body names its format explicitly:

  ```json
  {
    "spaceId": "<string>",
    "status": "current",
    "title": "<string>",
    "parentId": "<string>",
    "body": { "representation": "storage", "value": "<string>" }
  }
  ```

- **Update** with `PUT /pages/{id}`: `id`, `status`, `title`, `body` and
  `version` are required. The `version` object carries the new `number` and an
  optional `message`:

  ```json
  { "id": "<string>", "status": "current", "title": "<string>",
    "body": { "representation": "storage", "value": "<string>" },
    "version": { "number": 237, "message": "<string>" } }
  ```

  Return `409 Conflict` when the update cannot be applied.
- Updating the published version **reconciles into the open draft**. Confluence
  documents that if the two have diverged a lot, the new content "may entirely
  override" the draft. If you do the same, say so as plainly.
- Split narrow edits into their own endpoints when they have different
  permissions or side effects: `PUT /pages/{id}/title`.
- Reject oversized bodies with `413 Request Entity Too Large`.

### Deletes: trash, then purge

- `DELETE /pages/{id}` moves a published page to the **trash**, restorable later.
  `204 No Content` on success.
- To destroy it, call `DELETE` again on the trashed page with `purge=true`,
  which needs a stronger permission.
- Drafts are deleted with `draft=true` and skip the trash.
- Two-step deletion gives users an undo without making every client implement
  one.

### Pagination

- Cursor-based. Request with `limit`; continue with the `cursor` the server
  gives you.
- Put the next page in a `Link` header **and** in the body:

  ```http
  Link: </wiki/api/v2/pages?limit=5&cursor=<cursor token>>; rel="next"
  ```

  ```json
  { "results": [ ], "_links": { "next": "<string>", "base": "<string>" } }
  ```

- When there is nothing more, send neither the `Link` header nor
  `_links.next`. Absence is the end signal.
- The cursor is opaque. The URL is relative; resolve it against `_links.base`.

### Authentication and scopes

- Basic auth for direct calls against the REST API; JWT or OAuth 2.0 for apps,
  with authorization by scopes or user impersonation.
- Name scopes `verb:resource:product`: `read:page:confluence`,
  `write:page:confluence`, `delete:page:confluence`. Document the scope on every
  operation, next to the user permission it also needs.
- Return only what the caller may see from list endpoints ("Only pages that the
  user has permission to view will be returned") rather than failing the
  whole list.

---

## Recognisable markers

1. `Link: <...&cursor=...>; rel="next"` mirrored in `_links.next`.
2. Kebab-case query flags: `body-format`, `space-id`, `include-labels`.
3. `"version": { "number": 19, "message": ..., "minorEdit": true }` on every page.
4. `"body": { "representation": "storage", "value": ... }` on writes.
5. Delete to trash, then `purge=true`.

---

## Do not copy

- **IDs that are strings in the body and integers in the path.** The reference
  types path `id` and the `space-id` filter as integers while the page object
  returns `"id": "<string>"`. Pick one type for an ID and use it everywhere —
  string, so it can grow.
- **`200 OK` for a create.** `POST /pages` documents `200` on success. Return
  `201 Created` with a `Location` header.
- **Two casing conventions for the same concept.** `space-id` in the query and
  `spaceId` in the body is the same field spelled twice. If you start clean,
  use one case for both.
- **`PUT` that requires the whole object to change a title** — and then a
  separate `PUT /title` endpoint to work around it. Use `PATCH` for partial
  updates.
- **Silent draft overwrite.** "The latest provided content may entirely override
  what was previously in the draft." Fail with `409` and let the client decide.

---

## Sources

Atlassian developer documentation, read 2026-12-29:
[Confluence REST API v2 intro (auth, cursor pagination, `Link` header)](https://developer.atlassian.com/cloud/confluence/rest/v2/intro/) ·
[Page API group (fields, create, update, delete, purge, `include-*`)](https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-page/)

Not verified: the v2 error body (neither page shows one; Jira's
`errorMessages` / `errors` collection may or may not apply); whether
`version.number` must be exactly current+1 and whether a stale number is what
triggers `409`; the default and maximum `limit`; rate-limit headers for
Confluence specifically (Atlassian's rate-limiting page covers Jira and
Confluence together but was read only for Jira); webhook delivery and signing.
Nothing here was checked against a live site.
