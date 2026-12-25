# API.md — JSON:API

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will implement a specified media type rather than a house
> style, so generic clients and server libraries already understand your API.
>
> **Pick this style when** your data is a graph the client must traverse —
> articles with authors with comments — and you would rather solve
> over-fetching and under-fetching with a standard than with bespoke `expand`
> parameters.
>
> **Do not pick it when** your resources are flat and independent. The document
> structure is a real tax, and it buys nothing if nothing is related to
> anything.

## Identity in one line

`application/vnd.api+json`, every resource identified by `type` and `id`,
relationships separate from attributes, and related resources hoisted into one
shared `included` array.

---

## Rules

### The media type is load-bearing

- Everything is `application/vnd.api+json`.
- The media type **MUST NOT** carry parameters other than `ext` and `profile`.
- A request whose `Content-Type` has any other parameter gets **`415
  Unsupported Media Type`**. An `Accept` header where *every* acceptable
  instance is modified by other parameters gets **`406 Not Acceptable`**.
- Send `Vary: Accept` if you support `ext` or `profile`.
- Unrecognised `profile`s **MUST** be ignored rather than rejected, which is
  how a profile stays optional.

### Document structure

- The root **MUST** be an object containing at least one of `data`, `errors` or
  `meta`.
- **`data` and `errors` MUST NOT coexist.** The response is a result or a
  failure, never a partial bag of both — the same conclusion
  [Google's AIPs](../google-aip/API.md#errors) reach by banning partial errors.
- `jsonapi`, `links` and `included` are optional. **`included` MUST NOT appear
  without a top-level `data`.**
- Primary data is a resource object, a resource identifier object, or `null`
  for one; an array (possibly `[]`) for a collection. A logical collection
  **MUST** be an array even when it holds one item.
- Implementations **MUST ignore** members they do not recognise, which is what
  makes the format extensible.

### Resource objects

```jsonc
{
  "data": {
    "type": "articles",
    "id": "1",
    "attributes": { "title": "Rails is Omakase" },
    "relationships": {
      "author": {
        "links": { "self": "/articles/1/relationships/author",
                   "related": "/articles/1/author" },
        "data": { "type": "people", "id": "9" }
      }
    },
    "links": { "self": "/articles/1" }
  }
}
```

- **`type` and `id` are required**, and both **MUST be strings** — `"1"`, not
  `1`. The pair must identify exactly one resource.
- A client creating a resource may omit `id` and **MAY** supply a `lid`
  (local id) instead, so a single request can reference something it is also
  creating.
- The spec is **deliberately neutral on plural versus singular `type`** — "the
  value of `type` can be either plural or singular." Pick one and never mix.
- `attributes`, `relationships`, `links` and `meta` are optional, and
  **attribute and relationship names share one namespace with `type` and
  `id`** — so you cannot have an attribute called `id`.
- A resource's `links.self` **MUST** answer a `GET` with that resource as
  primary data. A link that does not resolve is a bug, not decoration.

### Relationships are not attributes

This separation is the point of the format.

- A relationship object **MUST** contain at least one of `links`, `data` or
  `meta`.
- `links` holds `self` (manipulates the *linkage*) and/or `related` (fetches
  the *related resource*). Two different URLs for two different jobs.
- The `related` link **MUST NOT change** when the relationship's contents
  change, so a client can cache it.
- Linkage is `null` (empty to-one), `[]` (empty to-many), one resource
  identifier object, or an array of them.
- Pagination links on a to-many relationship **MUST paginate the linkage, not
  the related resources.**
- The payoff: a client can learn *that* an article has an author, and who, and
  fetch them, without the server guessing which of those three it wanted.

### Compound documents

- Related resources go in a single top-level `included` array, not nested
  inside their parents.
- **Full linkage is required:** every included resource **MUST** be reachable
  by a chain of relationships from the primary data.
- **A compound document MUST NOT contain two resource objects with the same
  `type` and `id`.** Fetch fifty articles by one author and that author appears
  once. This is the format's best idea — it makes the response a normalised
  graph instead of a tree with the same object copied fifty times.

### Sparse fieldsets and inclusion

- `fields[TYPE]=a,b` restricts a type's fields; an **empty value means no
  fields**. A restricted endpoint **MUST NOT** return extra fields for that
  type. For an unlisted type the server **MAY** return all, some or none.
- `include=comments.author,ratings` — comma-separated, dot-separated paths.
- **An endpoint that does not support `include` MUST return `400 Bad
  Request`**, and so must an unrecognised path. Silently ignoring it is
  forbidden, which means a client can rely on the answer.
- When supported, the response **MUST** be a compound document with an
  `included` key — even if the array is empty — and the server **MUST NOT**
  include anything unrequested.
- Together these solve over- and under-fetching in one round trip, which is
  what [Stripe does with `expand`](../stripe/API.md#expansion) and GraphQL does
  with a query language.

### Pagination, sorting, filtering

- The spec **is agnostic about pagination strategy** — cursor, offset or
  page-number are all fine. What it standardises is the *shape*.
- `links` members `first`, `last`, `prev`, `next`. An unavailable link **MUST**
  be omitted or `null` — never an empty string, never a link to nowhere.
- The `page` family is reserved: `page[number]`, `page[size]`, `page[cursor]`.
  So a client recognises paging parameters without reading your docs, whatever
  strategy sits behind them.
- `sort=-created,title` — comma-separated, `-` for descending. **An unsupported
  sort MUST return `400`.**
- The `filter` family is reserved, with no semantics specified.

### Errors

- Errors are an array under a top-level `errors` member.
- An error object members: `id` (this occurrence), `links` (with `about`),
  `status`, `code`, `title`, `detail`, `source`, `meta`.
- **`status` is a string**, not a number — the same choice
  [GitHub made](../github/API.md#errors).
- `code` is an application-specific string; `title` should not change between
  occurrences; `detail` is occurrence-specific. The same
  type/title/detail division as [RFC 9457](../rfc9457/API.md).
- **`source` is the part worth copying.** It locates the fault precisely:
  `pointer` (a JSON Pointer into the request document, which **MUST** point at
  something that exists), `parameter` (a query parameter name), or `header`.
  A form can highlight the exact field without parsing prose.
- A server **MAY** stop at the first error. If it reports several, the HTTP
  status **SHOULD** be the most generally applicable one.

### Write semantics

- A request **MUST completely succeed or fail**, in a single transaction.
- `POST` creating with a server-assigned id: **`201 Created`** with the
  resource as primary data, and a `Location` header. If `links.self` and
  `Location` are both present they **MUST match**.
- Created with no further changes: `201` with no primary data, **or** `204 No
  Content`.
- **`403 Forbidden`** for a client-generated id the server does not support.
- **`409 Conflict`** for a `POST` with an id that already exists, or a `type`
  that is wrong for the endpoint.
- `PATCH` **MUST** carry `type` and `id`, and **MUST NOT interpret a missing
  attribute as `null`** — absent means "leave it alone". The rule that makes
  `PATCH` safe.
- `DELETE` success: `200` with a document carrying no primary data, or `204`.
- To-many relationships are updated through the relationship URL: `PATCH`
  replaces, `POST` adds (duplicates ignored), `DELETE` removes.
- `202 Accepted` **MUST** be used for work accepted but not finished.

---

## Recognisable markers

1. `application/vnd.api+json`, and `415` for a stray media type parameter.
2. `type` + `id` as strings on every resource, attributes separated from
   relationships.
3. A single `included` array with no duplicates and full linkage.
4. `fields[articles]=title,body` and `include=author.comments`.
5. `errors[].source.pointer` naming the exact offending field.

---

## Do not copy

- **The whole format, for a flat API.** If nothing relates to anything, you
  have paid for `type`/`id`/`attributes`/`relationships` and received a deeper
  JSON tree. The structure earns its keep on a graph.
- **`400` for every unsupported query parameter.** Strictly correct and
  genuinely hostile to evolution: a client adding an experimental parameter
  gets a hard failure. Zalando reaches the
  [same conclusion deliberately](../zalando/API.md#compatibility-and-where-they-break-with-postel),
  so if you want it, want it on purpose.
- **Letting `type` be either plural or singular.** The spec's neutrality here
  is a standard declining to standardise the thing people most want decided.
  Choose plural, write it down, and never revisit it.
- **Hand-rolling it.** The format has enough MUSTs — full linkage, no
  duplicates, pointer validity, media type negotiation — that a from-scratch
  implementation will be subtly non-conformant. Use a library; that is the
  reason to adopt a standard.
- **`meta` as an escape hatch.** Every object may carry one, so it becomes
  where unspecified things go. Anything a client must understand belongs in a
  specified member.

---

## Sources

[JSON:API v1.1 specification](https://jsonapi.org/format/), read 2026-12-25.
Normative language (MUST / SHOULD / MAY) is the spec's own.

Read verbatim and quoted above: media type negotiation and the `415` / `406`
rules, the top-level document structure, resource object requirements, `lid`,
relationships and linkage, compound documents and full linkage, sparse
fieldsets, `include`, pagination links and the reserved `page` family, sorting,
and the CRUD status codes.

**Weaker provenance, flagged rather than dropped:** the error object's member
list and the guidance on reporting multiple errors came from a summary of a
later section, not the verbatim text — as did the query-parameter-family naming
rules. The error members match the spec's published shape, but check the source
before relying on the exact wording.

Not covered: the atomic operations extension, which lives on a separate page
and was not fetched.
