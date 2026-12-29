# API.md — Airtable style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Airtable Web API.
>
> **Pick this style when** your API exposes user-defined tables — the schema
> belongs to the customer, columns get renamed, and clients need a choice
> between human names and stable IDs on every call.
>
> **Do not pick it when** your schema is yours and fixed. Most of what makes
> Airtable's shape distinctive exists because its users can rename anything at
> any time.

## Identity in one line

`/v0/{baseId}/{tableIdOrName}`, records as `{ id, createdTime, fields }`,
names or IDs accepted everywhere, `offset` paging, upsert by merge fields, and
webhooks that ping and make you pull the changes.

---

## Rules

### URLs: names or IDs, interchangeably

- Address user-defined containers by **either name or ID** in the same path
  segment: `GET https://api.airtable.com/v0/{baseId}/{tableIdOrName}`.
- Recommend IDs in the docs, because names change: Airtable advises table IDs
  so requests do not break when a table is renamed.
- Apply the same choice to fields: let `fields` filters take names or IDs, and
  let the caller choose how responses are keyed with
  `returnFieldsByFieldId=true` (default `false`, keyed by name).

### Records

- One record shape everywhere:

  ```json
  {
    "id": "<record id>",
    "createdTime": "2022-02-01T21:25:05.000Z",
    "fields": { "Name": "Twin Peaks", "Visited": true }
  }
  ```

- **Omit empty values** from `fields` — no `""`, `[]` or `false`. Document it,
  because clients will otherwise assume a missing key means "not requested".
- Add optional record metadata on request: `recordMetadata=commentCount`.
- Accept a `records` array to create several at once, or a single top-level
  `fields` object for one.

### Updates: PATCH, PUT, upsert

- `PATCH` changes only the fields sent. `PUT` is a **destructive update** that
  clears every field not sent. Keep both meanings exact.
- Offer upsert on the bulk update: `performUpsert.fieldsToMergeOn` names one to
  three fields to match existing records on. No match creates; more than one
  match fails the request.

  ```json
  {
    "performUpsert": { "fieldsToMergeOn": ["Name"] },
    "records": [
      { "fields": { "Name": "Twin Peaks", "Address": "501 Twin Peaks Blvd", "Visited": true } },
      { "fields": { "Name": "New Park", "Visited": true } }
    ]
  }
  ```

  Respond with `createdRecords` and `updatedRecords` (record IDs) so the
  client knows which happened to each.
- **Make coercion opt-in**: `typecast: true` converts strings to the cell type
  on a best-effort basis; off by default "to ensure data integrity".

### Listing and querying

- `GET /v0/{baseId}/{tableIdOrName}` with:

  | Parameter | Meaning |
  |---|---|
  | `pageSize` | ≤ 100, default 100 |
  | `maxRecords` | total cap across all pages |
  | `offset` | from the previous response |
  | `view` | name or ID of a saved view; only its records are returned |
  | `sort` | array of `{ field, direction }`; overrides the view's sort |
  | `filterByFormula` | a formula in the product's own formula language |
  | `fields` | which fields to return |
  | `cellFormat` | `json` (default) or `string` |
  | `timeZone`, `userLocale` | required when `cellFormat=string` |

- **Reuse the product's saved views and formula language** in the API. Users
  already built the filter they want; let integrations name it.
- Return `offset` while more records exist and omit it at the end.
- If the iterator times out, fail with `422 LIST_RECORDS_ITERATOR_NOT_AVAILABLE`
  and expect the client to restart.
- Cap URLs (Airtable: 16,000 characters) and provide a `POST .../listRecords`
  twin that takes the same parameters in a body.

### Errors

- Put a type string under `error`, with a message:

  ```json
  { "error": { "type": "INVALID_PERMISSIONS_OR_MODEL_NOT_FOUND",
               "message": "Invalid permissions, or the requested model was not found." } }
  ```

- Status codes and types Airtable documents:

  | Status | `type` | When |
  |---|---|---|
  | `400` | — | Body is not valid JSON |
  | `401` | — | Missing or invalid credentials |
  | `403` | `INVALID_PERMISSIONS_OR_MODEL_NOT_FOUND` | Not allowed, or does not exist |
  | `403` | `INVALID_PERMISSIONS` | Not allowed to create in this table / write this field |
  | `404` | `NOT_FOUND` | No such route or object |
  | `413` | — | Payload too large |
  | `422` | `INVALID_REQUEST_UNKNOWN` | Parameter validation failed |
  | `429` | `RATE_LIMIT_REACHED` | Rate limited |
  | `502` | — | Restarting or outage; safe to retry |
  | `503` | `RETRIABLE_ERROR` | Error, and safe to retry |

