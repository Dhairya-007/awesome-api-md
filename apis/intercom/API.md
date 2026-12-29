# API.md — Intercom style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Intercom REST API.
>
> **Pick this style when** third-party apps install into many customer
> workspaces, each app needs its own pinned version that it can test before
> switching, and webhooks are as important to integrators as the REST surface.
>
> **Do not pick it when** you need a single timestamp convention or strictly
> typed numbers — Intercom has scars in both places.

## Identity in one line

`api.intercom.io` with an `Intercom-Version` header that overrides a per-app
default, a `type` on every object, `error.list` errors with snake_case codes,
`pages.next.starting_after` cursors, and rate limits counted in 10-second
slices.

---

## Rules

### Versioning: per app, overridable per request

- Store a **default API version on each app** (chosen in the developer hub),
  and let any request override it with a header:

  ```http
  Intercom-Version: 2.10
  ```

- The header wins over the app setting. That lets a team ship code that sends
  the new version, confirm it in production, then flip the app setting and
  drop the header — the documented migration path.
- Echo the version used in the response's `Intercom-Version` header, so a
  client can confirm what it got.
- Reject an unknown version, or a resource not available in that version, with
  the code `intercom_version_invalid`.
- For OAuth apps, the app's version applies to **every** customer's token,
  including tokens granted before the change.
- Allow rollback: switching an app back to an older version is supported.
- When a security fix forces a change, make it in the new version and, where
  possible, only alter values (not shapes) in old versions.

### Objects

- Every object, list and error carries `type`: `"contact"`, `"company"`,
  `"pages"`, `"error.list"`, `"notification_event"`. Clients dispatch on it,
  including inside webhook payloads (`data.item.type`).
- Resolve ambiguous lookups honestly: if an email matches several users,
  return `409` and ask for the more specific `user_id`.

### Pagination

- Lists return their items in `data` beside a `pages` object:

  ```json
  {
    "data": [ ],
    "pages": {
      "type": "pages",
      "next": { "page": 11, "starting_after": "Wy0xLCI2NWU3NGYyYmY2ZGFhMTcwNTA1NTE1MGYiLDld" },
      "page": 10,
      "per_page": 5,
      "total_pages": 11
    }
  }
  ```

- Request with `per_page`; continue by passing `pages.next.starting_after` as
  `starting_after`. **No `pages.next` means the end.**
- The cursor is opaque. Do not let it be confused with an object ID.

### Errors

- Return an error list with a request ID and one or more typed errors:

  ```json
  {
    "type": "error.list",
    "request_id": "f93ecfa8-d08a-4325-8694-89aeb89c8f85",
    "errors": [
      { "code": "not_found", "message": "No such user_id[314159]" },
      { "code": "not_found", "message": "No such email[pi@example.org]" }
    ]
  }
  ```

- `code` qualifies the HTTP status and is the field to branch on; `message` is
  optional; `data` carries extras such as `required_permissions` on a `403
  action_forbidden`.
- Publish the full code list and promise it will only grow. Intercom's
  includes `parameter_invalid`, `type_mismatch`, `not_found`,
  `action_forbidden`, `api_plan_restricted`, `rate_limit_exceeded`,
  `token_not_found`, `token_suspended`, `missing_authorization`,
  `media_type_not_acceptable` and `intercom_version_invalid`.
- Distinguish credential failures precisely: `unauthorized` (invalid or
  revoked), `token_not_found`, `token_unauthorized` (exists, not allowed
  here), `token_suspended` (workspace or app suspended),
  `missing_authorization` (nothing sent).
- Status codes:

  | Status | Meaning |
  |---|---|
  | `400` | Malformed data, or a body that is not JSON (`parameter_invalid`) |
  | `401` | Not authorised, or no key |
  | `403` | Not allowed; `api_plan_restricted` if the plan lacks the feature |
  | `404` | Not found, or the method is not supported on this path |
  | `406` | `Accept` missing or not a type the endpoint returns |
  | `409` | Conflicting data, e.g. several users with one email |
  | `422` | Well-formed but invalid |
  | `429` | Rate limit reached, or the server is overloaded |
  | `5xx` | Momentary; retry once |

### Rate limits

- Express the limit per minute, **enforce it per 10-second window** (the
  per-minute figure divided by six), so a client cannot spend a minute's budget
  in one second:

  ```http
  X-RateLimit-Limit: 167
  X-RateLimit-Remaining: 166
  X-RateLimit-Reset: 1487332510
  ```

  `X-RateLimit-Reset` is the Unix time the window ends.
