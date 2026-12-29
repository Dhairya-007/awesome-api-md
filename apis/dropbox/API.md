# API.md — Dropbox style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Dropbox's API v2.
>
> **Pick this style when** your API is generated from an IDL into many SDKs,
> your domain is full of "one of these cases" values, you move large binary
> payloads alongside small JSON arguments, and clients must keep a local copy
> in sync with yours.
>
> **Do not pick it when** you want HTTP caches, proxies and browsers to
> understand your API. Dropbox deliberately uses HTTP as a transport and
> little else.

## Identity in one line

`POST` for nearly everything, tagged unions with a `.tag` discriminator,
endpoint-specific errors on a single `409` with a prefix-matchable
`error_summary`, and cursors that double as change-feed bookmarks.

---

## Rules

### Take this: tagged unions everywhere

The single best idea in this API.

- Model every "one of these cases" value as an object with a `.tag` key naming
  the case, plus a field named after the case when it carries data:

  ```jsonc
  { ".tag": "home" }
  { ".tag": "root", "root": "7" }
  { ".tag": "namespace_id", "namespace_id": "2" }
  ```

- Use the same shape for arguments, results and errors. A client generated from
  your IDL gets a real sum type in every language, and a hand-written client
  needs one `switch` on `.tag`.
- Prefer a union to a set of mutually exclusive optional fields. Unions make
  "exactly one of" a property of the type rather than a sentence in the docs.

### Take this: one status for "your call failed in a documented way"

- Return **`409`** for every endpoint-specific error. Dropbox chose it because
  it "has no specific meaning in the HTTP spec," so proxies and client
  libraries pass it through untouched.
- Reserve the other statuses for what HTTP already means:

  | Status | Meaning | Retry? |
  |---|---|---|
  | `400` | The request itself is malformed | Never — "will not be resolved by retrying" |
  | `401` | Token invalid, expired or under-scoped | No; re-authenticate |
  | `403` | Access denied by account state | Only after the account changes |
  | `409` | Endpoint-specific error, documented per route | Depends on the case |
  | `429` | Too many calls, or too many concurrent writes to one namespace | Yes, after `Retry-After` |
  | `5xx` | Ours | Yes, with exponential backoff, not rapidly |

- The `409` body has three members:

  ```jsonc
  {
    "error_summary": "path/not_found/..",
    "error": { ".tag": "path", "path": { ".tag": "not_found" } },
    "user_message": "<optional text safe to show an end user>"
  }
  ```

- `error` is a union matching the route's documented error type.
- `error_summary` is the union flattened into a slash path, for "simple
  programmatic error handling via prefix matching." Dropbox appends a random
  number of `.` characters on purpose so that nobody can match it exactly.
  **Clients test prefixes, never equality.**
- `user_message` is the only field meant for humans.
- Say what each status means for retries in the docs, as the table above
  does. Most error documentation forgets the one question a client asks.

### Take this: three endpoint shapes, chosen by payload

- **RPC**: `POST`, JSON arguments in the body, JSON result in the body.
- **Upload**: `POST`, JSON arguments in a `Dropbox-API-Arg` header, the raw
  bytes as the body, JSON result in the body.
- **Download**: `GET`, JSON arguments in `Dropbox-API-Arg`, the raw bytes as the
  body, the JSON result in a `Dropbox-API-Result` response header.
- Consider giving binary endpoints their own host, separate from the RPC host
  (`api.dropboxapi.com`), so they can be scaled and rate limited separately.
- Keep `GET` and ETag caching where it earns its keep — on downloads — and
  nowhere else.
- **Make JSON in a header "HTTP header safe"**: escape `0x7F` and every non-ASCII
  character as `\uXXXX`. Python's default `json.dumps` already does this:

  ```text
  Dropbox-API-Arg: {"field": "some_\u00fc\u00f1\u00eec\u00f8d\u00e9_and_\u007f"}
  ```

### Take this: cursors that are also sync bookmarks

- List with a call that returns `entries`, a `cursor` and `has_more`; continue
  with a separate `/continue` call that takes only the cursor, until `has_more`
  is false.
- **Keep the cursor after the last page.** "Folder cursors are pointers to the
  folder at a particular time," so calling `/continue` later returns what
  changed since. One mechanism covers both pagination and sync.
- Offer `get_latest_cursor` so a client that only wants future changes skips the
  initial enumeration.
