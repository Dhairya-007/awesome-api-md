# API.md — Salesforce REST style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Salesforce
> Platform REST API.
>
> **Pick this style when** you run a multi-tenant platform whose customers
> extend the schema, integrations live for a decade, and callers need to chain
> several dependent writes in one round trip. Salesforce's version policy is
> the most explicit of any API in this collection.
>
> **Do not pick it when** you want a small surface. Most of Salesforce's
> behaviour is switched by custom `Sforce-*` headers, and a client has to know
> them all.

## Identity in one line

`/services/data/v68.0/sobjects/{Type}/{Id}`, a numbered version supported for
at least three years, records carrying `attributes { type, url }`, upsert by
external ID, `composite` requests with `@{ref}` references, and errors as a
JSON array of `{ message, errorCode, fields }`.

---

## Rules

### URLs and versions

- Put a numbered version in the path: `/services/data/v68.0/...`. Expose a
  versions resource at `/` so clients can discover what the instance supports;
  calls to it do not count against limits.
- Serve each tenant from its own host: `https://MyDomainName.my.salesforce.com`.
- Address records by type and ID: `/sobjects/Account/001D000000INjVe`.
  Name the type in the path, not in the body.
- **Publish an end-of-life policy with numbers.** Salesforce supports each
  version for at least 3 years from first release and notifies users of a
  version at least 1 year before support ends. Retired versions return
  **`410 Gone`**.
- Warn before you break: a deprecated version gets a `Warning` header,
  `Warning: 299 - "This API is deprecated and will be removed by ..."`.

### Records

- Mark each record with its type and its own URL:

  ```json
  {
    "attributes": { "type": "Distributor__c", "url": "/services/data/v68.0/sobjects/Distributor__c/a03D0000003DUhhIAG" },
    "Location__c": "Chicago"
  }
  ```

- Suffix customer-defined fields and objects (`__c`) and relationships (`__r`)
  so platform names and customer names can never collide.
- Select fields with `?fields=Name,Title,City`.
- Traverse relationships by URL:
  `/sobjects/Merchandise__c/a01D000000INjVe/Distributor__r`.

### Writes

- `POST /sobjects/{Type}` creates and returns `201` with
  `{ "id": "...", "success": true, "errors": [] }`. `PATCH /sobjects/{Type}/{Id}`
  updates and returns `204`. `DELETE` returns `204`.
- Reject server-owned fields on create: sending `Id` in the body fails with
  `INVALID_FIELD`.
- **Upsert by external ID**: `PATCH /sobjects/{Type}/{ExternalIdField}/{value}`
  creates the record if the value is new and updates it if it exists. If the
  value matches **more than one** record, return `300 Multiple Choices` with
  the candidates.
- Let callers control platform side effects per request with headers:
  `Sforce-Auto-Assign: FALSE` (skip assignment rules),
  `Sforce-Duplicate-Rule-Header: allowSave=true; includeRecordDetails=true;
  runAsCurrentUser=true`, and an MRU header (`updateMru=false`) so integration
  traffic does not pollute users' "recent items".
- Tag traffic with a client identifier in `Sforce-Call-Options: client=...` so
  it shows in logs.

### Composite: dependent requests in one call

- Accept a list of subrequests, each with `method`, `url`, `referenceId`,
  optional `body` and `httpHeaders`, and let later ones reference earlier
  results with `@{referenceId.field}`:

  ```json
  {
    "allOrNone": true,
    "compositeRequest": [
      { "method": "POST", "url": "/services/data/v68.0/sobjects/Account",
        "referenceId": "NewAccount", "body": { "Name": "Salesforce" } },
      { "method": "GET", "referenceId": "NewAccountInfo",
        "url": "/services/data/v68.0/sobjects/Account/@{NewAccount.id}" }
    ]
  }
  ```

- Return one entry per subrequest with its own `httpStatusCode`,
  `httpHeaders` and `body`, keyed back by `referenceId`.
- `allOrNone: true` rolls the whole set back if any subrequest fails.

### Queries and paging

- Return query results as `{ "done": false, "totalSize": 3200, "records": [ ... ],
  "nextRecordsUrl": "/services/data/v68.0/query/01gD0000002HU6KIAW-2000" }`.
- The client follows `nextRecordsUrl` with no extra parameters until a page
  arrives without it and with `"done": true`.
