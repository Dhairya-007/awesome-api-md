# API.md — Meta Graph API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will model your data as nodes, edges and fields behind one
> host, let callers name the exact fields they want (nested as deep as they
> like), and pin every request to a dated version in the path.
>
> **Pick this style when** your data really is a social graph — people, pages,
> posts, photos, comments — and clients build screens that need a node plus a
> few of its connections in one call.
>
> **Do not pick it when** your clients need predictable HTTP semantics. Errors
> are told apart by numeric codes and subcodes rather than by status, and
> batches send bodies back as strings (see *Do not copy*).

## Identity in one line

`GET /v27.0/me?fields=posts.limit(5){message}` against `graph.facebook.com`:
nodes, edges and fields, numeric error codes with subcodes, and usage reported
in response headers.

---

## Rules

### Nodes, edges and fields

- Three concepts and no more: a **node** is an object with a unique ID, an
  **edge** is a connection between two nodes, a **field** is a property of a
  node.
- Serve everything from one host (`graph.facebook.com`). A node is `/{id}`; its
  edge is `/{id}/{edge}` (for example `/{page-id}/feed`).
- Give the caller an alias: `/me` is a special node that translates to the ID
  of the object behind the access token.
- Return a default set of fields, and let `fields` replace it:
  `GET /{user-id}?fields=name,email`. The `id` is always returned, whatever the
  caller asks for.

### Field expansion

The reason to choose this style.

- Let `fields` reach through edges with braces, to any depth:

  ```
  GET /me?fields=albums.limit(5){name,photos.limit(2){name,picture,tags.limit(2)}},posts.limit(5)
  ```

- Attach modifiers to an edge inside the field list: `.limit(n)` caps it,
  `.after(cursor)` pages it. A screen that needs a profile, its five latest
  albums and two photos from each makes one request.
- Say where it does not apply. Much of Meta's Marketing API cannot use field
  expansion on some or all connections, and those endpoints are documented as
  exceptions.

### Versioning

- Put the version in the path: `https://graph.facebook.com/v27.0/...`.
- Guarantee each version for **at least two years**; a version stops working two
  years after the release of the one that replaces it.
- Give each app a default version in its settings. A request with no version in
  the path ("unversioned") uses that default. Tell callers to always send one.
- Publish exact retirement dates in a changelog.
- Reserve the right to change any version at short notice for security or
  privacy reasons, and say so up front.

### Pagination

- Prefer cursors. The response carries both the cursors and ready-made links:

  ```json
  {
    "data": [ ],
    "paging": {
      "cursors": { "after": "<after-cursor>", "before": "<before-cursor>" },
      "previous": "https://graph.facebook.com/<user-id>/albums?limit=25&before=<before-cursor>",
      "next": "https://graph.facebook.com/<user-id>/albums?limit=25&after=<after-cursor>"
    }
  }
  ```

- Parameters: `limit` (the most that *may* come back), `after`, `before`.
- Stop when `next` is absent. An empty page can still carry a `next` link, so
  an empty `data` array is not the end.
- Tell clients not to store cursors: they can go stale as soon as items are
  added or deleted.
- For feeds, offer time-based paging with `since` and `until` (Unix timestamps)
  and recommend a window of no more than six months.
- Offer `offset` only on edges that support neither cursors nor time, and warn
  that its pages shift when items are added.

### Errors

- One envelope, with a numeric `code` and an optional `error_subcode`:

  ```json
  {
    "error": {
      "message": "Message describing the error",
      "type": "OAuthException",
      "code": 190,
      "error_subcode": 460,
      "error_user_title": "A title",
      "error_user_msg": "A message",
      "fbtrace_id": "EJplcsCHuLu"
    }
  }
  ```

- Separate the two audiences. `message` is for the developer; `error_user_title`
  and `error_user_msg` are written for the end user, in the request's locale,
  ready to put in a dialog.
- `fbtrace_id` is the support identifier. Ask for it in every bug report.
- Publish a table from code to **what to do**, not just to what it means:

  | Code | Meaning | Client action |
  |---|---|---|
  | `1`, `2` | Unknown or temporary service error | Wait and retry |
  | `4`, `17` | App or user is over its rate limit | Back off; check volume |
  | `10`, `200`–`299` | Permission missing | Ask for the permission |
  | `190` | Access token expired or invalid | Get a new token |
  | `368` | Temporarily blocked for policy | Wait and retry |
  | `506` | Duplicate post | Change the content |

- Use subcodes to say *why* a token failed: `458` app not installed, `460`
  password changed, `463` expired, `464` the user must log in on the website.

### Rate limits

- Report usage on every response, as JSON in a header, so clients slow down
  before they are blocked:

  ```http
  X-App-Usage: {"call_count": 28, "total_time": 25, "total_cputime": 25}
  ```

