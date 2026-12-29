# API.md — Twilio Segment style (Tracking API and Public API)

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Segment's two HTTP
> APIs: the Tracking API that ingests events, and the Public API that manages a
> workspace.
>
> **Pick this style when** you ingest high-volume events from many clients
> whose clocks and networks you do not control, or when you need a management
> API with one predictable envelope and opt-in alpha and beta versions.
>
> **Do not pick it when** a caller must know that a write was accepted for
> good. The Tracking API answers `200` before deciding.

## Identity in one line

Six fixed event verbs (`identify`, `track`, `page`, `screen`, `group`,
`alias`) plus `batch`, each event carrying a client `messageId` and client
timestamps that the server corrects for clock skew; and, for management,
`{"data": …}` or `{"errors": […]}`, never both, with versions chosen by
`Accept` media type.

---

## Rules

### Tracking API: a closed set of verbs

- Accept events at one endpoint per verb under a versioned base:

  ```text
  POST https://api.segment.io/v1/identify
  POST https://api.segment.io/v1/track
  POST https://api.segment.io/v1/page
  POST https://api.segment.io/v1/screen
  POST https://api.segment.io/v1/group
  POST https://api.segment.io/v1/alias
  POST https://api.segment.io/v1/batch
  ```

- Keep the verb set small and fixed. Everything else is a `track` with a
  different `event` name and `properties`.
- Require an identity on every call: a `userId` or an `anonymousId`. Reject
  a call with neither (`no_user_anon_id`).
- Require the fields that make each verb meaningful: `event` for `track`,
  `groupId` for `group`, `previousId` for `alias`.
- Serve regional ingestion on its own host (`events.eu1.segmentapis.com`), and
  say what happens on the wrong one.

### Common fields on every event

- Give every event the same envelope: `type`, `userId`, `anonymousId`,
  `messageId`, `timestamp`, `sentAt`, `receivedAt`, `context`, `integrations`,
  `version`.

  ```json
  {
    "type": "track",
    "userId": "019mr8mf4r",
    "event": "Order Completed",
    "properties": { "revenue": 39.95 },
    "messageId": "ajs-f8ca1e4de5024d9430b3928bd8ac6b96",
    "timestamp": "2026-12-29T10:15:00.000Z",
    "context": { "ip": "8.8.8.8", "locale": "en-US", "library": { "name": "analytics-node", "version": "3.0.0" } },
    "integrations": { "All": true, "Salesforce": false }
  }
  ```

- Keep facts about the call (`context`: `ip`, `library`, `userAgent`,
  `locale`, `device`, `os`, `page`, …) apart from facts about the user
  (`traits`) and the event (`properties`).
- Write every timestamp as ISO 8601 in UTC.

### Take this: client message IDs make ingestion idempotent

- Let the client stamp each event with a `messageId` and deduplicate on it.
  Libraries add one automatically; hand-built payloads should use unique values
  under 100 characters.
- This is the same idea as an idempotency key, moved into the payload: a
  client that retries a batch cannot double-count events.

### Take this: correct the client's clock, keep its order

- Carry three times: when the event happened on the device
  (`originalTimestamp`), when the device sent it (`sentAt`), and when the
  server got it (`receivedAt`). Compute the stored time as:

  ```text
  timestamp = receivedAt - (sentAt - originalTimestamp)
  ```

- A device whose clock is an hour wrong still produces correctly ordered
  events, because only the difference between two of its own readings is used.
- If the caller sends no `timestamp`, use server time. Accept explicit
  historical timestamps for imports.

### Routing is part of the event

- Let each event say where it may go: `integrations` is "a dictionary of
  destination names", with `All` as the default for any destination not named.
- Make destinations opt-out: a destination not set to `false` receives the
  event if it can accept it. Default noisy or rate-limited ones off
  (`"Salesforce": false`).

### Ingestion limits

- Cap one event at 32 KB, a batch at 500 KB and 2,500 events.
- Recommend a ceiling (1,000 requests per second per workspace); beyond it,
  queue or reject with `429`, and send `Retry-After` and `X-RateLimit-Reset`
  with the seconds to wait.
- Return `400` for oversized payloads and invalid JSON.

### Tracking authentication

- Identify the source with a **write key**, which may be public: in the JSON
  body as `writeKey`, or as the Basic-auth username with an empty password.
  Clients that can keep a secret send an OAuth bearer token as well.

### Public API: one envelope, never both

- Wrap every success in `data` and every failure in `errors`, and promise that
  "responses will never contain both data and error keys":

  ```json
  { "data": { "warehouse": { "id": "4w5kMU6vycSjfjt87k3pZB", "workspaceId": "3i5paCz7b2MaaA8Wi7xXwe", "enabled": true } } }
  ```

  ```json
  {
    "errors": [
      { "type": "input-validation", "message": "\"metadataId\" is required", "field": "warehouse.metadataId" },
      { "type": "input-validation", "message": "\"settings\" is required", "field": "warehouse.settings" }
    ]
  }
  ```

