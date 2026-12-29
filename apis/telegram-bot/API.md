# API.md — Telegram Bot API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an API that behaves like Telegram's Bot API.
>
> **Pick this style when** your consumers are hobbyists and small teams writing
> bots in any language, with no SDK, sometimes from a shell script — and the
> API's main job is delivering a stream of events and accepting commands back.
>
> **Do not pick it when** you need resource-oriented HTTP, caching, or
> per-client version pinning. This is RPC over HTTP with one envelope, and it
> changes for everyone at once.

## Identity in one line

`https://api.example.com/bot<token>/methodName`, one `{ "ok": ... }` envelope
for everything, a monotonic `update_id` that doubles as the acknowledgement,
and the same updates available by long poll or by webhook.

---

## Rules

### Take this: one envelope, always

- Every response is a JSON object with a boolean `ok`.

  ```jsonc
  // success
  { "ok": true, "result": { /* the method's return value */ } }

  // failure
  {
    "ok": false,
    "error_code": 429,
    "description": "<human-readable reason>",
    "parameters": { "retry_after": 17 }
  }
  ```

- On success the payload is in `result`. On failure, `description` explains it
  and an integer `error_code` is present.
- Attach **machine-actionable recovery data** to errors in a typed
  `parameters` object rather than in prose. Telegram's `ResponseParameters` has
  exactly two fields, and both tell the client what to do next:
  - `retry_after` — "the number of seconds left to wait before the request can
    be repeated" when flood control trips.
  - `migrate_to_chat_id` — the group has become a supergroup with this new ID;
    retry against it.
- A client then needs one parser for every method, and one branch on `ok`.

### Take this: methods, not resources

- Address operations as **verbs** under the credential:
  `https://api.telegram.org/bot<token>/getMe`, `/sendMessage`, `/getUpdates`.
- Accept `GET` and `POST`, and four parameter encodings: query string,
  `application/x-www-form-urlencoded`, `application/json` (except uploads), and
  `multipart/form-data` (for uploads). The lowest-effort client — a browser
  address bar, `curl` with `-d` — works on day one.
- Method names are case-insensitive. All requests are UTF-8.

### Take this: one ordered stream, two ways to read it

The single best idea in this API.

- Give every event an `update_id` that "start[s] from a certain positive number
  and increase[s] sequentially."
- **Acknowledge by offset.** `getUpdates?offset=N` returns updates from `N`
  onward, and "an update is considered confirmed as soon as getUpdates is
  called with an offset higher than its update_id." There is no separate ack
  call and no per-message receipt; the next poll *is* the ack.