- For business-specific limits, send `X-Business-Use-Case-Usage` with `type`,
  `call_count`, `total_cputime`, `total_time` and
  `estimated_time_to_regain_access` (in minutes).
- Scale the app-wide limit with real usage: calls per hour = 200 × the app's
  daily active users, pooled across the app rather than per user.
- Give each kind of limit its own code: `4` app, `17` user, `32` Pages,
  `613` custom, and a block from `80000` for business use cases (`80001`
  Pages, `80002` Instagram, `80006` Messenger, `80008` WhatsApp Business
  Management).

### Batch requests

- `POST` to the host with a `batch` parameter holding a JSON array of up to
  **50** operations, each with `method` and `relative_url`, and `body` for
  writes.
- Let a later operation use an earlier result. Name the earlier one and refer to
  it with JSONPath:

  ```json
  [
    { "method": "POST", "name": "post-1", "relative_url": "PAGE-ID/feed", "body": "message=Hello" },
    { "method": "GET", "relative_url": "?ids={result=post-1:$.id}" }
  ]
  ```

- Return results in request order, each with a status `code`, `headers` and
  `body`. Count every operation in a batch against rate limits on its own.

### Webhooks

- Verify the endpoint with a `GET` carrying `hub.mode=subscribe`,
  `hub.challenge` and `hub.verify_token`. The receiver checks the token against
  the one it configured and replies with the `hub.challenge` value.
- Deliver a `POST` with a top-level `object` and an `entry` array; each entry
  has an `id`, a `time` and a `changes` array of `field` / `value` pairs.
- Sign every delivery with `X-Hub-Signature-256: sha256=...`, an HMAC-SHA256 of
  the payload keyed with the app secret.
- Expect `200 OK`. On failure, retry at once and then less and less often
  for 36 hours, then drop. Batch up to 1000 updates per delivery, but tell
  receivers that batching is not guaranteed and duplicates are possible.

### Securing calls

- Offer `appsecret_proof`: an HMAC-SHA256 of the access token keyed with the app
  secret, sent with each call. A stolen token alone is then not enough.
- Let an app require it ("Require App Secret"), which forces client-side calls
  through the app's own server.

---

## Recognisable markers

1. Nested `fields=edge.limit(n){field,edge{...}}` in one query string.
2. `/vNN.0/` path versions that each live for two years.
3. `"type": "OAuthException"` with a numeric `code`, `error_subcode` and
   `fbtrace_id`.
4. `paging.cursors.after` alongside ready-made `paging.next` URLs.
5. `X-App-Usage` JSON headers and `hub.challenge` webhook verification.

---

## Do not copy

- **Expired versions that quietly fall forward.** A call to a retired version
  is served by the oldest version still available, so behaviour changes under a
  client that did nothing. Reject an unknown or retired version with an error
  that names it.
- **An app-level default version.** It means the same URL behaves differently
  for two apps. Require the version on every request.
- **Errors defined by number alone.** The docs give a code table but no HTTP
  status per code. Pair every code with a status, so generic HTTP tooling sees
  failure as failure.
- **Strings inside JSON.** Batch response bodies are JSON-encoded strings that
  must be parsed a second time, and batch request bodies are form-encoded
  strings inside a JSON array. Nest real JSON.
- **Access tokens in the query string.** The reference examples pass
  `access_token=` in the URL, where it ends up in logs. Use the `Authorization`
  header.
- **`strtotime` values in `since` / `until`.** Accepting "any string PHP can
  parse" is not a contract. Take ISO 8601 or Unix seconds.

---

## Sources

Meta for Developers documentation, read 2026-12-29:
[Graph API overview](https://developers.facebook.com/docs/graph-api/overview) ·
[field expansion](https://developers.facebook.com/docs/graph-api/guides/field-expansion) ·
[versioning](https://developers.facebook.com/docs/graph-api/guides/versioning) ·
[paginated results](https://developers.facebook.com/docs/graph-api/results) ·
[error handling](https://developers.facebook.com/docs/graph-api/guides/error-handling) ·
[rate limiting](https://developers.facebook.com/docs/graph-api/overview/rate-limiting) ·
[batch requests](https://developers.facebook.com/docs/graph-api/batch-requests) ·
[webhooks getting started](https://developers.facebook.com/docs/graph-api/webhooks/getting-started) ·
[securing requests](https://developers.facebook.com/docs/graph-api/guides/secure-requests)

These pages were read through a summarising fetch rather than as raw HTML, so
quoted wording is close but may not be exact.

Not verified: the HTTP status that accompanies each error code (the pages do
not say), what unit the `X-App-Usage` values use, the webhook response timeout,
whether `depends_on` or `omit_response_on_success` exist on batch operations
(neither appears on the batch page), and a release cadence for new versions
(the versioning page gives none). The `X-App-Usage` numbers in the example are
illustrative.