- Name the table and field, with both name and ID, in permission messages:
  "You are not permitted to write cell values in field FIELD_NAME (FIELD_ID)".
- Say in the error **whether a retry is safe**. `RETRIABLE_ERROR` is the most
  useful type in the table.

### Rate limits

- Limit per container (5 requests per second per base) and per user across
  containers (50 per second for one user's personal access tokens).
- On `429`, make the penalty explicit: Airtable requires a 30-second wait
  before requests succeed again.

### Webhooks: ping, then pull

- Do not push changes. POST a small **notification** to the hook URL —
  `base.id`, `webhook.id`, `timestamp` — and let the receiver call
  "list webhook payloads" to fetch what changed.
- Sign the ping: `X-Airtable-Content-MAC: hmac-sha256=<hex>`, keyed by the
  base64-decoded `macSecretBase64` returned when the hook was created.
- Page the payloads with a numeric `cursor` (starting at `1`), up to 50 per
  call, and return `cursor` and `mightHaveMore`. Each payload carries
  `timestamp`, `baseTransactionNumber`, `payloadFormat` and `actionMetadata`
  (who and what made the change).
- Number payloads with a per-hook, strictly increasing transaction number so
  receivers can drop what they have already processed.
- Expire token-created hooks after 7 days unless refreshed (listing payloads
  also refreshes). Keep metadata and payloads readable for 7 days after.
- Retry failed pings (no answer, over 25 seconds, or not `200`/`204`) up to 13
  times with exponential backoff from 10 seconds, about a day in total, then
  disable notifications. **Keep generating payloads** while notifications are
  off, so the receiver can catch up.

---

## Recognisable markers

1. `{tableIdOrName}` — names and IDs interchangeable in one path segment.
2. Records as `{ id, createdTime, fields }` with empty fields omitted.
3. `performUpsert.fieldsToMergeOn` with `createdRecords` / `updatedRecords`.
4. `filterByFormula` and `view` — the product's own query tools in the API.
5. Webhooks that ping, then `list webhook payloads` by `cursor`.

---

## Do not copy

- **Two error shapes.** `{"error": "NOT_FOUND"}` is a string;
  everything else is `{"error": {"type", "message"}}`. Use the object form
  everywhere.
- **`403` for "not found".** `INVALID_PERMISSIONS_OR_MODEL_NOT_FOUND` hides
  existence, which is reasonable, but pick `404` for that and keep `403` for
  "exists, and you may not".
- **Omitting `false` and `""`.** A checkbox that is unchecked and a checkbox
  you did not ask for look the same. Return explicit `null` or `false`.
- **A fixed 30-second penalty with no `Retry-After`.** The rate-limit page
  names no header. Send `Retry-After` so clients do not have to hard-code a
  number from your docs.
- **`v0`, forever.** A zero version reads as "unstable" and gives you nowhere
  to go below. Start at `v1`.
- **Webhooks that expire after 7 days unless refreshed.** It bounds abandoned
  hooks, but every integration now needs a cron job. Disable on sustained
  delivery failure instead.

---

## Sources

Airtable developer documentation, read 2026-12-29:
[Introduction](https://airtable.com/developers/web/api/introduction) ·
[Errors](https://airtable.com/developers/web/api/errors) ·
[Rate limits](https://airtable.com/developers/web/api/rate-limits) ·
[List records](https://airtable.com/developers/web/api/list-records) ·
[Create records](https://airtable.com/developers/web/api/create-records) ·
[Update multiple records](https://airtable.com/developers/web/api/update-multiple-records) ·
[Webhooks overview](https://airtable.com/developers/web/api/webhooks-overview) ·
[List webhook payloads](https://airtable.com/developers/web/api/list-webhook-payloads)

Not verified: ID prefixes (the pages read do not document `app`/`tbl`/`fld`/
`rec` formats, so none are claimed here); the maximum number of records per
write request; authentication details (the introduction page does not cover
them); the `createdTime` example value above is a placeholder in the
documented ISO format. These pages render client-side and were read through a
summarising fetch, so quotations are short. Nothing here was checked against
the live API.