- Offer a **long-poll** call that takes a cursor and "will simply block until a
  change is detected (or its timeout occurs)," then tells the client to call
  `/continue`.
- When a cursor is too old, fail with a documented `409` `reset` error. The
  client's recovery is spelled out: start a fresh listing.

### Take this: thin webhooks

- A notification says **who** changed, not **what**: the body lists account
  IDs, and the receiver calls `/continue` with its saved cursor to learn the
  rest. The webhook carries no data that can be stale, reordered or replayed
  into a wrong state.
- Verify the endpoint at registration with `GET ?challenge=<value>`; the
  receiver echoes the value as the body with `Content-Type: text/plain` and
  `X-Content-Type-Options: nosniff`. Tell receivers why those headers matter:
  without them, the echo is a reflected-XSS hole.
- Sign each notification with `X-Dropbox-Signature`, the HMAC-SHA256 of the
  body keyed with the app secret.
- Give receivers ten seconds. Retry non-`200`s and timeouts with exponential
  backoff for about ten minutes, then report the failure in the console.
- Disable a webhook that keeps failing, and publish the rule: Dropbox disables
  after more than 35 errors in 10 minutes with a failure rate above 4.5%.

### Tenancy as a header

- Let a request change the root it is scoped to with
  `Dropbox-API-Path-Root`, whose value is a union (`home`, `root`,
  `namespace_id`, as above). A namespace the caller cannot reach returns `422`
  with `error_summary` `no_permission/..`.

---

## Recognisable markers

1. `".tag"` as the discriminator in every union, request and response.
2. `409` with `error_summary` like `path/not_found/..` and its padding dots.
3. `Dropbox-API-Arg` request headers carrying escaped JSON.
4. `/list_folder` then `/list_folder/continue`, and a cursor kept for sync.
5. Webhooks that carry only account IDs, plus a `?challenge=` echo.

---

## Do not copy

- **JSON in headers.** `Dropbox-API-Arg` hits header size limits, needs its own
  escaping rule, and is invisible in most request logs. Put upload arguments
  in a multipart part or in query parameters.
- **A result in a response header.** `Dropbox-API-Result` is lost by any client,
  CDN or browser that keeps only the body. Return metadata from a separate
  call, or in a multipart response.
- **`POST` for reads.** Reads cannot be cached, prefetched or safely retried by
  intermediaries. Use `GET` for anything without side effects.
- **One error status, then another.** The v2 design says endpoint errors are
  always `409`, yet a bad `Dropbox-API-Path-Root` namespace returns `422`.
  Pick a rule and keep it across every header and route.
- **Two generations of IDs in one payload.** Webhook bodies still carry
  `delta.users` (API v1 user IDs) beside `list_folder.accounts` (v2 account
  IDs). Version the webhook so old fields can be removed.
- **Unstated thresholds.** "These thresholds may change" on a rule that turns
  off a customer's integration needs a notification, not a footnote.

---

## Sources

Dropbox documentation, read 2026-12-29:
[error handling](https://docs.dropboxapi.com/dropbox-api/docs/error-handling) ·
[JSON encoding for headers](https://docs.dropboxapi.com/dropbox-api/docs/technical-reference/json-encoding) ·
[detecting changes](https://docs.dropboxapi.com/dropbox-api/docs/detecting-changes) ·
[webhooks](https://docs.dropboxapi.com/dropbox-api/docs/webhooks) ·
[path root header modes](https://docs.dropboxapi.com/dropbox-api/docs/technical-reference/path-root-header-modes) ·
[A preview of the new Dropbox API v2](https://dropbox.tech/developers/a-preview-of-the-new-dropbox-api-v2)
(Dropbox engineering blog, for the three endpoint formats and the reason for
`409`)

Not verified: the main [HTTP reference](https://www.dropbox.com/developers/documentation/http/documentation)
renders in JavaScript and could not be read, so the endpoint-format rules come
from the 2015 v2 preview post and should be checked against it; the
`path/not_found` example error is illustrative of the documented
`error_summary` shape, not quoted; the long-poll timeout and backoff fields;
the names of the two `429` cases; and `Dropbox-API-Select-User` /
`Dropbox-API-Select-Admin` (the team files guide returned 403); and the
content host name (search results name `content.dropboxapi.com`, but no page
read here states it).
