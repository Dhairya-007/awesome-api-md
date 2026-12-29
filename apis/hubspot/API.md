# API.md — HubSpot CRM style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like HubSpot's CRM object
> APIs.
>
> **Pick this style when** you have many object types that all behave the same
> way — records with a property bag, associations between them, custom types
> added by customers — and you want one generic set of endpoints, batch
> operations and upsert by natural key for all of them.
>
> **Do not pick it when** each resource has its own rich, typed schema. A
> generic property bag trades away type information for uniformity.

## Identity in one line

One generic object API keyed by `objectTypeId` (`0-1`, `2-XXX`) under a dated
path segment, records as `{ id, properties, createdAt, updatedAt, archived }`,
`/batch/*` endpoints with `inputs`, `paging.next.after`, and an error body with
a `category` and a `correlationId`.

---

## Rules

### URLs: one API for every object type

- Serve every record type through the same paths, parameterised by a numeric
  type ID:

  ```http
  GET   /crm/objects/2026-09/{objectTypeId}
  GET   /crm/objects/2026-09/{objectTypeId}/{recordId}
  POST  /crm/objects/2026-09/{objectTypeId}
  PATCH /crm/objects/2026-09/{objectTypeId}/{recordId}
  POST  /crm/objects/2026-09/{objectTypeId}/search
  ```

- Number built-in types `0-N` (contacts `0-1`, companies `0-2`, deals `0-3`,
  tickets `0-5`, calls `0-48`) and customer-defined types `2-N`. A custom type
  gets every endpoint the built-ins have, on day one.
- Accept a readable alias where it helps (`contact` or `0-1`, in imports and
  associations), but always accept the numeric ID.
- Put the **API version in the path as a date**: `2026-09`. Each dated release
  is addressable side by side.

### Records

- One shape for every type:

  ```json
  {
    "id": "65059681027",
    "properties": {
      "hs_object_id": "65059681027",
      "hs_createdate": "2024-11-20T20:12:09.236Z",
      "hs_timestamp": "2024-11-20T20:12:03.054Z"
    },
    "createdAt": "2024-11-20T20:12:09.236Z",
    "updatedAt": "2024-11-20T20:12:10.610Z",
    "archived": false
  }
  ```

- **Record IDs are strings**, even though they look numeric, and are unique
  only within a type — a contact and a company may share an ID. Say so.
- Return only the properties asked for: `?properties=hs_meeting_body,hs_timestamp`.
  Offer `propertiesWithHistory=` for current *and* past values, and
  `associations=` for the IDs of related records.
- Let callers address a record by a **natural key** instead of its ID:
  `PATCH /crm/objects/2026-09/0-1/{contactEmail}?idProperty=email`. Customers
  can declare their own unique-identifier properties for this.
- When records are merged, keep the old ID working: a read or update by a
  merged-away ID resolves to the surviving record.
- Deleting is **archiving**: the record goes to a recycling bin, restorable
  for 90 days, and `archived` says which state you are looking at.

### Batch operations

- Pair every single-record operation with a batch endpoint, all `POST`, all
  taking `inputs`:

  ```http
  POST /crm/objects/2026-09/{objectTypeId}/batch/read
  POST /crm/objects/2026-09/{objectTypeId}/batch/create
  POST /crm/objects/2026-09/{objectTypeId}/batch/update
  POST /crm/objects/2026-09/{objectTypeId}/batch/upsert
  POST /crm/objects/2026-09/{objectTypeId}/batch/archive
  ```

- Cap batches at 100 inputs. Use `POST` for batch *reads* so 100 IDs fit in a
  body rather than a URL.
- **Upsert by unique property**: send `idProperty` and the key value as `id`;
  existing records are updated, missing ones created.
- **Report partial success with `207 Multi-Status`** when the client opts in by
  tagging each input with an `objectWriteTraceId`:

  ```json
  {
    "status": "COMPLETE",
    "results": [ { "id": "1145814089", "properties": { }, "archived": false } ],
    "numErrors": 1,
    "errors": [
      {
        "status": "error",
        "category": "VALIDATION_ERROR",
        "message": "...",
        "context": { "objectWriteTraceId": ["549b1c2a9351"] }
      }
    ],
    "startedAt": "2024-08-15T17:09:13.610Z",
    "completedAt": "2024-08-15T17:09:13.910Z"
  }
  ```

  The client-chosen trace ID is how a caller matches each failure to its input.

### Pagination

- `limit` and `after`. Return the next cursor nested under `paging.next`, with
  a ready-made link:

  ```json
  "paging": { "next": { "after": "513881705058", "link": "https://api.hubapi.com/crm/objects/v3/0-420?limit=1&after=513881705058" } }
  ```

- No `paging.next` means the end.

### Errors

