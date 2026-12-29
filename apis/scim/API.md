# API.md — SCIM 2.0 (RFC 7643 + RFC 7644)

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design user and group provisioning endpoints that an
> identity provider can drive without a custom connector.
>
> **Pick this when** enterprise customers need to create, update and
> deprovision users and groups in your product from their identity provider,
> and you would rather implement one standard than one integration per IdP.
>
> **Do not pick it when** the resources are not identities. SCIM's filter
> language, URN-qualified attributes and `PatchOp` are tuned for directories;
> applied to orders or invoices they are awkward and unfamiliar.

## Identity in one line

`application/scim+json`, `schemas` URNs on every body, a filter language in
the query string, 1-based offset paging with `totalResults`, `PatchOp` for
partial updates, and errors with a string `status` and a `scimType`.

---

## Rules

### Endpoints and media type

- Serve `application/scim+json` (RFC 7644 §3.1, §8.1).
- Fixed endpoint names (RFC 7644 §3.2): `/Users`, `/Groups`, `/Me`,
  `/ServiceProviderConfig`, `/ResourceTypes`, `/Schemas`, `/Bulk`, and
  `/.search` under any of them. Resource endpoints are capitalised plurals.
- If you version the URL, the version segment MUST come immediately before the
  resource endpoint: `/v2/Users` (RFC 7644 §3.13).
- Advertise what you support from `/ServiceProviderConfig`: `patch`, `bulk`
  (with `maxOperations`, `maxPayloadSize`), `filter` (with `maxResults`),
  `changePassword`, `sort`, `etag`, `authenticationSchemes` (RFC 7643 §5).

### Every resource carries the same frame

```json
{
  "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
  "id": "2819c223-7f76-453a-919d-413861904646",
  "externalId": "bjensen",
  "userName": "bjensen@example.com",
  "meta": {
    "resourceType": "User",
    "created": "2010-01-23T04:56:22Z",
    "lastModified": "2011-05-13T04:42:34Z",
    "version": "W/\"3694e05e9dff590\"",
    "location": "https://example.com/v2/Users/2819c223-7f76-453a-919d-413861904646"
  }
}
```

- `schemas` lists the URNs the body conforms to (RFC 7643 §2.1).
- `id` is assigned by the service provider, stable, and MUST NOT be the
  reserved string `bulkId` (RFC 7643 §3).
- `externalId` belongs to the provisioning client; store it, do not invent it.
- `meta.version` is the ETag, with `W/` when it is a weak validator.
- `dateTime` values are `xsd:dateTime` with both date and time (RFC 7643
  §2.3.5).

### Attributes

- Attribute names are **case-insensitive** (RFC 7643 §2.1); so are filter
  attribute names and operators (RFC 7644 §3.4.2.2).
- Declare each attribute's `mutability` (`readOnly`, `readWrite`, `immutable`,
  `writeOnly`), `returned` (`always`, `never`, `default`, `request`) and
  `uniqueness` (`none`, `server`, `global`). Defaults are `readWrite`,
  `default`, `none` (RFC 7643 §2.2).
- `password` is `writeOnly` and `returned: never` (RFC 7643 §4.1).
- Multi-valued attributes use the sub-attributes `type`, `primary`, `display`,
  `value`, `$ref`, and `primary: true` MUST appear at most once (RFC 7643 §2.4).
