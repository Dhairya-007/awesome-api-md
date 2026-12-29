# API.md — RFC 9110 HTTP Semantics

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will use HTTP methods, status codes, validators and content
> negotiation the way the protocol defines them, instead of the way a framework
> happens to default.
>
> **Pick this when** you want the baseline every other file here assumes: which
> methods are safe and idempotent, which status code a situation calls for,
> which header that status code obliges you to send, and how optimistic
> concurrency works with `ETag` and `If-Match`.
>
> **Do not pick it when** you need a house style for naming, pagination or
> error bodies. RFC 9110 says nothing about those. Pair it with a provider file
> for shape and with [RFC 9457](../rfc9457/API.md) for the error body.

## Identity in one line

Methods with defined safety and idempotency, status codes that carry
obligations, strong and weak entity tags, preconditions evaluated in a fixed
order, and negotiation the server may decline.

---

## Rules

### Methods: pick by semantics, not by habit

- `GET`, `HEAD`, `OPTIONS` and `TRACE` are **safe**: their defined semantics are
  "essentially read-only" (§9.2.1). Never let a `GET` change state the client
  asked for. Logging and metrics are fine; the client "did not request that
  additional behavior and cannot be held accountable for it."
- `PUT`, `DELETE` and every safe method are **idempotent** (§9.2.2). Repeating
  the request has the same intended effect as sending it once, so clients may
  retry them automatically after a connection failure.
- `POST` and `PATCH` are not. A client "SHOULD NOT automatically retry a
  request with a non-idempotent method" without some other assurance (§9.2.2).
  That assurance is what [Idempotency-Key](../idempotency-key/API.md) adds.
- Do not define a body on `GET`. "Content received in a GET request has no
  generally defined semantics" (§9.3.1). A search too complex for a query string
  belongs in a `POST`.
- A general-purpose server MUST support `GET` and `HEAD` (§9.1). Answer a method
  you do not recognise or implement with `501 Not Implemented`.

### What each write returns

| Method | Outcome | Status |
|---|---|---|
| `POST` | Created a resource | `201 Created` with a `Location` header (SHOULD, §9.3.3) |
| `PUT` | Created the resource | `201 Created` (MUST, §9.3.4) |
| `PUT` | Replaced an existing one | `200 OK` or `204 No Content` |
| `DELETE` | Done, nothing to say | `204 No Content` |
| `DELETE` | Done, with a status representation | `200 OK` |
| `DELETE` | Accepted, not yet done | `202 Accepted` |

- For `201`, the primary new resource is the one named in `Location`, or the
  target URI if `Location` is absent (§15.3.2).
- `202` is deliberately noncommittal: the request "might or might not
  eventually be acted upon" (§15.3.3). Give the client something to poll.
- A `204` "cannot contain content or trailers" (§15.3.5). Do not send a JSON
  body with it.
- After a `PUT`, do not send an `ETag` or `Last-Modified` unless the content was
  stored without transformation and the validator describes the new
  representation (§9.3.4, MUST NOT).

### Status codes that oblige a header

These are not style. Each is a MUST or SHOULD in the RFC.

| Status | You must also send | Section |
|---|---|---|
| `401 Unauthorized` | `WWW-Authenticate` (MUST) | §15.5.2, §11.6.1 |
| `405 Method Not Allowed` | `Allow` (MUST) | §15.5.6, §10.2.1 |
| `426 Upgrade Required` | `Upgrade` (MUST) | §15.5.22 |
| `413`, if the condition is temporary | `Retry-After` (SHOULD) | §15.5.14 |
| `415`, because of a content coding | `Accept-Encoding` | §12.5.3 |
| `416`, for a byte range | `Content-Range` with the current length (SHOULD) | §15.5.17 |
| `503 Service Unavailable` | `Retry-After` (MAY) | §15.6.4 |

`Retry-After` is either an HTTP-date or a number of seconds (§10.2.3).

### Choosing among the 4xx codes

- `400`: the server "cannot or will not process the request" because of a
  perceived client error, such as malformed syntax (§15.5.1).
- `422 Unprocessable Content`: the content type is understood and the syntax is
  valid, but the instructions cannot be processed (§15.5.21). Use it for
  validation failures on well-formed JSON; keep `400` for JSON that does not
  parse.
- `403` versus `404`: an origin server that does not want to admit a forbidden
  resource exists MAY answer `404` instead (§15.5.4).
- `404` versus `410`: prefer `410 Gone` only when you know the removal is
  likely permanent; if you do not know, `404` (§15.5.11).
- `409 Conflict`: the server SHOULD include enough information for the user to
  recognise the source of the conflict (§15.5.10).
- `412 Precondition Failed`: a precondition header evaluated false (§15.5.13).
- Clients MUST understand the class of any status code and treat an unknown
  one as the `x00` of its class (§15). So a new `4xx` you invent degrades to
  `400`, not to a crash. Still prefer a registered code.

### Validators: `ETag` and `Last-Modified`

- Send an `ETag` for any representation whose changes you can detect reliably
  (SHOULD, §8.8.3). Send `Last-Modified` whenever the modification date can be
  determined consistently (SHOULD, §8.8.2), and never a date later than the
  message's own origination time (MUST NOT).
