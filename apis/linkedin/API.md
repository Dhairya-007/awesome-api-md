# API.md — LinkedIn style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a Rest.li-flavoured API: a monthly version in a
> request header, foreign keys as typed URNs, a named method for every kind of
> read and write (including batch forms), and structured validation errors
> that point at the exact field.
>
> **Pick this style when** you ship to partners on a release train, want them
> to move at their own pace inside a fixed support window, and need batch reads
> and writes over entities that reference each other across services.
>
> **Do not pick it when** clients expect plain REST. Rest.li's URL syntax
> (`List(...)`, `(key:value)`, encoded URNs) needs a library or a lot of care,
> and LinkedIn still runs two protocol versions (see *Do not copy*).

## Identity in one line

`Linkedin-Version: 202611` on every call to `/rest/`, `urn:li:{type}:{id}`
references, `X-RestLi-Method` naming the operation, and `ids=List(...)` for
batches.

---

## Rules

### Monthly versions in a header

The reason to choose this style.

- Put versioned APIs under one base path (`https://api.linkedin.com/rest/`)
  and select the version with a header in `YYYYMM` form:

  ```http
  Linkedin-Version: 202611
  X-Restli-Protocol-Version: 2.0.0
  ```

- Release **monthly**, and support every version for **at least one year**.
  The URL usually stays the same across versions; behaviour and schemas change.
- **No unversioned calls.** A request without the header fails; the latest
  version is never applied by default:

  ```json
  {
    "status": 400,
    "code": "VERSION_MISSING",
    "message": "A version must be present. Please specify a version by adding the Linkedin-Version header."
  }
  ```

- A sunset version fails loudly, too:

  ```json
  { "status": 426, "code": "NONEXISTENT_VERSION", "message": "Requested version yyyymmdd is not active" }
  ```

- Upgrading is a one-line change for the client: edit the header value. Keep a
  changelog per version and a migration guide per resource.
- Reserve, in writing, the right to patch a supported version for security,
  privacy or critical bugs.

### URNs for references

- Represent foreign associations as URNs: `urn:{namespace}:{entityType}:{id}`,
  for example `urn:li:person:123`, `urn:li:organization:456`,
  `urn:li:sponsoredAccount:789`.
- Use a plain `id` for an entity's own primary key and a URN for anything it
  points at:

  ```json
  { "id": "1234", "owner": "urn:li:person:-f_Ut43FoQ" }
  ```

- A URN carries its type, so a client can resolve it without being told what
  kind of thing it is. Cap URNs at 255 characters.
- Resolve URNs in place with **decoration**: `owner~(...)` in a projection
  returns the referenced entity alongside the reference, under `owner~`:

  ```http
  GET /v2/shares/1234?projection=(id,owner~(localizedFirstName,localizedLastName))
  ```

### A method for every operation

- Name each operation, and map it onto HTTP:

  | Method | HTTP | Shape |
  |---|---|---|
  | `GET` | `GET` | `/{service}/{key}` |
  | `BATCH_GET` | `GET` | `/{service}?ids=List(1,2,3)` |
  | `GET_ALL` | `GET` | `/{service}` |
  | `FINDER` | `GET` | `/{service}?q={finderName}&...` |
  | `BATCH_FINDER` | `GET` | `/{service}?bq={batchFinderName}&...` |
  | `CREATE` / `BATCH_CREATE` | `POST` | `/{service}` |
  | `UPDATE` / `BATCH_UPDATE` | `PUT` | full replacement |
  | `PARTIAL_UPDATE` / `BATCH_PARTIAL_UPDATE` | `POST` | with `X-RestLi-Method` |
  | `DELETE` / `BATCH_DELETE` | `DELETE` | `/{key}` or `?ids=List(...)` |
  | `ACTION` | `POST` | `/{service}?action={actionName}` |

- **Finders are named queries.** `q=` says which question is being asked, so
  each finder can have its own required parameters instead of one search
  endpoint with twenty optional filters.
