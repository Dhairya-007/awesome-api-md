# API.md — OData v4.01

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a queryable data API on the OASIS OData
> standard: entity sets with key predicates, a fixed query language in
> `$`-prefixed parameters, and a machine-readable `$metadata` document.
>
> **Pick this style when** clients are tools rather than hand-written code —
> spreadsheets, BI tools, low-code platforms, generic grids — and need to
> filter, sort, project and expand any entity set without you writing an
> endpoint per question. It is an OASIS standard with client libraries in
> most stacks.
>
> **Do not pick it when** you want to expose a small set of business
> operations and nothing else. OData's value is generic querying; if you
> forbid most of it, you pay the complexity without the benefit.
>
> **Different from `apis/microsoft-azure`**, which covers Microsoft's REST
> guidelines. This file is the standard itself.

## Identity in one line

`GET /service/Products?$filter=Price lt 10.00&$select=Name&$expand=Category`,
answered with `@context`, `value`, `@count` and an opaque `@nextLink`.

---

## Rules

### Addressing

- A service has a root URL, a **service document** at the root, and a
  **metadata document** at `$metadata` describing every entity type, set,
  property and operation.
- Address an entity by entity set plus key predicate:
  `/service/Products(1)`. For a single-part key the canonical form is the bare
  value, not `Products(ID=1)` (Part 2 §4.3.1).
- Multi-part keys list every key property in metadata order:
  `OrderItems(OrderID=1,ItemNo=2)`.
- Navigate relationships by path: `/service/Products(1)/Category`. A missing
  navigation property is `404`.
- The canonical URL of a non-contained entity is **one** segment under the
  root — `Products(1)`, not `Categories(1)/Products(1)`.

### System query options

| Option | Applies to | Meaning |
|---|---|---|
| `$filter` | collections | Boolean expression: `Price lt 10.00` |
| `$select` | any | Properties to return: `$select=Rating,ReleaseDate` |
| `$expand` | any | Inline related entities, with nested options: `$expand=Category($select=Name)` |
| `$orderby` | collections | `ReleaseDate asc,Rating desc` |
| `$top` / `$skip` | collections | Client-driven paging; `$skip` applies before `$top` |
| `$count` | collections | `true` to include the total; anything but `true`/`false` is `400` |
| `$search` | collections | Free-text search |
| `$compute` | any | Computed properties |
| `$format` | not `$count`/`$batch` | Response format |

- 4.01 services MUST accept option names case-insensitively, with or without
  `$`. Clients that must also work with 4.0 services send lowercase with `$`.
- An option you do not support MUST be **rejected**, never silently ignored.
- The same option MUST NOT appear twice.
- With `$top` or `$skip` and no unique `$orderby`, you MUST still impose a
  stable order.
- `$count=true` counts across all pages, honouring only `$filter` and
  `$search`.

### Expressions

- Comparison: `eq`, `ne`, `gt`, `ge`, `lt`, `le`. Logical: `and`, `or`,
  `not`. Also `has` (enum flags) and `in` (list membership).
- String functions such as `contains(CompanyName,'Alfreds')`,
  `startswith(...)`, `endswith(Name,'ilk')`.
- Navigation and counts inside expressions:
  `$filter=Products/$count gt 0`, `$orderby=Products/$count`.
- String literals use single quotes.

### Response shape (JSON format)

```jsonc
{
  "@context": "http://host/service/$metadata#Products",
  "@count": 37,
  "value": [ { "ID": 1, "Name": "Milk", "Price": 2.5 } ],
  "@nextLink": "...?$skiptoken=342r89"
}
```

- Collections are under `value`.
- `@context` points into `$metadata`; when present it MUST be the first
  property of the response.
- Control information names start with `@`. In payloads with
  `OData-Version: 4.0` they carry the `odata.` infix — `@odata.context`,
  `@odata.nextLink`, `@odata.count`; without that header (4.01) the infix
  SHOULD be omitted.
- Other control information: `@id`, `@etag`, `@type`, `@editLink`,
  `@deltaLink`.
- Receivers MUST NOT fail on unknown annotations or control information.
- Choose verbosity with the `metadata` format parameter: `minimal` (computable
  control information removed), `full`, or `none`.

### Server-driven paging

- A partial response MUST include a next link; the last page MUST NOT.
- Clients MUST treat the next link as **opaque** and MUST NOT append query
  options to it. Build it with `$skiptoken`, which clients MUST NOT construct
  themselves.
