# API.md — Box style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Box's Content API.
>
> **Pick this style when** your API stores documents that many people edit, so
> lost updates are a real risk; when admins and service accounts act for end
> users; and when objects are large enough that clients should choose which
> fields they pay for.
>
> **Do not pick it when** you want one pagination scheme and one way to fetch
> an object. Box gives you two of each, for good historical reasons that you
> do not share.

## Identity in one line

Every object — including an error — has `type` and `id`; files carry an
`etag` you send back in `if-match`; a `fields` parameter picks the
representation; and an admin token acts as anyone with one `as-user` header.

---

## Rules

### Take this: optimistic concurrency on every mutable item

The single best idea in this API.

- Give every mutable item an `etag` and return it in every representation,
  including the smallest.
- Honour `if-match` on writes and deletes: `PUT /files/:id`,
  `DELETE /files/:id`, `POST /files/:id/content` (a new version),
  and the same for folders and web links. A stale etag gets **`412`** with
  code `precondition_failed` — "retrieve it again and retry."
- Honour `if-none-match` on reads (`GET /files/:id`, `GET /folders/:id`,
  `GET /web_links/:id`, `GET /shared_items`) and answer `304` with an empty
  body when nothing changed.
- List, on one page, exactly which endpoints support which precondition. A
  client cannot rely on a guarantee it has to discover by trial.
- Why it is worth copying: two people saving the same document is the normal
  case in a content API, not an edge case. Without `if-match`, the second
  save silently destroys the first.

### Take this: representations the client chooses

- Define three variants of each resource:
  - **mini** — what appears when the object is nested inside another response,
    such as entries in a folder's `item_collection`;
  - **standard** — the default from the object's own endpoint,
    `GET /files/:id`;
  - **full** — every field that exists, available on request.
- Let the client name the fields it wants with `fields`, comma-separated. When
  `fields` is given, return **only** those plus the base set — for a file,
  `type`, `id` and `etag`:

  ```sh
  curl "https://api.box.com/2.0/files/12345?fields=is_package,lock" \
    -H "authorization: Bearer ACCESS_TOKEN"
  ```

  ```json
  { "etag": "1", "id": "12345", "is_package": false, "lock": null, "type": "file" }
  ```

- The base set always includes what a client needs to identify and safely
  update the object. A sparse response that drops the `etag` would undo the
  rule above.

### Take this: `type` on everything

- Every object has a `type` string (`"file"`, `"folder"`) beside
  its `id`. Mixed collections — a folder's items — are then self-describing.
- **Errors are objects too**, with `"type": "error"`:

  ```json
  {
    "type": "error",
    "status": 409,
    "code": "item_name_in_use",
    "message": "<human-readable description>",
    "help_url": "/guides/api-calls/permissions-and-errors/common-errors/",
    "request_id": "<id for support>"
  }
  ```

- `code` is a `snake_case` string, stable and specific. `status` repeats the
  HTTP status. `request_id` is what support asks for. `help_url` points at the
  troubleshooting page.

### Take this: error codes that name the domain state

Specific codes are cheap and save integrators hours. A sample of Box's:

| Status | `code` | Meaning |
|---|---|---|
| `400` | `bad_digest` | Uploaded bytes do not match the supplied checksum |
| `403` | `access_denied_item_locked` | The item is locked |
| `403` | `storage_limit_exceeded` | Account is out of storage |
| `404` | `trashed` | The item exists, but is in the trash |
| `409` | `item_name_in_use` | A sibling already has this name |
| `409` | `name_temporarily_reserved` | A duplicate request is still processing; wait at least 60 seconds |
| `410` | `session_expired` | The upload session expired |
| `411` | `length_required` | `content-length` missing |
| `412` | `precondition_failed` | The etag no longer matches |
| `429` | `rate_limit_exceeded` | Back off for `retry-after` seconds |

- `404 trashed` is the one to steal. "Not found" and "you deleted it, and it is
  recoverable" call for different UI, and only the server knows which it is.
- `name_temporarily_reserved` turns a double-submitted create into a clear,
  retryable conflict instead of two objects with the same name.

### Take this: act as another user, explicitly

- Let an admin or service token act for a user with an `as-user` header holding
  the user's ID:

  ```sh
  curl https://api.box.com/2.0/folders/0 \
    -H "as-user: [USER_ID]" \
    -H "authorization: Bearer [ACCESS_TOKEN]"
  ```