- A partial update is a `POST` with `X-RestLi-Method: PARTIAL_UPDATE` and a
  `patch` body using `$set`. The batch form keys patches by entity:

  ```json
  { "entities": { "47770196": { "patch": { "$set": { "status": "ACTIVE" } } } } }
  ```

- Answer a batch with results and errors **keyed by entity**, so partial
  success is explicit:

  ```json
  {
    "results": { "632105125": { "status": 204 } },
    "errors": { "635137355": { "status": 400, "code": "FIELD_VALUE_TOO_LOW", "message": "..." } }
  }
  ```

### Rest.li 2.0 URL syntax

- Require `X-Restli-Protocol-Version: 2.0.0`. Without it, calls are served as
  protocol 1.0.
- Lists are `List(a,b,c)`; records are `(key:value,key:value)`; they nest:
  `param=(aList:List(foo,bar,baz),anObject:(aField:1,anotherField:value))`.
- URL-encode a whole resource key when it is a URN or compound key
  (`urn%3Ali%3Aendorsement%3A%28...%29`), but leave the grouping `(`, `)` and
  `,` of parameter values unencoded.

### Projections

- Every resource has a default projection. Let the caller narrow it, or ask
  for non-default fields, with a field list:
  `?fields=id,bar,baz`. Select child fields with `baz:(beep)` and fields of
  every map value with `baz:($*:(beep))`.

### Pagination

- Offset paging: `start` (default 0) and `count` (default 10). Answer with
  `elements` and `paging`:

  ```json
  { "elements": [ ], "paging": { "count": 10, "start": 10 } }
  ```

- The end is a page with fewer `elements` than `count`.

### Errors

- Minimum envelope: `message`, `status` and a numeric `serviceErrorCode`.
- Newer endpoints add a constant `code`, an `errorDetailType` naming the
  schema, and `errorDetails` that point at the failing input:

  ```json
  {
    "status": 400,
    "serviceErrorCode": 10007,
    "code": "FIELD_VALUE_TOO_LOW",
    "errorDetailType": "com.linkedin.common.error.BadRequest",
    "message": "/Campaign/totalBudget/amount value 31.0 cannot be lower than 100.00",
    "errorDetails": {
      "inputErrors": [ {
        "code": "FIELD_VALUE_TOO_LOW",
        "input": { "inputPath": { "fieldPath": "/Campaign/totalBudget/amount" },
                   "value": { "decimalValue": "31.0" } },
        "minValue": "100.00",
        "description": "/Campaign/totalBudget/amount value 31.0 cannot be lower than 100.00"
      } ]
    }
  }
  ```

- Use `conditionalInputErrors` with `relatedInputs` when a value is wrong only
  in combination with another ("total budget lower than daily budget").
- Give every code a status and a message template, and publish the table
  (`MISSING_FIELD` 400, `NO_PERMISSION_ON_ENTITY` 403, `NOT_FOUND` 404,
  `CONFLICT` 409, `PRECONDITION_FAILED` 412, `UNDER_MAINTENANCE` 503).
- Return `411` for a `POST` with no body and no `Content-Length`, and `414`
  for an oversized URL. Ask for the `x-li-uuid` and `x-li-request-id` response
  headers in bug reports.

### Long URLs: query tunneling

- Limit URLs (8 KB raw URL, 4 KB query string) and return `414` beyond that.
- Let clients **tunnel** a long `GET` as a `POST` with
  `X-HTTP-Method-Override: GET`, `Content-Type:
  application/x-www-form-urlencoded`, and the query string in the body. A
  request that already has a body sends both parts as `multipart/mixed`.

### Rate limits

- Limit per application and per member per day, resetting at midnight UTC.
  Return `429` when exceeded, and email the developer at 75% of the app quota.

### Webhooks

