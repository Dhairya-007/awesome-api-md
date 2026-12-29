# API.md — Postmark style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Postmark's email
> API.
>
> **Pick this style when** your API does one job for developers who want to
> integrate it in an afternoon — send a thing, find out what happened to it —
> and you would rather have a small, flat, predictable surface with a
> numbered error list than a sprawling resource model.
>
> **Do not pick it when** you need cursor pagination over large histories or
> signed webhooks. Postmark caps searches at 10,000 results and does not sign
> its callbacks.

## Identity in one line

Two token headers for two privilege levels, PascalCase JSON in both
directions, every response carrying an `ErrorCode` (zero on success), and
a `MessageStream` on every send so different kinds of mail are kept apart.

---

## Rules

### Take this: an error code on every response, including success

The single best idea in this API.

- Return the same two fields whether the call worked or not:

  ```jsonc
  // 200
  { "To": "a@example.com", "SubmittedAt": "<timestamp>", "MessageID": "<id>",
    "ErrorCode": 0, "Message": "OK" }

  // 422
  { "ErrorCode": 300, "Message": "<what failed validation>" }
  ```

- `ErrorCode: 0` means success. A client checks one integer and never has to
  ask whether a field is missing because of an error or because of a bug.
- Echo the code in a header too — `X-PM-ApiErrorCode` — so it is visible in
  logs and proxies that drop bodies.
- Keep the codes small, stable and documented in one table. A sample of
  Postmark's:

  | `ErrorCode` | Status | Meaning |
  |---|---|---|
  | `10` | `401` | Missing or invalid token, or the wrong token type for this endpoint |
  | `11` | `422` | Several errors; see the `Errors` property |
  | `100` | `503` | Offline for maintenance |
  | `101` | `500` | Unexpected error; the response includes an Error ID for support |
  | `300` | `422` | Send validation failed — no recipients, bad address, no body |
  | `402` | `422` | Invalid JSON |
  | `403` | `422` | Invalid request field(s) |
  | `406` | `422` | **Inactive recipient** |
  | `410` | `422` | More than 500 messages in one batch |
  | `411` | `422` | Attachment file type not allowed |
  | `1480` | `422` | Sending not authorised from this IP address |

- Use `422` for "well-formed but not acceptable," and let the code say which
  rule failed.

### Take this: two tokens, two headers, two blast radii

- Requests that need server-level privileges use `X-Postmark-Server-Token`;
  requests that need account-level privileges use
  `X-Postmark-Account-Token`. Sending is server-level: `/email` requires the
  server token.
- A wrong or missing header is `401` with `ErrorCode 10`, which also covers
  "wrong token type for the endpoint." A leaked server token cannot create
  servers.
- Offer a test token: `X-Postmark-Server-Token: POSTMARK_API_TEST` accepts and
  validates requests without delivering them. Integration tests then run
  against the real API with no side effects.
- Header names and values are case-insensitive. HTTPS only.

### Take this: separate streams for separate kinds of traffic

- Route every message through a **message stream** with `MessageStream`.
  Searches filter by `messagestream` and default to `outbound`, the
  transactional stream.
- Make the stream a unit of settings and reporting, so that different kinds of
  traffic — password resets and newsletters — can be kept apart.

### Sending

- `POST /email` for one message, `POST /email/batch` for up to 500 (50 MB total,
  10 MB for a single message; both `413` beyond).
- Require `Accept: application/json` and `Content-Type: application/json`; `415`
  if they are missing.
- Fields are flat and named after what a mail client shows: `From`, `To`, `Cc`,
  `Subject`, `HtmlBody`, `TextBody`, `Tag`, `TrackOpens`, `MessageStream`,
  `Metadata`, `Headers`, `Attachments`.
- `Metadata` is a caller-owned map that is searchable later (`metadata_<key>`
  on the search endpoint, one key at a time).
- A batch returns **an array in request order**, one result per message with the
  same fields as a single send, under a `200` — even when some messages fail.
  Clients must check each `ErrorCode`.

