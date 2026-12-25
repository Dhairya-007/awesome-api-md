# API.md — Google AIP style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that follow Google's API Improvement
> Proposals: resource-oriented, machine-generated, consistent to a fault.
>
> **Pick this style when** you have many services that must look like one
> product, when you generate clients from a schema, or when gRPC and REST have
> to be two faces of the same API.
>
> **Do not pick it when** you have one small service and no code generation.
> The ceremony here pays for itself across fifty APIs, not across one.

## Identity in one line

Every API is resources plus five standard methods; every resource has a `name`
that *is* its path; anything that is not one of the five needs a justification.

---

## Rules

### Resources before endpoints

- Model the API as **resources (nouns)** and relationships, never as actions.
- Five standard methods cover nearly everything: **Get, List, Create, Update,
  Delete**.
- A resource **must** support Get. It **must** support List too, unless it is a
  singleton.
- Anything that is not one of the five is a *custom method*: `POST` with a verb
  after a colon, `POST /v1/publishers/123/books/456:archive`. Prefer a standard
  method; reach for a custom one only when no standard method fits.
- The protocol is stateless. Each request stands alone, and the client owns all
  application state.

### Resource names

This is the idea the rest of the style hangs off, and the one worth adopting
even if you take nothing else.

- A resource name is a URI path **without** the leading slash, alternating
  collection and identifier:

  ```
  publishers/123/books/les-miserables
  users/vhugo1802
  ```

- Every resource **exposes a `name` field holding that string**. No `id`, no
  `self` link, no `{type, id}` tuple. One field, type `string`, called `name` —
  and `name` is never used for anything else. "What is this thing" and "where
  do I find it" become the same question.
- Collection identifiers are plural `camelCase`, matching `/[a-z][a-zA-Z0-9]*/`.
- Resource identifiers should be lowercase and DNS-label shaped:
  `^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$`. No uppercase.
- The full name adds the service: `//library.example.com/publishers/123/books/456`
  — no scheme, no version. The request URL is a separate thing that *contains*
  the name: `https://library.example.com/v1/publishers/123/books/456`.
- Aliases like `users/me` are allowed in a request, but **every response must
  echo the canonical name**, never the alias.
- The field naming the parent on List and Create is `parent`. The field naming
  the target on Get, Update and Delete is `name`.

### The five methods

| Method | HTTP | Request | Response |
|---|---|---|---|
| Get | `GET /v1/{name=publishers/*/books/*}` | `name` | the resource |
| List | `GET /v1/{parent=publishers/*}/books` | `parent`, paging | `books[]`, `next_page_token` |
| Create | `POST /v1/{parent=publishers/*}/books` | `parent`, the resource | the resource |
| Update | `PATCH /v1/{book.name=publishers/*/books/*}` | the resource, `update_mask` | the resource |
| Delete | `DELETE /v1/{name=publishers/*/books/*}` | `name` | empty |

- **There is no `GetBookResponse`.** Get returns the resource itself. Wrapping a
  single resource in a response message buys nothing and costs every caller an
  extra field access.
- A successful Delete followed by a Get **must** return `NOT_FOUND`, or the
  resource with a deleted state if you soft-delete.

### List and pagination

- Request: `page_size` (int32) and `page_token` (string).
- Response: the plural resource field, then `next_page_token`.
- **`next_page_token` empty means end of collection.** That is the *only* way
  to say "no more results" — not an empty array, not a total count, not a
  `has_more` flag.
- `page_size` is a **maximum, not a quota**. The server may return fewer,
  including zero, and still have more pages. Clients must loop on the token,
  never on the result count.
- Unspecified or `0` picks a server default and **must not** error. Negative is
  `INVALID_ARGUMENT`. Clamp above your maximum rather than failing (AIP's
  example: default 50, maximum 1000, coerce above it).
- Page tokens are **opaque and URL-safe**, and must not be parseable by the
  user. Base64 of a plain offset is not obfuscation. A token carries no
  authority — it must never serve as a capability.
- Tokens may expire; three days is the rule of thumb, and you need not document
  it.
- Other parameters must match the call that issued the token.
- Optional extras: `order_by` (comma-separated, `" desc"` suffix, dots for
  subfields: `"foo desc, bar"`), `filter`, and `show_deleted` where soft delete
  exists. Add `order_by` only when there is an established need.
- Design pagination in from the first version. Retrofitting it is a breaking
  change.

### Update

- `PATCH` only. **Google APIs do not support `PUT`**, and the AIPs call it
  strongly discouraged.
- `update_mask` is a `google.protobuf.FieldMask`, optional, and its paths name
  fields *of the resource*, not of the request.
- An **omitted** mask means "every field that is populated." An **empty** mask
  (`paths: []`) should be a no-op that returns the resource unchanged.
- A `*` wildcard means full replacement — the `PUT` equivalent. It is an
  API-level convention that standard protobuf helpers do not implement, and the
  AIPs themselves say naming the fields explicitly is safer.
