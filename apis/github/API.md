# API.md — GitHub style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like GitHub's REST API.
>
> **Pick this style when** your API is read-heavy, public or semi-public, has
> deeply nested resources that belong to an owner, and will be polled by
> clients you do not control. It is the best-documented answer in existence to
> "how do I stay compatible with thousands of integrators for a decade."
>
> **Do not pick it when** your API is mostly writes, or internal, or when you
> have no appetite for maintaining two live versions at once.

## Identity in one line

Nouns nested under their owner, versioned by a date header, paginated through a
`Link` header, and ruthlessly explicit about rate limits.

---

## Rules

### URLs

- Plural nouns, lowercase, hyphen-free: `/repos`, `/issues`, `/pulls`.
- Nest under the owning resource, deepest last:
  `/repos/{owner}/{repo}/issues/{issue_number}/comments`.
- Path parameters are URL-encoded. A `/` inside a segment becomes `%2F`.
- **No trailing slash.** `/repos/{owner}/{repo}/` must 404 where
  `/repos/{owner}/{repo}` succeeds. Verified; see
  [VERIFICATION.md](../../VERIFICATION.md#github-the-error-envelope).
- Give each resource a numeric or slug identifier in the path, never a composite
  key and never a query parameter that is really an identifier.

### Versioning

- One request header: `X-GitHub-Api-Version: 2022-11-28`. For your API, use
  your own prefix: `X-Acme-Api-Version`.
- The value is a plain date, `YYYY-MM-DD`, being the day that version shipped.
- A request with no header gets the **oldest supported version**, not the
  newest. New clients opt in; old clients never break.
- An unsupported version is `400`. A retired one is `410 Gone`.
- Breaking changes — removing a field, renaming one, narrowing a type — ship
  only in a new version. Additive changes ship to every live version at once.
- Announce retirement with `Deprecation` and `Sunset` response headers, both in
  HTTP-date format, and support the old version for a stated window. GitHub
  uses 24 months after its successor ships; pick a number and publish it.

### Pagination

- `?per_page=30&page=2`. Default 30, maximum 100.
- **Clamp silently.** `per_page=5000` returns 100 and no error.
- The page links go in a `Link` response header, not the body:

  ```http
  Link: <https://api.example.com/repos/o/r/issues?page=2>; rel="prev",
        <https://api.example.com/repos/o/r/issues?page=4>; rel="next",
        <https://api.example.com/repos/o/r/issues?page=515>; rel="last"
  ```

- `rel` is one of `first`, `prev`, `next`, `last`. Omit any you cannot compute —
  `last` is often unknowable on a large collection — and omit the whole header
  when the result fits on one page.
- Carry `per_page` into the generated links so a client that follows `next`
  keeps its page size.
- The body is a bare JSON array, not an envelope. An endpoint with nothing to
  return may answer `204 No Content` instead of `[]`.
- Use `since` or `before`/`after` cursors instead of `page` for append-only
  collections where offsets drift under you.

### Errors

Three fields, always, and nothing else at the top level:

```jsonc
{
  "message": "Not Found",
  "documentation_url": "https://docs.example.com/rest/repos/repos#get-a-repository",
  "status": "404"
}
```

- `message` is for a human reading a log. Sentence case, no trailing period.
- `documentation_url` points at **the specific operation**, not a generic error
  page. Fall back to the API index only when you cannot tell which operation
  was meant.
- `status` is the HTTP status **as a string**. Yes, it duplicates the status
  line. It means a client that logs only the body still knows what happened.
- Validation failures add an `errors` array, each entry carrying a `code` from a
  fixed vocabulary: `missing`, `missing_field`, `invalid`, `already_exists`,
  `unprocessable`, `custom`. A fixed vocabulary is what lets a client branch on
  the failure instead of regex-matching your prose.

Status codes, used precisely:

| Status | When |
|---|---|
| `400` | Unparseable JSON, a body that is not an object, an unknown API version |
| `401` | No credentials, or credentials that are not valid |
| `403` | Authenticated but not allowed, and rate limiting |
| `404` | Missing — **and also forbidden-but-private** (see below) |
| `410` | A retired API version, or a resource intentionally gone for good |
| `422` | Syntactically valid, semantically wrong: missing fields, bad types |
| `429` | Rate limited |

- **Return `404`, not `403`, for a private resource the caller cannot see.** A
  `403` confirms the resource exists, which leaks the names of private
  repositories to anyone who can guess them. This is the single most-copied
  decision in GitHub's API and the reason to copy it.
- Use `404` for a wrong HTTP method too, rather than `405`.
- Cap request processing and fail rather than hang. GitHub terminates at 10
  seconds.

### Rate limits

Every response, not just the rejections, carries the budget:

```http
x-ratelimit-limit: 5000
x-ratelimit-remaining: 4947
x-ratelimit-used: 53
x-ratelimit-reset: 1766703600
x-ratelimit-resource: core
```

- `reset` is UTC epoch seconds. `resource` names which bucket was charged, so a
  client with several budgets can tell them apart.
- Over the limit is `403` **or** `429`, with `x-ratelimit-remaining: 0`. Clients
  must handle both; pick one and document it.
- Run a **secondary** limit for burst and concurrency — concurrent requests in
  flight, writes per minute — separate from the hourly budget. Signal it with
  `retry-after` in seconds.
- Weight writes heavier than reads. GitHub charges a read 1 point and a write 5.
- Expose a `GET /rate_limit` endpoint that does not itself consume budget, and
  document that the headers, not that endpoint, are authoritative.

### Conditional requests

- Return an `ETag` on every `GET`, weak (`W/"..."`) is fine.
- Honour `If-None-Match` with `304 Not Modified` and no body.
- **Do not charge the 304 against the rate limit.** Verified on GitHub's
  authenticated bucket: four replays, `used` pinned at 53. This is what makes
  ETag polling viable, and an API that charges for 304s has given clients no
  reason to send them. See
  [VERIFICATION.md](../../VERIFICATION.md#github-do-conditional-requests-cost-rate-limit).
- Support `If-Modified-Since` as a weaker fallback.

### Requests and representations

- Request and response bodies are JSON objects. A non-object body is `400`.
- `Accept: application/vnd.github+json` — a vendor media type with a `+json`
  suffix. Use your own: `application/vnd.acme+json`.
- **Require a `User-Agent`** and reject requests without one. It is how you
  identify a misbehaving integration before you have to ban an IP.
- `PATCH` for partial updates, `PUT` only for idempotent replace-or-create of a
  whole subresource, `DELETE` returning `204 No Content`.
- Timestamps are ISO 8601 in UTC: `2026-12-25T09:41:00Z`.
- Field names are `snake_case`.
- Tell the caller what permission a failed call needed, in a response header
  (`X-Accepted-GitHub-Permissions: contents=read`). It turns a support ticket
  into a self-service fix.

### Webhooks

- One `POST` per event, `application/json`.
- Headers name the event and make it traceable: an event name
  (`X-GitHub-Event: check_run`), a delivery GUID (`X-GitHub-Delivery`), and the
  hook's identity.
- **Sign the body** with an HMAC in `X-Hub-Signature-256`, SHA-256. If you still
  have a SHA-1 header, mark it legacy and stop documenting it.
- Event and action names are lowercase `snake_case`. Carry the action in the
  body as `action`, so one event type covers `created`, `completed`, `deleted`
  rather than multiplying event names.
- Every payload carries the context it happened in: `repository`,
  `organization`, `sender`, `installation`.
- Cap the payload size, document the cap, and drop deliveries over it rather
  than truncating. GitHub's cap is 25 MB.

---

## Recognisable markers

If someone squints at your API and says "this is GitHub-shaped," it is because
of these five, in order:

1. `404` for things you are not allowed to see.
2. Pagination in a `Link` header rather than a body envelope.
3. A date in a version header, with the *oldest* version as the default.
4. Rate-limit headers on every response, including successful ones.
5. `{ message, documentation_url, status }` and nothing else.

---

## Do not copy

- **`status` as a string in the error body.** It is GitHub's convention and it
  is harmless, but if you are starting fresh, a number is a number. Copy the
  three-field shape; the string is not the point.
- **`404` for a wrong HTTP method.** Hiding existence is worth a misleading
  404; hiding it from someone who sent `POST` to a `GET` endpoint just costs
  them an afternoon. Use `405` with an `Allow` header.
- **Offset pagination as the default.** GitHub carries `page` for compatibility
  reasons that do not apply to a new API. If your collection is append-heavy,
  start with cursors and never migrate.
- **Two live versions for 24 months.** That window is affordable because GitHub
  is GitHub. Pick a support window you can actually staff.

---

## Sources

Documentation, read 2026-12-25:
[about the REST API](https://docs.github.com/en/rest/about-the-rest-api/about-the-rest-api) ·
[pagination](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api) ·
[rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) ·
[troubleshooting](https://docs.github.com/en/rest/using-the-rest-api/troubleshooting-the-rest-api) ·
[API versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions) ·
[webhook payloads](https://docs.github.com/en/webhooks/webhook-events-and-payloads)

Measured against the live API, because the docs do not state it: the error
envelope, the trailing-slash 404, conditional-request cost, and version-header
enforcement. Scripts and raw output in
[VERIFICATION.md](../../VERIFICATION.md).