- An entity tag is a quoted opaque string, strong by default, weak with a
  case-sensitive `W/` prefix: `ETag: "xyzzy"`, `ETag: W/"xyzzy"` (§8.8.3).
- Strong means it changes whenever the representation data changes. Weak means
  it might not, and is only usable where byte equality is not needed (§8.8.1).
- Comparison (§8.8.3.2): `W/"1"` and `W/"1"` match weakly but never strongly;
  `"1"` and `"1"` match both ways.

### Conditional requests: optimistic concurrency for free

- `If-Match` uses the **strong** comparison (MUST, §13.1.1). If it is false, do
  not perform the method; answer `412`, or a `2xx` if the change turns out to
  have been applied already.
- `If-Match: *` is true when a current representation exists.
- `If-None-Match` uses the **weak** comparison (MUST, §13.1.2). False on
  `GET`/`HEAD` means `304 Not Modified`; false on anything else means `412`.
- `PUT` with `If-None-Match: *` is create-only: it fails with `412` if the
  resource already exists. Offer it for "create, but never overwrite."
- Ignore `If-Modified-Since` when `If-None-Match` is present, and
  `If-Unmodified-Since` when `If-Match` is present (MUST, §13.1.3, §13.1.4).
- Evaluate preconditions in the RFC's order (MUST, §13.2.2): `If-Match`, then
  `If-Unmodified-Since`, then `If-None-Match`, then `If-Modified-Since`, then
  `If-Range`, then perform the method.
- A `304` MUST carry the headers a `200` would have sent among `ETag`,
  `Content-Location`, `Date`, `Vary`, `Cache-Control` and `Expires` (§15.4.5).

```http
PATCH /documents/42 HTTP/1.1
If-Match: "v7"
Content-Type: application/json

HTTP/1.1 412 Precondition Failed
```

### Content negotiation

- Proactive negotiation is advisory. When nothing matches `Accept`, the server
  may send `406 Not Acceptable` or disregard the header and send a default
  (§12.1, §12.4.1). Pick one per API and document it.
- Weights are `q` values from 0 to 1, default 1, at most three decimal places
  (§12.4.2). A coding with `q=0` is not acceptable (§12.5.3).
- No `Accept-Encoding` means any coding is acceptable (§12.5.3).
- Send `Vary` on a cacheable response whose content depends on a request header
  (§12.5.5): `Vary: Accept, Accept-Encoding`.
- Always send `Content-Type` when there is content (SHOULD, §8.3). Media type
  and subtype tokens are case-insensitive (§8.3.1).
- Unsupported request media type: `415 Unsupported Media Type`, with `Accept`
  in the response if the problem was the media type (§15.5.16).

### Redirects

- `307` and `308` preserve the method; the user agent MUST NOT change it on an
  automatic redirect (§15.4.8).
- `301` and `302` let a user agent turn `POST` into `GET` "for historical
  reasons" (§15.4.2, §15.4.3). For an API, redirect writes with `307`/`308`.

### Extending HTTP

- A new status code must fall within an existing class (§16.2.2).
- Field names "ought not be prefixed with `X-`" (§16.3.2.1). Use letters,
  digits, `-` and `.`, starting with a letter.

---

## Recognisable markers

1. `ETag` on reads, `If-Match` on writes, `412` when they disagree.
2. `201 Created` with `Location` after a `POST` that creates.
3. `Allow` on every `405`, `WWW-Authenticate` on every `401`.
4. `422` for valid-syntax-invalid-meaning, `400` for unparseable input.
5. No body on `GET`, no body on `204`, no `X-` on new headers.

---

## Do not copy

These are behaviours the RFC tolerates for compatibility, not ones it
recommends.

- **`301`/`302` for API writes.** The POST-to-GET rewrite is the historical
  behaviour the RFC still permits. Use `307` or `308`.
- **`X-` prefixed headers.** The RFC says not to; the prefix becomes permanent
  the moment it ships. Name the header plainly.
- **Weak ETags for concurrency control.** `If-Match` never matches a weak tag.
  If writes depend on it, emit strong tags.
- **`200` with an error body.** Every class of status code exists so a client
  can branch without reading the body. Do not make it read the body.
- **Old RFC numbers.** RFC 9110 obsoletes RFCs 7230, 7231, 7232, 7233 and 7235
  among others. Cite 9110 for semantics.

Caching is covered in [RFC 9111](../rfc9111/API.md); `428 Precondition
Required` and `429 Too Many Requests` in [RFC 6585](../rfc6585/API.md).

---

## Sources

[RFC 9110, HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html), June
2022, Standards Track (STD 97). Read 2026-12-29: §8.3–8.8 (content and
validators), §9 (methods), §10 (context fields), §11.4–11.6 (authentication),
§12 (negotiation), §13 (conditional requests), §14 (ranges), §15 (status codes),
§16 (extending). Section numbers above are to that document.

Not verified: the exact list of `304` fields was read as summarised rather than
verbatim; the reason phrases RFC 9110 gives `413` and `416` were not
confirmed, so the table names only the codes; Section 17 (security considerations) was read by heading only;
partial `PUT` with `Content-Range` (§14.5) is left out because the rule was not
read in full.