- Validate ownership before sending anything: `GET` the URL with a
  `challengeCode` (a UUID). The receiver answers `200`,
  `Content-Type: application/json`, within 3 seconds:

  ```json
  { "challengeCode": "890e4665-...", "challengeResponse": "<hex HMAC-SHA256 of challengeCode, keyed with the client secret>" }
  ```

- Re-validate every 2 hours; block the endpoint after 3 failures in a row.
- Sign each event with `X-LI-Signature`: the lowercase hex HMAC-SHA256 of
  `"hmacsha256=" + raw body`, keyed with the client secret. Receivers dedupe on
  the notification ID and answer `2xx`.

---

## Recognisable markers

1. `Linkedin-Version: YYYYMM`, required, with `426` for a sunset version.
2. `urn:li:...` references and `~` decoration.
3. `X-RestLi-Method` and `q=` finders, `bq=` batch finders, `?action=`.
4. `ids=List(...)` and `(key:value)` records in URLs.
5. `serviceErrorCode` plus `errorDetails.inputErrors[].input.inputPath`.

---

## Do not copy

- **Two protocol versions, defaulting to the old one.** Without
  `X-Restli-Protocol-Version: 2.0.0` the server parses URLs differently. If you
  change URL syntax, make the new syntax the default for new clients.
- **Two names for one header.** The versioning page says `Linkedin-Version`;
  the error-handling page's `426` section says `X-LinkedIn-Version`. Use one.
- **Two names for one parameter.** The projections page uses `fields=`; the URN
  page uses `projection=`. Pick one.
- **Partial update over `POST` plus a method header.** `PATCH` exists for this.
- **The good error schema on three endpoints only.** `code` and `errorDetails`
  exist only on `adCampaignGroups`, `adCampaigns` and `adAccounts`, so clients
  must handle both shapes. Ship the structured schema everywhere at once.
- **`404` for "you may not call this".** Some restricted APIs return `404`
  rather than `403`, and a failed token check downstream returns `500`.
- **Unpublished rate limits.** Limits appear only in the developer portal, and
  only for endpoints already called that day. Publish them and send headers.
- **Offset paging** that ends on a short page. Return a cursor or an explicit
  "more" flag.

---

## Sources

LinkedIn documentation on Microsoft Learn, read 2026-12-29:
[Marketing API versioning](https://learn.microsoft.com/en-us/linkedin/marketing/versioning) ·
[Marketing API error responses](https://learn.microsoft.com/en-us/linkedin/marketing/error-responses) ·
[error handling](https://learn.microsoft.com/en-us/linkedin/shared/api-guide/concepts/error-handling) ·
[protocol versions](https://learn.microsoft.com/en-us/linkedin/shared/api-guide/concepts/protocol-version) ·
[request methods](https://learn.microsoft.com/en-us/linkedin/shared/api-guide/concepts/methods) ·
[URNs and IDs](https://learn.microsoft.com/en-us/linkedin/shared/api-guide/concepts/urns) ·
[field projections](https://learn.microsoft.com/en-us/linkedin/shared/api-guide/concepts/projections) ·
[pagination](https://learn.microsoft.com/en-us/linkedin/shared/api-guide/concepts/pagination) ·
[query tunneling](https://learn.microsoft.com/en-us/linkedin/shared/api-guide/concepts/query-tunneling) ·
[rate limits](https://learn.microsoft.com/en-us/linkedin/shared/api-guide/concepts/rate-limits) ·
[webhooks](https://learn.microsoft.com/en-us/linkedin/shared/api-guide/webhook-validation)

Not verified: anything against the live API (it needs an approved partner
app). The versioning rules are from the Marketing API docs; other LinkedIn
products may version differently. The shared concept pages use `/v2/` paths
in their examples, and whether every one of their rules applies unchanged
under `/rest/` is not stated. Not read: the decoration page, cursor-based
pagination on newer endpoints (if any), and the response header that returns
a created entity's ID.
