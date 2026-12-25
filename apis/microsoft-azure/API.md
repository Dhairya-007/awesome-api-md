# API.md — Microsoft Azure style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will model slow work as a polled status monitor and make
> every method idempotent, including `POST`.
>
> **Pick this style when** operations routinely take longer than a request
> should, and clients need a uniform way to start one, poll it, and survive a
> retry. It is the most complete long-running-operation pattern in this repo.
>
> **Do not pick it when** your writes finish inside the request. The LRO
> machinery is a whole second resource per operation.

## Identity in one line

`202` plus a status monitor you poll, `api-version` required on every call,
`camelCase` bodies, and idempotency mandated for every method including `POST`.

---

## Rules

### Long-running operations

The part worth the file.

- **Decide by latency, not by feel:** implement an operation as an LRO "if the
  99th percentile response time is greater than 1 second." A threshold makes
  this a measurement rather than an argument.
- The initiating request returns **`202 Accepted`**, and should return no other
  `2xx`. One status means "started, not done", unambiguously.
- The response carries an **`operation-location`** header: an absolute URL of
  the status monitor.
- The monitor is a real resource. `GET` it and get `200` with a body carrying
  `id`, `kind`, a `status`, plus `error` when failed and `result` when a
  succeeded action produced one.
- **`status` is a closed set:** `NotStarted`, `Running`, `Succeeded`, `Failed`,
  `Canceled`. A client branches on five values, not on prose.
- Include **`retry-after`** in seconds while incomplete, so the client does not
  choose a polling interval badly.
- **Keep the monitor for a published period after completion** — at least 24
  hours. A client that crashed mid-operation can still find out what happened.
  An operation whose outcome evaporates is an operation you cannot reconcile.
- **`409 Conflict`** if an operation id matches an existing one, unless it is a
  genuine retry.
- **Do not implement `PATCH` as an LRO.** A slow update is modelled as an LRO
  `POST` action instead, so `PATCH` keeps its synchronous meaning everywhere.

The shape to take away: slow work gets its own addressable resource with a
closed status enum and a retention guarantee. Not a job id you hope someone
remembers.

### Everything is idempotent, including POST

- "all service operations (including POST) **must** be idempotent."
- For `POST` creates, support repeatable requests via
  **`Repeatability-Request-ID`** and **`Repeatability-First-Sent`**, with a
  replay window of at least five minutes, and a `Repeatability-Result` in the
  response.
- Valid repeatability headers on an operation that does not support them return
  `501 Not Implemented` — rather than ignoring them, which would let a client
  believe it had a guarantee it did not.
