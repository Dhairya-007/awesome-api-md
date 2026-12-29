# API.md — Trello style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Trello's REST API.
>
> **Pick this style when** your data is a strict containment tree (board → list
> → card) that clients mostly want to load in one go, when every change should
> leave an audit record, and when product limits on object counts are part of
> the contract rather than a surprise.
>
> **Do not pick it when** credentials must stay out of URLs or when you need
> precise status codes. Trello's authentication and its `401` are exactly the
> parts to leave behind.

## Identity in one line

Short `/1/` paths, nested resources reachable by path *or* by query parameter,
`fields=` on everything, an `actions` log as the history of every object, and
`since`/`before` paging on time-ordered IDs.

---

## Rules

### URLs and identifiers

- Single-digit version prefix: `https://api.trello.com/1/boards/{id}`.
- Use **time-ordered IDs** (Trello uses 24-hex Mongo ObjectIds such as
  `5b6893f01cb3228998cf629e`). A creation time recoverable from the ID lets
  the ID itself act as a paging cursor — see below.
- Accept a short human handle wherever an ID goes: cards take
  `[card id or shortlink]` in the path.
- Give the caller an alias for themselves: `/1/members/me/boards`, where `me`
  resolves from the token. No client should need to look up its own ID first.
- Name foreign keys `id` + type: `idBoard`, `idList`, `idOrganization`,
  `idMemberCreator`, `idModel`. List-valued ones are plural: `idMembers`.
- Always return `id`, even when `fields=` did not ask for it.

### Shape the response from the query string

- Every read takes `fields=` as a comma-separated whitelist:
  `GET /1/members/me/boards?fields=name,url`.
- Expose children **two ways** — as their own path and as a query parameter on
  the parent — so a client can fetch a whole subtree in one request:

  ```http
  GET /1/boards/{boardId}/cards
  GET /1/boards/{boardId}/?cards=all
  ```

- Prefix nested options with the child's name, so options for several
  children can share one URL: `actions=addAttachmentToCard&actions_limit=2&
  action_fields=idMemberCreator&action_memberCreator_fields=fullName`.
- Filter child collections by named state rather than by query language:
  `?boards=open`, `closed`, `members`, `organization`; `cards?filter=visible`.
- Tell clients, in the rate-limit docs, to use these nested routes rather than
  iterate `GET /1/cards/{id}` — the API's shape is the main defence against
  N+1 traffic.

### Actions: history as a resource

- Record every change as an **Action** with a `type` (`createCard`,
  `updateCard`, `commentCard`, `addMemberToBoard`, `moveCardToBoard`...), an
  `idMemberCreator`, a `date`, and a `data` object naming the models involved:

  ```json
  {
    "id": "51f9424bcd6e040f3c002412",
    "idMemberCreator": "4fc78a59a885233f4b349bd9",
    "type": "voteOnCard",
    "date": "2013-07-31T16:58:51.949Z",
    "data": {
      "board": { "id": "4d5ea62fd76aa1136000000c", "name": "Trello Development" },
      "card":  { "id": "51a79e72dbb7e23c7c003778", "name": "Webhooks", "idShort": 1458 },
      "voted": true
    }
  }
  ```

- Store comments as actions too (`commentCard`), so the history and the
  discussion are one timeline.
- Serve actions under any object they touched: `/1/boards/{id}/actions`,
  `/1/cards/{id}/actions`, with `filter=` taking a list of action types
  (`commentCard,updateCard:idList`).

### Pagination

- Cap long lists at 1,000 items per request; default action pages to 50
  (`limit`, 0–1000).
- Page by **creation time**, not offset: `since` and `before` take an ISO 8601
  date **or an object ID**, from which the server derives the date. To walk
  backwards, pass the last item's ID as `before`.

  ```http
  GET /1/boards/{id}/actions?before=54a1b73f030916211e718516&limit=1000
  ```

- Explain why: lists gain and lose members while you page; a time boundary is
  stable where an offset is not.

### Product limits in the API

- Publish per-container limits as data on the container:

  ```json
  "limits": {
    "cards": {
      "openPerBoard":  { "status": "ok", "disableAt": 5000, "warnAt": 4500 },
      "totalPerBoard": { "status": "ok", "disableAt": 2000000, "warnAt": 1800000 }
    }
  }
  ```

- `status` moves `ok` → `warn` (past `warnAt`) → `disabled` (past
  `disableAt`, with a `count` field added); `maxExceeded` marks containers that
  were over the limit before it existed. Fetch them with `?fields=limits`.
- Integrations are told to respect `disableAt` themselves. A limit a client can
  read ahead of time is one it can design for.

### Status codes and errors