- Return **all** validation errors at once, each with the dotted `field` path,
  so a form can mark every bad input in one round trip.
- Shape each error as `type` (required), optional `message`, `field` and
  `data`.
- Use `422` for validation failures, `413` for oversized bodies
  (`PayloadLimitError`, limit 25 MB), `409` for conflicts.
- Serve each region on its own host (`api.segmentapis.com`,
  `eu1.api.segmentapis.com`), HTTPS only on port 443, with
  `Authorization: Bearer $TOKEN`; a separate token per workspace.

### Public API: pagination as an object

- Take pagination as one object, in the query or the body:
  `?pagination.count=3&pagination.cursor=Mw%3D%3D` or
  `{"pagination": {"count": 3, "cursor": "Mw=="}}`. `count` is 1 to 1000,
  default 200.
- Return it inside `data`:

  ```json
  { "data": { "warehouses": [], "pagination": { "current": "MA==", "next": "Mw==", "previous": null, "totalEntries": 20 } } }
  ```

### Take this: versions as media types, with maturity levels

- Let a caller opt into an unstable version per request through `Accept`:
  `application/vnd.segment.alpha+json` or `application/vnd.segment.beta+json`.
- Tag each endpoint with the versions it supports, and let stable, beta and
  alpha versions coexist.
- Ship backwards-incompatible changes as new endpoint versions rather than in
  place.

### Public API: rate-limit errors that explain themselves

- Answer `429` with the numbers in the body and in headers:
  `data.msBeforeNext`, `data.remainingPoints` (`X-RateLimit-Remaining`) and
  `data.consumedPoints` (`X-RateLimit-Consumed`).
- Distinguish a token-level limit from an endpoint quota: a token-level `429`
  always has `Retry-After` and only `msBeforeNext`. Tell clients to prefer
  `Retry-After` over their own schedule.

---

## Recognisable markers

1. `POST /v1/track`, `/identify`, `/page`, `/screen`, `/group`, `/alias`, `/batch`.
2. `userId` or `anonymousId`, plus a client `messageId`, on every event.
3. `timestamp = receivedAt - (sentAt - originalTimestamp)`.
4. `{"data": …}` or `{"errors": [{"type", "message", "field"}]}`.
5. `Accept: application/vnd.segment.beta+json`.

---

## Do not copy

- **`200` for events that are later dropped.** The Tracking API returns `200`
  "for most requests, even when events are later rejected", for example a batch
  over 2,500 events; the failure shows only in the Debugger. Validate what you
  can synchronously and return `400`, or `202` with a way to find out.
- **A silent wrong region.** EU workspaces sending to the default endpoint "may
  see no errors", but "your events will not appear". Reject a write key on the
  wrong region.
- **An unversioned call can land on alpha.** Without an `Accept` version, a call
  goes to the stable version, else beta, else alpha. A default must never be
  less stable than what the caller asked for; return `404` or require the
  header.
- **Three spellings of error `type`.** `input-validation` (kebab-case),
  `RequestError` and `PayloadLimitError` (PascalCase) in one API. Use one
  closed enum in one case.
- **A credential in the request body.** `writeKey` in JSON ends up in request
  logs and payload archives. Keep credentials in headers.
- **Docs that misspell their own field.** The clock-skew formula is written
  with `originalTimeStamp`; the field is `originalTimestamp`.

---

## Sources

Segment documentation (Twilio-hosted docs and the Public API reference), read
2026-12-29:
[HTTP Tracking API](https://www.twilio.com/docs/segment/connections/sources/catalog/libraries/server/http-api) ·
[Spec: common fields](https://www.twilio.com/docs/segment/connections/spec/common) ·
[Public API overview](https://www.twilio.com/docs/segment/api/public-api) ·
[Public API: getting started](https://docs.segmentapis.com/tag/Getting-Started/) ·
[error handling](https://docs.segmentapis.com/tag/Error-Handling/) ·
[rate limits](https://docs.segmentapis.com/tag/Rate-Limits/) ·
[payload limits](https://docs.segmentapis.com/tag/Payload-Limits/) ·
[pagination](https://docs.segmentapis.com/tag/Pagination/) ·
[versioning](https://docs.segmentapis.com/tag/Versioning/)

The older `segment.com/docs/...` URLs return `403` to automated clients, so the
Twilio-hosted copies are cited instead.

Not verified: how long `messageId` deduplication lasts; whether the
Tracking API returns a body with its `200`; the exact `context` and
`messageId` values in the example event above, which are illustrative; the
name of the stable `Accept` media type (only `alpha` and `beta` are shown);
and what status a Public API call gets for a version an endpoint does not
offer. Nothing here was tested against the live API.