- Unassigned, `null` and an empty array are equivalent (RFC 7643 §2.5).
- `User` requires `userName`; `Group` requires `displayName`, and `members`
  entries carry `value` (the member's `id`) and `$ref` (RFC 7643 §4.1, §4.2).

### Extensions live under their URN

Put extension attributes in an object keyed by the extension's schema URN, and
list that URN in `schemas` (RFC 7643 §3.3):

```json
{
  "schemas": [
    "urn:ietf:params:scim:schemas:core:2.0:User",
    "urn:ietf:params:scim:schemas:extension:enterprise:2.0:User"
  ],
  "userName": "bjensen@example.com",
  "urn:ietf:params:scim:schemas:extension:enterprise:2.0:User": {
    "employeeNumber": "701984",
    "department": "Tour Operations"
  }
}
```

Elsewhere, refer to an extension attribute fully qualified:
`urn:ietf:params:scim:schemas:extension:enterprise:2.0:User:employeeNumber`
(RFC 7644 §3.10).

### Create, read, replace, delete

| Operation | Request | Success |
|---|---|---|
| Create | `POST /Users` | `201`, `Location` header and `meta.location` |
| Read | `GET /Users/{id}` | `200` |
| Replace | `PUT /Users/{id}` | `200`; PUT MUST NOT create |
| Modify | `PATCH /Users/{id}` | `200` with the resource, or `204` |
| Delete | `DELETE /Users/{id}` | `204`, then `404` for that id |

- A duplicate on create is `409` with `scimType: "uniqueness"` (RFC 7644 §3.3).
- On `PUT`, ignore `readOnly` values; a changed `immutable` value is `400` with
  `scimType: "mutability"` (RFC 7644 §3.5.1).
- Return `200`, not `204`, from `PATCH` when the client sent `attributes`.

### Query: filter, sort, page

```http
GET /Users?filter=userType eq "Employee" and (emails co "example.com" or emails.value co "example.org")&startIndex=1&count=100
```

- Operators: `eq`, `ne`, `co`, `sw`, `ew`, `pr`, `gt`, `ge`, `lt`, `le`;
  logical `and`, `or`, `not`; parentheses to group; `[ ]` to filter inside a
  multi-valued attribute (RFC 7644 §3.4.2.2). String literals in double quotes.
- An unrecognised filter MUST be declined: `400` with `scimType:
  "invalidFilter"`.
- Sort with `sortBy` and `sortOrder` (RFC 7644 §3.4.2.3).
- Page with `startIndex` (**1-based**, default 1, values below 1 treated as 1)
  and `count` (`0` returns only `totalResults`) (RFC 7644 §3.4.2.4).
- Respond with a `ListResponse`:

  ```json
  {
    "schemas": ["urn:ietf:params:scim:api:messages:2.0:ListResponse"],
    "totalResults": 2,
    "itemsPerPage": 100,
    "startIndex": 1,
    "Resources": [ { "id": "..." }, { "id": "..." } ]
  }
  ```

- Paging is not stateful; document that results can shift between pages.
- Clients send sensitive filters as `POST /.search` with a body using
  `urn:ietf:params:scim:api:messages:2.0:SearchRequest`, not in the URL
  (RFC 7644 §3.4.3, §7.5.2). Servers may refuse sensitive `GET` filters with
  `403` and `scimType: "sensitive"`.
- Let callers trim responses with `attributes` or `excludedAttributes`, which
  are mutually exclusive (RFC 7644 §3.9).

### PATCH is `PatchOp`, not JSON Patch

```json
{
  "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
  "Operations": [
    { "op": "remove", "path": "members[value eq \"2819c223-7f76-453a-919d-413861904646\"]" },
    { "op": "add", "path": "members", "value": [ { "value": "902c246b-6245-4190-8e05-00816be7344a" } ] }
  ]
}
```

- `op` is `add`, `remove` or `replace`. Paths are attribute paths or
  value-selection filters; array indexes are not supported (RFC 7644 §3.5.2).
- "A PATCH request, regardless of the number of operations, SHALL be treated as
  atomic." Roll back every operation if one fails.
- A bad path is `invalidPath`; a path that selects nothing is `noTarget`.

### Errors

```json
{
  "schemas": ["urn:ietf:params:scim:api:messages:2.0:Error"],
  "detail": "Resource 2819c223-7f76-453a-919d-413861904646 not found",
  "status": "404"
}
```

- `status` is the HTTP status **as a JSON string**; `scimType` and `detail` are
  optional (RFC 7644 §3.12).
- `scimType` values: `invalidFilter`, `tooMany`, `uniqueness`, `mutability`,
  `invalidSyntax`, `invalidPath`, `noTarget`, `invalidValue`, `invalidVers`,
  `sensitive`.
- `412` when `If-Match` does not match; `413` when a bulk request exceeds
  `maxOperations` or `maxPayloadSize`; `501` for unsupported operations.

### Concurrency and bulk

- Send the ETag as an HTTP header (MUST) and in `meta.version` (SHOULD).
  `If-None-Match` on `GET` returns `304`; `If-Match` on `PUT`/`PATCH` returns
  `412` on mismatch (RFC 7644 §3.14).
- `/Bulk` takes a `BulkRequest` whose `Operations` each carry `method`, `path`,
  `data`, and for `POST` a `bulkId`. Later operations reference new resources as
  `"bulkId:qwerty"`; `failOnErrors` caps how many errors to tolerate (RFC 7644
  §3.7).

---

## Recognisable markers

1. `"schemas": ["urn:ietf:params:scim:..."]` on every request and response.
2. `filter=userName eq "..."` in the query string.
3. `startIndex` from 1, `totalResults`, and a capitalised `Resources` array.
4. `PatchOp` with `Operations` and value-selection paths.
5. `"status": "404"` as a string, with a `scimType`.

---

## Do not copy

- **`status` as a string.** It duplicates the status line in a different type.
  Required by the spec, so emit it, but never branch on it.
- **Capitalised `Resources` and `Operations`.** Out of step with the
  camelCase used everywhere else. Keep it for SCIM, not for your other APIs.
- **Offset paging with a total.** `startIndex`/`count`/`totalResults` is
  expensive on large directories and unstable under writes. Fine for SCIM
  clients that expect it; use cursors elsewhere.
- **Bulk.** Optional, and the server keeps going after partial failures, so a
  retry has to work out which operations already landed. Advertise
  `bulk.supported: false` unless a customer needs it.
- **Case-insensitive attribute names.** Required here, surprising everywhere
  else. Do not let it leak into your non-SCIM endpoints.

---

## Sources

Read 2026-12-29:
[RFC 7643, SCIM Core Schema](https://www.rfc-editor.org/rfc/rfc7643.html),
September 2015, Standards Track (§2–§5) ·
[RFC 7644, SCIM Protocol](https://www.rfc-editor.org/rfc/rfc7644.html),
September 2015, Standards Track (§2, §3.1–§3.14, §7.5, §8.1).

Not verified: the User example's values are illustrative, not quoted from
RFC 7643; the second half of RFC 7643 (the schema representations in §7–§8)
was not read.