- Honour `Prefer: maxpagesize=50` (`odata.maxpagesize` in 4.0) when you can,
  per collection, including expanded ones. Report what you applied with
  `Preference-Applied`.

### Versioning

- Every response MUST carry `OData-Version` (`4.0` or `4.01`).
- Clients SHOULD send `OData-Version` on requests and MAY send
  `OData-MaxVersion`. Without it, assume the lower of `OData-MaxVersion` and
  the highest version you support.
- Protocol version is separate from your data model; evolve your model in
  `$metadata`.

### Writes

- Create: `POST` the entity to its collection.
- Update: support `PATCH` as the preferred method; properties sent replace
  those values and the rest stay. `PUT` replaces the whole entity and
  missing properties reset to defaults — the spec warns of data loss.
- `Prefer: return=minimal` → `204 No Content`; `Prefer:
  return=representation` → the updated entity. Not meaningful on `GET` or
  `DELETE`.

### Concurrency

- Send `ETag` on entities (and `@etag` in payloads).
- If a resource requires optimistic concurrency and the write has no
  `If-Match`, respond **`428 Precondition Required`** with no observable change.
- A mismatched `If-Match` is `412 Precondition Failed`, again with no change.
- `If-Match: *` lets a client opt out; you MAY reject it.

### Errors

```json
{
  "error": {
    "code": "err123",
    "message": "Unsupported functionality",
    "target": "query",
    "details": [
      { "code": "forty-two", "target": "$search", "message": "$search query option not supported" }
    ],
    "innererror": { "trace": [], "context": {} }
  }
}
```

- One top-level `error` object. `code` (service-defined, language-
  independent) and `message` are REQUIRED; `target`, `details`, `innererror`
  are optional.
- Every `details` entry needs `code` and `message`.
- Set `Content-Language` to the language of `message`.
- `innererror` is service-defined debugging data. Strip it in production.
- If an error occurs after a `200` has been sent, leave the payload
  **malformed** — stop writing so the client cannot mistake it for success.

---

## Recognisable markers

1. `$filter`, `$select`, `$expand`, `$orderby`, `$top`, `$skip`, `$count` on
   every collection.
2. Key-in-parentheses URLs: `/Products(1)`.
3. `@odata.context` / `@context` first, results in `value`.
4. `@odata.nextLink` with an opaque `$skiptoken`.
5. `OData-Version` on every response and a `$metadata` document.

---

## Do not copy

- **`$top`/`$skip` as your paging contract.** Offset paging drifts when data
  changes and gets slower with depth. Use server-driven paging with
  `$skiptoken`, and treat `$skip` as a convenience.
- **`PUT` for updates.** The spec itself prefers `PATCH` and warns that `PUT`
  can lose data.
- **The 4.0 `@odata.` infix in new payloads**, unless you must serve 4.0
  clients. 4.01 drops it.
- **Unbounded `$expand` and `$filter`.** The standard lets clients ask for
  anything; your database will not survive it. Declare restrictions through
  the Capabilities vocabulary and reject the rest.
- **`innererror` with stack traces in production.** The spec warns about
  information disclosure.
- **The XML (Atom/CSDL XML) formats** for new services. JSON format and CSDL
  JSON are the current path.

---

## Sources

Read 2026-12-29, OASIS Standard, 23 April 2020:

- [OData Version 4.01 Part 1: Protocol](https://docs.oasis-open.org/odata/odata/v4.01/odata-v4.01-part1-protocol.html)
  — §8.1.5 (`OData-Version`), §8.2.4 (`If-Match`, `428`, `412`), §8.2.8.5
  (`maxpagesize`), §8.2.8.7 (`return=minimal`), §11.2.6.3–§11.2.6.7 (`$top`,
  `$skip`, `$count`, server-driven paging), §11.4.2–§11.4.3 (create, update).
- [OData Version 4.01 Part 2: URL Conventions](https://docs.oasis-open.org/odata/odata/v4.01/odata-v4.01-part2-url-conventions.html)
  — §4.3.1 (canonical URL), §5.1 (system query options), §5.1.1.1 (logical
  operators), §5.1.2–§5.1.9.
- [OData JSON Format Version 4.01](https://docs.oasis-open.org/odata/odata-json-format/v4.01/odata-json-format-v4.01.html)
  — §3.1 (`metadata=minimal`), §4.5 (control information), §21.1–§21.2
  (error response, in-stream error).

Not verified:

- `$batch`, delta links, actions/functions, and CSDL were not read in detail
  and are not covered.
- The Capabilities vocabulary (for declaring query restrictions) was not read.