- Make it opt-in per app (Box requires "Make API calls using the as-user
  header" to be enabled), and restrict it to Admin or Co-Admin principals.
- Reject nonsense: an `as-user` equal to the caller is a `403`, and a service
  account's own ID cannot be impersonated.
- Every request then runs with that user's permissions, so the audit log and
  access checks stay correct without a separate token per user.

### Take this: webhooks signed with two keys at once

- Sign each delivery twice, in `BOX-SIGNATURE-PRIMARY` and
  `BOX-SIGNATURE-SECONDARY`, using two independent keys. A receiver accepts
  the payload if **either** verifies. Key rotation is then: rotate one key,
  update the receiver, rotate the other — with no window of rejected events.
- Send `BOX-DELIVERY-TIMESTAMP`. The signature is HMAC-SHA256 over the **body
  bytes followed by the timestamp bytes**, Base64-encoded.
- Tell receivers to reject a timestamp more than ten minutes old.

### Pagination

- Offer **marker** pagination for anything large or changing: `marker`,
  `limit`, and `usemarker=true` on endpoints that support both schemes.
  The response has `entries`, `limit` and `next_marker`; a `null` or empty
  `next_marker` means the end.
- Offset pagination (`offset`, `limit`, `total_count`) is capped: Box's maximum
  `offset` is 9999.
- An over-large `limit` is clamped to the maximum, and the response's `limit`
  reports what was actually used.

### Rate limits

- Limit per user and say what for: Box allows 1000 requests per minute per
  user, 240 uploads per minute per user, and search at 6 per second and 60 per
  minute per user, 12 per second per enterprise.
- `429` carries `retry-after` in seconds.

---

## Recognisable markers

1. `"type"` on every object, including `"type": "error"`.
2. `fields=` returning only the named fields plus `type`, `id`, `etag`.
3. `if-match` on writes with `412 precondition_failed`.
4. An `as-user` header for impersonation.
5. `BOX-SIGNATURE-PRIMARY` and `BOX-SIGNATURE-SECONDARY` on webhooks.

---

## Do not copy

- **Two pagination schemes, selected by `usemarker`.** Clients must check each
  endpoint's docs to know which they get. Ship markers only.
- **A versioned path that never versions.** `/2.0/` has nothing to increment
  to. Version in a header, or use `/v2`.
- **One `429` code for two situations.** Box returns `rate_limit_exceeded` both
  for a per-minute limit and for an exhausted monthly AI quota, which has no
  `retry-after` and will not clear by waiting. Give the quota case its own code.
- **Reused codes with different meanings.** Box warns that some codes "appear
  with different messages," so clients are told to read `message`. A code that
  needs its prose to be understood is not a code.
- **`total_count` defined as "one greater than the offset of the last item."**
  That is a count only if nothing changes while paging. Drop it, or call it an
  estimate.
- **Magic IDs.** Folder `0` as the root is memorable and collides with any
  client that treats `0` as "unset." Expose the root as a named alias.

---

## Sources

Box developer documentation, read 2026-12-29:
[common errors](https://developer.box.com/guides/api-calls/permissions-and-errors/common-errors/) ·
[rate limits](https://developer.box.com/guides/api-calls/permissions-and-errors/rate-limits/) ·
[pagination](https://developer.box.com/guides/api-calls/pagination/) ·
[marker-based pagination](https://developer.box.com/guides/api-calls/pagination/marker-based/) ·
[offset-based pagination](https://developer.box.com/guides/api-calls/pagination/offset-based/) ·
[request extra fields](https://developer.box.com/guides/api-calls/request-extra-fields/) ·
[ensure consistency](https://developer.box.com/guides/api-calls/ensure-consistency/) ·
[as-user header](https://developer.box.com/guides/authentication/jwt/as-user/) ·
[webhook signatures](https://developer.box.com/guides/webhooks/v2/signatures-v2/)

Not verified: whether `prev_marker` exists (the marker page does not document
it); the numeric maximum `limit` per endpoint; what an `offset` above 9999
returns; any rate-limit headers beyond `retry-after`; the webhook retry
schedule; and that folder `0` is the root beyond its use in Box's own
examples. The example error body is assembled from the documented field list,
not copied from a live response.