| Status | Trello's meaning |
|---|---|
| `200` | Everything worked |
| `400` | Required fields missing or invalid |
| `401` | Bad or missing credentials, **or** no permission |
| `403` | Not allowed in this case — e.g. too many checklists |
| `404` | No such route, model or nested resource |
| `409` | The request does not match current state |
| `429` | Rate limited |
| `449` | Sub-request failed: not every part of the request was processed |
| `503` | Something we depend on is down |
| `504` | The `GET` exceeded the 30-second time limit |

- Give machine-readable failures an upper-snake `error` code beside the
  `message`:

  ```json
  { "error": "API_TOKEN_LIMIT_EXCEEDED", "message": "Rate limit exceeded" }
  ```

  Documented codes include `API_KEY_LIMIT_EXCEEDED`,
  `API_TOKEN_DB_LIMIT_EXCEEDED` (too much database time) and
  `API_TOO_MANY_CARDS_REQUESTED` (response too large).

### Rate limits

- Limit per API key (300 requests per 10 s) **and** per token (100 per 10 s),
  with tighter limits on people-search routes (`/1/members`: 100 per 900 s).
- Report both buckets on every response, interval included:

  ```http
  x-rate-limit-api-token-interval-ms: 10000
  x-rate-limit-api-token-max: 100
  x-rate-limit-api-token-remaining: 99
  x-rate-limit-api-key-interval-ms: 10000
  x-rate-limit-api-key-max: 300
  x-rate-limit-api-key-remaining: 299
  ```

- Punish retry storms: after 200 `429`s on a key, Trello returns `429` for the
  rest of that 10-second window.

### Webhooks

- Register with `callbackURL`, `idModel` (any object actions apply to) and a
  `description`. Before creating the hook, send `HEAD` to the URL and refuse if
  it does not return `200`.
- Deliver `action`, `model` (the watched object, updated) and `webhook` in
  every body.
- Sign with `X-Trello-Webhook`: base64 of an HMAC-SHA1 over **the body
  concatenated with the callback URL** exactly as registered, keyed by the app
  secret.
- Retry three times, after 30, 60 and 120 seconds.
- Let receivers unsubscribe by answering **`410 Gone`**. Delete hooks when their
  token is revoked; disable them after 30 days *and* over 1,000 consecutive
  failures.

---

## Recognisable markers

1. `?cards=all` on a board as an alternative to `/boards/{id}/cards`.
2. An `actions` timeline with typed entries such as `updateCard:idList`.
3. `since` / `before` accepting either a date or an object ID.
4. `idBoard`, `idList`, `idMemberCreator` — `id`-prefixed foreign keys.
5. `limits` objects with `warnAt` / `disableAt` / `status`.

---

## Do not copy

- **`key` and `token` in the query string.** `?key={yourKey}&token={yourToken}`
  puts a credential that can "read and write for your entire Trello account"
  into every log and browser history. Trello's newer OAuth 2.0 path uses
  `Authorization: Bearer`; start there.
- **`401` for "no permission".** Trello's table folds missing credentials and
  missing permission into one status. Use `401` for identity, `403` for
  authority.
- **`449 Sub-Request Failed`.** A non-standard status (it originated as a
  Microsoft extension) that generic clients do not understand. Use `207` with a
  per-item body, or fail the whole request.
- **Singular and plural routes for the same resource.** `/1/members/me` and
  `/1/member/me` both work. Two spellings double the surface to document and
  test. Pick plural.
- **HMAC-SHA1 over body plus URL.** SHA-1 is deprecated for new designs, and
  folding the URL into the signed text breaks verification behind any proxy
  that rewrites it. Use HMAC-SHA256 over a timestamp and the raw body.
- **Pagination tied to the ID format.** Paging by ObjectId time works because of
  a storage choice. Return an opaque cursor so you can change storage later.
- **Inconsistent nested parameter prefixes** (`actions_limit` but
  `action_fields`). Pick one prefix per child.

---

## Sources

Atlassian developer documentation for Trello, read 2026-12-29:
[API introduction (auth, `me`, routes, paging, actions)](https://developer.atlassian.com/cloud/trello/guides/rest-api/api-introduction/) ·
[Nested resources](https://developer.atlassian.com/cloud/trello/guides/rest-api/nested-resources/) ·
[Status codes](https://developer.atlassian.com/cloud/trello/guides/rest-api/status-codes/) ·
[Rate limits](https://developer.atlassian.com/cloud/trello/guides/rest-api/rate-limits/) ·
[Limits](https://developer.atlassian.com/cloud/trello/guides/rest-api/limits/) ·
[Webhooks](https://developer.atlassian.com/cloud/trello/guides/rest-api/webhooks/)

Not verified: the error body for ordinary `400`/`404` failures (only the
rate-limit and response-size bodies are documented on these pages); whether
any endpoint other than actions supports `before`/`since`; the shortlink
format. The note that `449` came from Microsoft is general knowledge, not from
Trello's docs. Nothing here was checked against the live API.