- One body for most failures:

  ```json
  {
    "status": "error",
    "message": "This will be a human readable message with details about the error.",
    "errors": [
      { "message": "discount was not a valid number", "code": "INVALID_INTEGER",
        "context": { "propertyName": ["discount"] } }
    ],
    "category": "VALIDATION_ERROR",
    "correlationId": "a43683b0-5717-4ceb-80b4-104d02915d8c"
  }
  ```

- `category` is the coarse class (`VALIDATION_ERROR`, rate limits); each entry
  in `errors` has a specific `code` and a `context` naming the properties
  involved. `correlationId` is unique per request — the thing to quote to
  support.
- Tell clients to treat **every field as optional** when parsing. HubSpot says
  this explicitly, because the shape varies by API.
- Use `423 Locked` when a burst of writes to the same data collides; the lock
  lasts 2 seconds, so clients should wait at least that long.

### Rate limits

- Enforce a **burst** limit per app (per 10 seconds) and a **daily** limit
  shared across all apps in an account, which resets at midnight in the
  account's time zone.
- Report them in headers:

  | Header | Meaning |
  |---|---|
  | `X-HubSpot-RateLimit-Daily` | Requests allowed per day (not sent for OAuth) |
  | `X-HubSpot-RateLimit-Daily-Remaining` | Left today (not sent for OAuth) |
  | `X-HubSpot-RateLimit-Interval-Milliseconds` | The burst window, e.g. `10000` |
  | `X-HubSpot-RateLimit-Max` | Requests allowed in that window |
  | `X-HubSpot-RateLimit-Remaining` | Left in that window |

- On `429`, name the policy that fired:

  ```json
  { "status": "error", "message": "You have reached your daily limit.",
    "errorType": "RATE_LIMIT", "policyName": "DAILY",
    "correlationId": "c033cdaa-2c40-4a64-ae48-b4cec88dad24" }
  ```

- Hold apps to an error budget: HubSpot's marketplace certification requires
  error responses to stay under 5% of daily requests.

### Webhooks and signed requests

- Sign every request you send to an app with `X-HubSpot-Signature-v3`: base64
  of HMAC-SHA256, keyed by the app's client secret, over
  `method + uri + body + timestamp`, with the timestamp in
  `X-HubSpot-Request-Timestamp`. Receivers reject timestamps older than 5
  minutes.
- Signing the method and URI as well as the body means a captured request
  cannot be replayed against a different endpoint.
- Expect a response within 5 seconds; retry on connection failure, timeout or
  any `4xx`/`5xx`, up to 10 times over 24 hours with jittered delays.

---

## Recognisable markers

1. `/crm/objects/2026-09/0-1` — a dated version and a numeric type ID in the path.
2. `{ "id", "properties": { "hs_object_id": ... }, "archived": false }`.
3. `/batch/read`, `/batch/upsert` with `inputs`, capped at 100.
4. `idProperty=email` to address records by natural key.
5. `category` and `correlationId` in every error.

---

## Do not copy

- **Non-standard statuses.** `477 Migration in Progress` and `521`–`526`
  (inherited from a CDN) are not HTTP. Use `503` with `Retry-After` and a
  specific error code.
- **Every property value as a string.** `"hs_last_message_from_visitor": "false"`.
  A property bag is no excuse to drop JSON types; emit booleans and numbers.
- **JSON inside a string.** The multi-status example's `message` contains an
  escaped JSON array of property errors. Put structured detail in structured
  fields.
- **Two names for one thing.** The `429` body has `errorType` where other
  errors have `category`, and carries a `requestId` beside `correlationId`.
  Pick one key per concept.
- **A dated path whose `paging.next.link` points at `/v3/`.** If the version is
  in the path, every link you return must carry the same version.
- **Deprecated headers still sent.** `X-HubSpot-RateLimit-Secondly` remains
  in responses though its limit is no longer enforced. Remove headers when
  they stop meaning anything.
- **Retry-After in milliseconds** (workflow actions). The standard header is in
  seconds; do not overload it.

---

## Sources

HubSpot developer documentation, read 2026-12-29:
[Error handling](https://developers.hubspot.com/docs/api-reference/latest/error-handling) ·
[Usage guidelines and rate limits](https://developers.hubspot.com/docs/developer-tooling/platform/usage-guidelines) ·
[Understanding the CRM (object type IDs, record IDs, `idProperty`)](https://developers.hubspot.com/docs/api-reference/latest/crm/understanding-the-crm) ·
[Using object APIs (batch, paging, upsert, merge, archive)](https://developers.hubspot.com/docs/api-reference/latest/crm/using-object-apis) ·
[Request validation (v3 signatures)](https://developers.hubspot.com/docs/apps/developer-platform/build-apps/authentication/request-validation)

Not verified: HubSpot's versioning policy itself (how long a dated version is
supported, and what changes between dates) — no versioning page was read; the
exact URI-decoding rules in v3 signing beyond "decode the listed characters";
the per-tier burst and daily numbers. Nothing here was checked against the
live API.