- Output-only state fields must not be writable through Update.
- `etag` on the resource, compared on write; a mismatch **must** fail
  `ABORTED` (HTTP 409).
- `allow_missing: true` turns Update into upsert, and on create every field
  applies regardless of the mask. Without it, a missing resource is `NOT_FOUND`.

### Delete

- Succeeds **if and only if** the resource was there and is now gone. Otherwise
  `NOT_FOUND`.
- `force: true` for cascading delete. Without it, a resource with children is
  `FAILED_PRECONDITION`.
- `allow_missing: true` makes a delete of something absent succeed and do
  nothing; `etag` is ignored in that case.
- **Check permission before existence.** Return `PERMISSION_DENIED` whether or
  not the resource exists, so the error does not disclose what is there. (Note
  this is the opposite trade-off to GitHub's "404 for private" — Google tells
  you that you lack permission; GitHub pretends nothing is there. Pick one
  deliberately.)

### Errors

- One canonical error model, built on `google.rpc.Status`: `code`, `message`,
  `details`.
- `code` is the **numeric value** of a `google.rpc.Code` enum member — `5` for
  `NOT_FOUND`. Over JSON, `error.code` is the HTTP status and `error.status` is
  the enum name:

  ```jsonc
  {
    "error": {
      "code": 429,
      "status": "RESOURCE_EXHAUSTED",
      "message": "Quota exceeded for books.create.",
      "details": [
        {
          "@type": "type.googleapis.com/google.rpc.ErrorInfo",
          "reason": "RATE_LIMIT_EXCEEDED",
          "domain": "library.example.com",
          "metadata": { "quota_limit": "100" }
        }
      ]
    }
  }
  ```

- **Every error must carry an `ErrorInfo` in `details`.** Its `reason` matches
  `[A-Z][A-Z0-9_]+[A-Z0-9]`, 63 characters or fewer; its `domain` is globally
  unique, conventionally your service hostname; its `metadata` keys are
  lowercase, 64 characters or fewer.
- Each `details` type appears **at most once**.
- Other standard detail types: `BadRequest` for field violations,
  `PreconditionFailure`, `LocalizedMessage` (requires `locale` as BCP 47 plus
  `message`), and `Help` with `links` of `description` and absolute `url`.
- Verified mappings from the AIPs: `NOT_FOUND` → 404, `PERMISSION_DENIED` →
  403, `ABORTED` → 409, `FAILED_PRECONDITION` → 400, `RESOURCE_EXHAUSTED` → 429.
- **Do not support partial errors.** An operation succeeded or it did not. A
  200 carrying a list of things that went wrong is a contract no client handles
  correctly.

---

## Recognisable markers

1. A `name` field that is the resource's path, and no `id` field anywhere.
2. `parent` on List and Create.
3. `page_size` / `page_token` / `next_page_token`, with empty-token as the only
   end-of-collection signal.
4. `PATCH` with an `update_mask`, and no `PUT` at all.
5. An error carrying `status` as an enum name plus a typed `ErrorInfo`.

---

## Do not copy

- **`code` as the numeric enum value in gRPC and the HTTP status in JSON.** The
  same field name meaning two different numbers depending on transport is a
  genuine trap. If you are REST-only, carry the enum name and drop the number.
- **Custom methods with a colon.** `POST /v1/books/456:archive` is legal, works,
  and confuses every proxy, log parser and OpenAPI tool that has ever met it.
  REST-only APIs are usually better served by a subresource
  (`POST /v1/books/456/archive`).
- **`*` wildcard field masks.** The AIPs discourage them and standard libraries
  do not implement them. Name the fields.
- **Soft delete everywhere.** It is right for billing-relevant resources and it
  silently doubles the state space of everything else. Default to hard delete
  and justify each exception.
- **The full ceremony on a small API.** Request messages per method, field
  masks, typed error details and opaque tokens are worth it when a generator
  consumes them. Hand-written against three endpoints, they are cost without
  benefit.

---

## Sources

Google API Improvement Proposals, read 2026-12-25:
[AIP-121 resource-oriented design](https://google.aip.dev/121) ·
[AIP-122 resource names](https://google.aip.dev/122) ·
[AIP-131 Get](https://google.aip.dev/131) ·
[AIP-132 List](https://google.aip.dev/132) ·
[AIP-134 Update](https://google.aip.dev/134) ·
[AIP-135 Delete](https://google.aip.dev/135) ·
[AIP-158 pagination](https://google.aip.dev/158) ·
[AIP-193 errors](https://google.aip.dev/193)

Not covered, and referenced only: AIP-133 (Create), AIP-160 (filter syntax),
AIP-164 (soft delete), and the `code.proto` / `error_details.proto` definitions.
The full `google.rpc.Code` to HTTP table is not in the AIPs above; the five
mappings listed are the ones those pages state.