- Long-poll with `timeout` (seconds; the default 0 is short polling, "for
  testing purposes only") and `limit` (1–100, default 100).
- Offer webhooks as the alternative: `setWebhook` with a `url`, and every update
  arrives as an HTTPS POST of one JSON `Update`. Anything other than `2xx` is
  retried.
- Make the two **mutually exclusive**. `getUpdates` "will not work if an
  outgoing webhook is set up." One consumer, one cursor, no split-brain.
- Hold undelivered updates for a stated window — Telegram's is 24 hours — and
  say so.
- Use `update_id` to drop repeats and restore order on the webhook side too.
- Let the consumer filter at the source with `allowed_updates`, and flush a
  backlog with `drop_pending_updates`.

### Take this: a tagged union with exactly one payload

- An `Update` has `update_id` plus a set of optional fields, one per event kind,
  and "at most **one** of the optional fields can be present in any given
  update." The present key is the type tag; a client switches on which key
  exists.

### Take this: webhook hardening that costs one header

- Accept a `secret_token` in `setWebhook` (1–256 characters of `A-Z`, `a-z`,
  `0-9`, `_` and `-`) and echo it in every delivery as
  `X-Telegram-Bot-Api-Secret-Token`. The receiver compares one string.
- Cap concurrency per consumer: `max_connections`, 1–100, default 40.
- Empty `url` removes the webhook. No separate delete call.

### Take this: reply inside the webhook response

- When answering a webhook, the receiver may put a method call in the **response
  body** — the method named in a `method` parameter, the rest as its
  parameters. One round trip instead of two.
- State the cost honestly, as Telegram does: "It's not possible to know that such
  a request was successful or get its result." Offer it for fire-and-forget
  replies only.

### Take this: files by reference

- Give each stored file a `file_id` that can be passed anywhere a file is
  accepted, so re-sending never re-uploads. Accept three inputs for a file
  parameter: an existing `file_id`, an HTTP URL to fetch, or a multipart upload
  (`attach://<file_attach_name>` inside JSON media arrays).
- Separate the **handle** from the **identity**: `file_unique_id` is "supposed to
  be the same over time and for different bots" but "can't be used to download
  or reuse the file." Use one for deduplication and the other for access.
- Downloads go through `getFile`, which returns a `file_path`; the download URL
  is "guaranteed ... valid for at least 1 hour," after which the client calls
  `getFile` again.

### Take this: say how wide your integers are

- Say it once for the whole API: "It is safe to use 32-bit signed integers for
  storing all Integer fields unless otherwise noted."
- Then flag each exception on the field itself: chat and user IDs "may have more
  than 32 significant bits ... but it has at most 52 significant bits, so a
  signed 64-bit integer or double-precision float type is safe." That bound is
  what makes the ID safe in JavaScript.

### Self-hosting

- Publish the server so heavy users can run it themselves. A local Bot API
  server lifts upload limits to 2000 MB and allows plain HTTP, any port and
  any local IP for webhooks.

---

## Recognisable markers

1. The credential as a path segment: `/bot<token>/methodName`.
2. `{ "ok": true, "result": ... }` and `{ "ok": false, "description": ... }`.
3. `getUpdates?offset=` where the next poll acknowledges the last.
4. `ResponseParameters` with `retry_after` and `migrate_to_chat_id`.
5. `X-Telegram-Bot-Api-Secret-Token` on every webhook delivery.

---

## Do not copy

- **The token in the URL.** `bot123456:ABC-.../getMe` ends up in proxy logs,
  browser history and every pasted stack trace. Put credentials in the
  `Authorization` header.
- **`error_code` whose "contents are subject to change in the future."** A code
  that may change is not a code. Promise stability, or do not ship it.
- **No version pinning.** Bot API 10.5 removed the getMe-only fields from
  `User` and changed `getMe`'s return type, for every bot at once. Let a client
  pin a version, or add instead of remove.
- **Retries that "give up after a reasonable number of attempts."** Publish the
  number and the schedule.
- **`GET` for state-changing methods.** `sendMessage` over `GET` is cacheable and
  prefetchable by things that should never send a message. Require `POST` for
  writes.
- **A negative `offset` that forgets.** Passing `-N` fetches the last `N` and
  "all previous updates will be forgotten." Destructive behaviour belongs in
  its own method with a name that says so.

---

## Sources

Telegram documentation, read 2026-12-29:
[Bot API reference](https://core.telegram.org/bots/api) — sections
[Making requests](https://core.telegram.org/bots/api#making-requests),
[Making requests when getting updates](https://core.telegram.org/bots/api#making-requests-when-getting-updates),
[Using a Local Bot API Server](https://core.telegram.org/bots/api#using-a-local-bot-api-server),
[Getting updates](https://core.telegram.org/bots/api#getting-updates),
[getUpdates](https://core.telegram.org/bots/api#getupdates),
[setWebhook](https://core.telegram.org/bots/api#setwebhook),
[Available types](https://core.telegram.org/bots/api#available-types),
[ResponseParameters](https://core.telegram.org/bots/api#responseparameters),
[Sending files](https://core.telegram.org/bots/api#sending-files),
[getFile](https://core.telegram.org/bots/api#getfile),
[Recent changes](https://core.telegram.org/bots/api#recent-changes)

Not verified: the HTTP status codes returned alongside `ok: false` (the
reference documents the body only; the `429` in the example is illustrative);
the actual flood-control limits; the webhook retry schedule and timeout; and
the delivery-ordering guarantee for webhooks, beyond the advice to restore
order with `update_id`.