- Apply an app limit and a workspace limit together; `X-RateLimit-Remaining`
  hits `0` when either is exhausted.
- On `429`, use `rate_limit_exceeded` with a message naming the limit
  (`Exceeded rate limit of 167 in 10_seconds`). Add `Retry-After` where the
  limit is on one resource (a conversation receiving parts too fast).
- Separate private apps (one shared limit per workspace) from public apps (a
  limit per app) so a busy marketplace app cannot starve a customer's own
  scripts.

### Webhooks

- Subscriptions belong to the **app**, not a workspace: one subscription
  receives events from every workspace that installed the app.
- Deliver a notification envelope:

  ```json
  {
    "type": "notification_event",
    "topic": "company.created",
    "id": "notif_ccd8a4d0-f965-11e3-a367-c779cae3e1b3",
    "app_id": "a86dr8yl",
    "created_at": 1392731331,
    "delivery_attempts": 1,
    "first_sent_at": 1392731392,
    "data": { "item": { "type": "company", "id": "531ee472cce572a6ec000006" } }
  }
  ```

  `delivery_attempts` and `first_sent_at` tell the receiver it is looking at a
  retry and how late it is.
- Give the receiver 5 seconds. Let its status code steer delivery: `2xx`
  delivered; **`410` disables the subscription**; `429` throttles the whole
  subscription (1 minute up to 2 hours, then drop); other errors retry after
  1 minute.
- Suspend a subscription after seven days of errors and show it in the
  developer hub.

---

## Recognisable markers

1. `Intercom-Version` header overriding a per-app default version.
2. `"type"` on every object, including `"type": "pages"` and `"error.list"`.
3. `pages.next.starting_after`.
4. `X-RateLimit-Limit: 167` — a per-minute limit sliced into 10-second windows.
5. `notification_event` with `topic`, `delivery_attempts` and `data.item`.

---

## Do not copy

- **HMAC-SHA1 webhook signatures.** `X-Hub-Signature: sha1=...` over the body,
  keyed by the app's `client_secret`. SHA-1 is a poor choice for new designs,
  the OAuth client secret should not double as a signing key, and there is no
  timestamp to stop replays. Use HMAC-SHA256 with a dedicated secret over a
  timestamp and the body.
- **Numbers as strings.** The pagination example returns `"per_page": "5"`
  beside an integer `page`. Emit numbers as numbers.
- **Unix seconds in payloads** (`"created_at": 1392731331`). Use ISO 8601.
- **`404` for "method not supported".** Use `405` with an `Allow` header.
- **Three codes for one problem.** `parameter_not_found`,
  `parameter_missing` and `missing_parameter` all mean "a required parameter
  was not supplied". Keep one.
- **Rate-limit headers missing from some `429`s**, and `Intercom-Version`
  missing from authentication errors. Send the same diagnostic headers on
  every response.

---

## Sources

Intercom developer documentation, read 2026-12-29:
[Update your API version](https://developers.intercom.com/docs/build-an-integration/learn-more/rest-apis/update-your-api-version) ·
[HTTP responses](https://developers.intercom.com/docs/references/rest-api/errors/http-responses) ·
[Error objects](https://developers.intercom.com/docs/references/rest-api/errors/error-objects) ·
[Error codes](https://developers.intercom.com/docs/references/rest-api/errors/error-codes) ·
[Rate limiting](https://developers.intercom.com/docs/references/rest-api/errors/rate-limiting) ·
[Pagination tutorial](https://developers.intercom.com/docs/build-an-integration/learn-more/rest-apis/pagination-cursor) ·
[Webhook notifications](https://developers.intercom.com/docs/webhooks/webhook-notifications) ·
[Webhook models, v2.5 reference (envelope, response handling, signing)](https://developers.intercom.com/docs/references/2.5/webhooks/webhook-models)

Not verified: the pagination example in the tutorial shows `"per_page": "5"`
as a string; the example above normalises it to a number and *Do not copy*
calls it out. The webhook-models page read is the v2.5 reference — the
current version's page may differ, and the newer notifications page describes
a seven-day suspension rather than v2.5's "mark as failed after the 2nd
retry". The search API's request-body pagination was not read. Nothing here
was checked against the live API.