- This is the same problem [Stripe solves with
  `Idempotency-Key`](../stripe/API.md#idempotency). The difference is scope:
  Stripe makes replay safe; Azure makes it a requirement of every method.

### Versioning

- **A required `api-version` query parameter on every operation.** Not optional,
  not defaulted.
- `YYYY-MM-DD`, with a `-preview` suffix for previews. A later date for each new
  preview, a different date when a preview becomes GA, and no feature kept in
  preview for more than a year.
- Missing it is `400` with code `MissingApiVersionParameter`; unsupported is
  `400` with `UnsupportedApiVersionValue` and a message listing what is
  supported.
- "DO NOT introduce any breaking changes into the service."
- Required fields may only be introduced in v1 — adding one later is a breaking
  change.

Making the version *required* is the interesting choice. Every other style here
defaults it, and a default means a client can be silently moved. The cost is
that no request is ever casually copy-pasteable.

### Errors

Two layers, and a header that mirrors the body:

```jsonc
{
  "error": {
    "code": "InvalidPasswordFormat",
    "message": "The password does not meet policy.",
    "target": "password",
    "details": [ /* ErrorDetail[] */ ],
    "innererror": { "code": "PasswordTooShort", "minLength": 6 }
  }
}
```

- **`x-ms-error-code` response header**, carrying the same string as the body's
  top-level `code`. They must be identical. A proxy, a log pipeline or a metric
  can read the header without parsing the body — the thing an envelope-only
  design cannot offer.
- `code` and `message` are required; `target`, `details` and `innererror` are
  optional.
- **`innererror` nests, recursively**, letting you give a general category and a
  specific cause. `InvalidPasswordFormat` outside, `PasswordTooShort` inside.
  Same idea as [Cloudflare's `error_chain`](../cloudflare/API.md#error-codes).
- **Top-level codes are the contract**: document them, and do not add new ones
  without bumping the version. Everything else in the object may change.
- `x-ms-request-id` on responses, opaque, logged — so a support conversation
  starts with an identifier.
- "DO NOT fail a request that contains an unrecognized header."

### Collections and paging

- A list returns an object with the items under **`value`**.
- Paging is a **`nextLink`** holding an absolute URL that includes every
  required parameter, `api-version` among them.
- **Omit `nextLink` entirely on the last page** — never `null`. One way to end.
- "YOU SHOULD NOT return a `count` of all objects in the collection."
- Items may be skipped or duplicated across pages unless a snapshot is used; say
  so rather than implying consistency.
- `skip` (min 0), `top` (min 1), `maxpagesize` (the service may return fewer).
- Applied in order: filter, orderby, skip, top, maxpagesize, then select and
  expand. Publishing the order matters — `$top` before or after `$filter` are
  different queries.
- **Return an error for any parameter you do not support.**

### Query options without the `$`

- `filter`, `orderby`, `select`, `expand`, `skip`, `top`, `maxpagesize`.
- **"DO NOT prefix any of these query parameter names with `$`."** The OData
  convention is explicitly dropped, which is notable given Microsoft invented
  OData. Names are case-sensitive.
- `orderby` ascending by default; NULL sorts below non-NULL; an unsupported
  sort field is an error.
- Filter and sort order must be identical across every page of one walk.

### Writes and concurrency

- **`PATCH` with JSON Merge Patch (RFC 7396)**, `Content-Type:
  application/merge-patch+json`. A `null` deletes the field; if it cannot be
  deleted, `400`.
- `PATCH` and `PUT` that create return `201`; `PATCH` on an existing resource
  returns `200`; a `PATCH` whose create-only field mismatches returns `409`.
- **`DELETE` returns `204` even when the resource does not exist** — explicitly
  "do not return `404-Not Found`". Delete is idempotent, so calling it twice is
  not an error. A defensible break from most of this repo.
- Honour `If-Match`, `If-None-Match`, `If-Modified-Since` and
  `If-Unmodified-Since`, and return `ETag` and `Last-Modified`.
- Prefer an ETag that hashes the representation over a version number. A stale
  `If-Match` on a write is `412`; a matching `If-None-Match` on a `GET` is
  `304`.
- `403` for forbidden, unless that would leak existence, then `404` — the same
  trade-off [GitHub](../github/API.md#errors) and
  [Google](../google-aip/API.md#delete) resolve in opposite directions.

### Naming

- **`camelCase` for JSON fields.** "Do not upper-case acronyms; use camel case",
  so `etag`, not `eTag`.
- `camelCase` for query parameters too.
- **`kebab-case` for headers**, compared case-insensitively.
- `kebab-case` (preferred) or `camelCase` for path segments — but if a segment
  names a JSON field, match the field's casing.
- Path segments are **case-sensitive**, and a mismatch must `404`.
- Collection names are unabbreviated and plural. URLs over 2083 characters get
  `414`.
- **"DO NOT use `x-` prefix for custom headers"** per RFC 6648 — except where
  one already shipped. Which is why `x-ms-error-code` exists and would not be
  chosen today.

---

## Recognisable markers

1. `202` plus an `operation-location` header pointing at a status monitor.
2. A required `api-version=YYYY-MM-DD` on every single call.
3. `x-ms-error-code` duplicating the body's `code`.
4. `value` for list items and `nextLink` omitted on the last page.
5. `Repeatability-Request-ID` making `POST` replay-safe.

---

## Do not copy

- **`x-ms-` prefixed headers.** The guidelines themselves forbid new `x-`
  prefixes per RFC 6648, and then carry two. Copy the *idea* of an error code in
  a header; do not copy the prefix.
- **Four casing conventions.** `camelCase` bodies, `camelCase` query
  parameters, `kebab-case` headers, and path segments either way unless they
  name a field. [Zalando](../zalando/API.md#naming) also uses several but
  assigns one per namespace with no "unless". The conditional rule is the
  problem.
- **Case-sensitive path segments that `404`.** Technically correct, and a
  support burden for no benefit.
- **`DELETE` returning `204` for a resource that never existed.** Idempotent,
  yes — and it means a client with a typo'd id gets silence. Most of this repo
  returns `404`, and both positions are defensible; pick one knowingly.
- **A required version parameter, unless you will enforce it forever.** Its
  value is that nothing is implicit. Add a default later and you have the worst
  of both: clients that send it and clients that do not.
- **The LRO pattern on fast operations.** A status monitor for work that takes
  80 ms is two round trips to learn what one would have told you.

---

## Sources

[Microsoft Azure REST API Guidelines](https://github.com/microsoft/api-guidelines/blob/vNext/azure/Guidelines.md),
read 2026-12-25. The repository's
[general guidelines page](https://github.com/microsoft/api-guidelines/blob/vNext/Guidelines.md)
is now a pointer: the content moved to the Azure document for data-plane
services and to a separate Graph document. This file follows the Azure
data-plane guidelines. Prescriptive labels (DO / YOU SHOULD / YOU MAY / YOU
SHOULD NOT / DO NOT) are theirs.

Read verbatim: the error model including `x-ms-error-code`, all naming and
casing rules, `PATCH` with merge-patch, the status-code table, preconditions
and optimistic concurrency, and the idempotency requirement.

**Weaker provenance, flagged rather than dropped:** the long-running-operation
section, the collections and paging rules, the query options and the versioning
rules all came from a summary of a part of the document too long to read in
full. The exact header casing of `operation-location`, whether the operation id
travels in an `Operation-Id` request header, and whether `nextLink` is formally
opaque are all unconfirmed. Treat the LRO details as the least certain part of
this page and check the source if the exact strings matter.

Not found: a stated rationale for query-parameter versioning over path
versioning, and any mention of `@odata.nextLink` — the document uses a plain
`nextLink`.