- Let clients suggest a batch size in a header — `Sforce-Query-Options:
  batchSize=1000` (200–2,000, default 2,000) — and say the server may ignore
  it.

### Conditional requests

- Return an `ETag` on records and honour `If-Match` / `If-None-Match`;
  honour `If-Modified-Since` / `If-Unmodified-Since` against last-modified.
- `304` when unchanged, `412` when a precondition fails, **`428 Precondition
  Required`** where a conditional header is mandatory.

### Errors

- Return a JSON **array** of errors, each with `message`, `errorCode` and,
  where relevant, `fields`:

  ```json
  [ { "fields": ["Id"],
      "message": "Account ID: id value of incorrect type: 001900K0001pPuOAAU",
      "errorCode": "MALFORMED_ID" } ]
  ```

- Status codes, as documented:

  | Status | Meaning |
  |---|---|
  | `200` / `201` / `204` | GET/HEAD; POST; DELETE (and some PATCHes for each) |
  | `300` | External ID matched more than one record |
  | `304` | Not modified since `If-Modified-Since` |
  | `400` | Body could not be understood |
  | `401` | Session or OAuth token expired or invalid |
  | `403` | Refused; `REQUEST_LIMIT_EXCEEDED` if over the org's API limit |
  | `404` | Not found, or not shared with you |
  | `405` | Method not allowed |
  | `409` | Conflict with current state, including version incompatibility |
  | `410` | Resource or API version retired |
  | `412` / `428` | Precondition failed / required |
  | `414` / `431` | URI, or URI plus headers, over 16,384 bytes |
  | `415` | Unsupported media type |
  | `500` / `502` / `503` | Platform error / edge cannot reach instance / unavailable |

### Limits

- Report usage on **every** response in one header, as used/limit pairs:

  ```http
  Sforce-Limit-Info: api-usage=10018/100000; api-bursts=1/750
  ```

- Expose a limits resource that lists every org limit and its remaining value.

---

## Recognisable markers

1. `/services/data/v68.0/` — a decimal version number in the path.
2. `"attributes": { "type": ..., "url": ... }` on every record.
3. `__c` / `__r` suffixes for custom fields and relationships.
4. `compositeRequest` with `@{NewAccount.id}` references.
5. `Sforce-Limit-Info: api-usage=10018/100000`.

---

## Do not copy

- **`403` for an exhausted API quota.** `REQUEST_LIMIT_EXCEEDED` under `403`
  makes "you may not" and "slow down" indistinguishable by status. Use `429`
  with `Retry-After`.
- **`420`** for an edge routing failure. Not a standard status. Use `502` or
  `503`.
- **Errors as a top-level array.** There is nowhere to add request-level
  context (a request ID, a documentation link) without breaking every parser.
  Return an object holding an `errors` array.
- **A daily quota with no reset in the header.** `api-usage=10018/100000`
  tells you how close you are, not when it refills. Add the reset time.
- **A dozen `Sforce-*` request headers that change write behaviour.** Side
  effects that matter belong in the documented body or query, where they are
  visible in logs and schema. If you need headers, keep the list short.
- **`ETag` support on one object type.** The guide documents `ETag` on sObject
  Rows for Account records only. Make conditional requests universal or do not
  advertise them.
- **External IDs in the path that break on certain TLDs.** An email ending in
  `.inc` as an external ID returns `404` because the suffix is read as a file
  extension. Never let path segments be parsed as formats.

---

## Sources

Salesforce documentation, read 2026-12-29:
REST API Developer Guide, version 68.0 (Winter '27), PDF:
`https://resources.docs.salesforce.com/latest/latest/en-us/sfdc/pdf/api_rest.pdf`
(not a live link: some link checkers reject that host's certificate chain) —
sections read: Headers (Assignment Rule, Call Options, Conditional Request,
Duplicate Rule, Limit Info, MRU, Query Options, Warning), Status Codes and
Error Responses, API End-of-Life Policy, Create/Update a Record, Query
(`nextRecordsUrl`), Traverse Relationships, sObject Rows by External ID,
Execute Dependent Requests (Composite).

Could not reach: the HTML guide at
`developer.salesforce.com/docs/atlas.en-us.api_rest.meta/` returns `403` to
automated fetches, so the PDF edition of the same guide was used. Not
verified: composite subrequest limits, sObject Collections batch size, the
exact upsert response codes (`201` vs `200`), and the 15- vs 18-character ID
forms. Nothing here was checked against a live org.