### Take this: suppression as a visible, reversible state

- When a recipient hard-bounces or complains, mark the address **inactive** and
  refuse later sends to it with `406 Inactive recipient`. Protecting the
  sender's reputation is the API's job, not the caller's.
- Expose why: a bounce has `ID`, `Type`, `TypeCode`, `Name`, `MessageID`,
  `BouncedAt`, `Inactive` (did this deactivate the address?) and `CanActivate`
  (may you reverse it?).
- Let callers reverse it where it is safe: `PUT /bounces/{bounceid}/activate`.
- Give bounce types both a name and a number: `HardBounce` (1), `Transient`
  (2), `SoftBounce` (4096), `SpamComplaint` (100001), `ManuallyDeactivated`
  (100002), `DMARCPolicy` (100009) and others.

### Searching history

- `GET /messages/outbound` with required `count` (max 500) and `offset`, and
  `count + offset` capped at 10,000. The response has `TotalCount` and
  `Messages`.
- Filter by what support staff actually search for: `recipient`, `fromemail`,
  `tag`, `subject`, `status` (`queued`, `sent`), `fromdate`/`todate`, and
  `metadata_<key>`.
- When the cap bites, tell people to narrow by date, as Postmark does.

### Webhooks

- Offer webhooks for delivery, bounce, spam complaint, open, click,
  subscription change and inbound mail. Events carry a `RecordType` such as
  `Delivery` or `Bounce`.
- Only `200` is success. Retry `5xx`, `408`, `429` and network failures at 1, 5,
  10, 10, 10 and 15 minutes, then stop. Treat other `4xx` as permanent and drop
  the event. Follow up to 10 redirects.

---

## Recognisable markers

1. `X-Postmark-Server-Token` and `X-Postmark-Account-Token`.
2. `"ErrorCode": 0, "Message": "OK"` on a successful send.
3. PascalCase fields: `HtmlBody`, `TextBody`, `MessageStream`, `SubmittedAt`.
4. `406 Inactive recipient` for suppressed addresses.
5. `POSTMARK_API_TEST` as a no-delivery token.

---

## Do not copy

- **Error codes that look like HTTP statuses.** `ErrorCode 403` and `406` arrive
  under HTTP `422`, while HTTP `403` and `406` mean something else entirely.
  Start your codes where they cannot be mistaken for statuses.
- **Unsigned webhooks.** "Postmark does not currently support HMAC webhook
  signature verification"; the options are basic auth in the URL and an IP
  allowlist. Sign the body with a timestamped HMAC (see `standard-webhooks`).
- **Eastern Time in query parameters.** Search dates are interpreted in US
  Eastern Time. Accept ISO 8601 with an offset, and default to UTC.
- **Offset search with a 10,000 cap.** Clients cannot walk a large history at
  all. Offer a cursor or an export.
- **`200` for a batch that partly failed.** Return `207`, or a top-level count
  of failures, so a client that only checks the status does not lose mail.
- **A rate limit without numbers.** `429` means "you are exceeding acceptable
  use," and no figure is published. Publish one, and send remaining-quota
  headers.

---

## Sources

Postmark developer documentation, read 2026-12-29:
[API overview](https://postmarkapp.com/developer/api/overview) ·
[Email API](https://postmarkapp.com/developer/api/email-api) ·
[Messages API](https://postmarkapp.com/developer/api/messages-api) ·
[Bounce API](https://postmarkapp.com/developer/api/bounce-api) ·
[webhooks overview](https://postmarkapp.com/developer/webhooks/webhooks-overview)

Not verified: the path `/messages/outbound` for outbound search (the Messages
page's parameters were read, the path was not quoted); the exact `RecordType`
strings beyond `Delivery` and `Bounce`; the format of `SubmittedAt`; how
streams other than `outbound` are named; whether a webhook request carries one
event or several; and any per-account rate-limit figures. The example
bodies are assembled from documented fields.
