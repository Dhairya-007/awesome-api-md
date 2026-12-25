# API.md — Slack style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an RPC-over-HTTP API shaped like Slack's Web API.
>
> **Pick this style when** your operations are verbs that do not decompose into
> resources — post a message, open a dialog, rotate a token — and when you would
> rather add a method than contort a noun.
>
> **Do not pick it when** your domain really is resources. And read the *Do not
> copy* section before you copy anything: this file documents the most
> recognisable antipattern in the industry alongside the parts worth having.

## Identity in one line

Dot-delimited methods under one path, every response carrying `ok`, cursors in
`response_metadata`, and per-method rate-limit tiers.

---

## Rules

### Methods, not resources

- One URL shape for everything: `https://api.example.com/api/family.method`.
- Methods are `family.method`, lowerCamelCase after the dot:
  `chat.postMessage`, `conversations.list`, `users.profile.set`.
- Families group by subject, so `conversations.*` is discoverable as a set and a
  new method is an addition rather than a redesign.
- This is explicitly **not REST**, and Slack says so: "a collection of HTTP
  RPC-style methods." Do not half-do it. An API with both `conversations.list`
  and `GET /conversations` has two conventions and no convention.
- Arguments may arrive as a query string or a form-encoded body. Do not mix
  argument sources within one request.

### The `ok` envelope

- **Every** response carries a top-level boolean `ok`.
- Failure adds a short machine-readable `error` code:

  ```jsonc
  { "ok": false, "error": "channel_not_found" }
  ```

- Success that has a caveat adds `warning`, with a code or a comma-separated
  list of them, while `ok` stays `true`:

  ```jsonc
  { "ok": true, "warning": "missing_charset", "channel": "C024BE91L" }
  ```

- This is the part worth taking: **a request can half-succeed, and the envelope
  has somewhere to say so.** A bare HTTP status cannot express "it worked, and
  you should know something." Most APIs drop that information on the floor.
- Error codes are lowercase `snake_case` and stable. Treat them as API surface:
  renaming one is a breaking change.

### Cursor pagination

- Request `cursor` and `limit`.
- The response carries `response_metadata.next_cursor`:

  ```jsonc
  {
    "ok": true,
    "channels": [ /* ... */ ],
    "response_metadata": { "next_cursor": "dXNlcjpVMDYxTkZUVDI=" }
  }
  ```

- **An empty string means the end.** Absent or null means the end too.
- **A short page does not mean the end.** Slack's docs are explicit: you may get
  fewer results than `limit` while more remain. Loop on the cursor, never on the
  count. Put this sentence in your own docs — it is the single most common
  client bug against a cursor API.
- Cursors commonly end in `=` and **must** be URL-encoded as `%3D`. If your
  tokens are base64, either encode them for the caller or make them URL-safe at
  the source. Prefer the latter.
- Cursors expire. Say so, and return a specific `invalid_cursor` rather than an
  empty page.
- Put the cursor in a nested `response_metadata` object, not at the top level.
  It keeps the envelope's top level reserved for payload, and gives you
  somewhere to add paging concerns later without colliding with a field name.

### Rate limits in named tiers

- Publish a small number of **named tiers** and assign every method to one:

  | Tier | Budget |
  |---|---|
  | 1 | 1+ per minute |
  | 2 | 20+ per minute |
  | 3 | 50+ per minute |
  | 4 | 100+ per minute |
  | Special | documented per method |

- Document the tier **on each method's reference page**, not only in a central
  table. The person about to call it is reading that page.
- Limits apply per method, per tenant, per app, over a one-minute window.
  Exhausting one method does not block another.
- `429` with `Retry-After` in seconds. Nothing else to interpret.
- A tier is a contract you can tune — moving a method between tiers is a number
  change, not a redesign. This is the real advantage over per-endpoint limits
  invented one at a time.
- **Charge more for inefficient access.** Slack grants fewer requests to a
  caller who fetches a collection without paginating. Pricing the behaviour you
  want is better than documenting it and hoping.

### Tokens that announce themselves

- Prefix tokens by what they are: `xoxb-` bot, `xoxp-` user, `xapp-`
  app-level, `xwfp-` workflow.
- Set a lifetime per kind and say it out loud: rotating app-level tokens expire
  12 hours after issue; workflow tokens expire in 15 minutes and cannot be
  refreshed.
- Allow two live access tokens at once during rotation, so a caller can rotate
  without a gap.
- Refresh tokens are **single-use**.
- `Authorization: Bearer <token>`. **Never accept a token in the query string** —
  it lands in access logs, proxy logs and browser history. Slack refuses it
  outright, which is the right call.

### Event delivery

- You call the subscriber, one request per event, `application/json`.
- **Verify the URL on registration** with a challenge handshake: POST
  `{"token": "...", "challenge": "...", "type": "url_verification"}` and require
  the endpoint to echo the `challenge` back with a `200`. It proves ownership
  before you ever send real data.
- **Sign every delivery.** Slack's scheme is worth copying exactly:
  1. Basestring is `v0:{timestamp}:{raw body}`, colon-joined.
  2. HMAC-SHA256 with the signing secret, hex digest.
  3. Prefix with `v0=` and send as `X-Slack-Signature`, with the timestamp in
     `X-Slack-Request-Timestamp`.
  4. The receiver compares in constant time and **rejects a timestamp more than
     five minutes from local time**, which is what makes it replay-resistant.
  - Sign the **raw body**, before any JSON parsing. Re-serialising changes bytes
    and breaks the signature.
  - The `v0=` version prefix is the detail people skip. It is how you roll the
    scheme later without breaking every receiver at once.
- Require a `2xx` **within three seconds**.
- Retry a failed delivery three times on a widening schedule — near-immediate,
  one minute, five minutes — and tell the receiver which attempt it is
  (`x-slack-retry-num`) and why (`x-slack-retry-reason`). Honour an opt-out
  header (`x-slack-no-retry: 1`) so a receiver can say "do not bother."
- Disable a subscription that fails persistently, with a published threshold,
  and exempt low-volume apps so a quiet integration is not killed by one bad
  hour.

### Requests

- Form-encoded by default; accept JSON for writes, and require
  `Content-Type: application/json` exactly — do not sniff.
- Return a specific error for a malformed body (`invalid_json`) and another for
  a body that parses but is not an object (`json_not_object`). Two causes, two
  codes.
- Type-prefix IDs by a single letter: `C` channel, `U` user, `T` team, `A` app,
  `E` enterprise.

---

## Recognisable markers

1. `family.method` names under one path.
2. `ok: true` / `ok: false` on every response, with `warning` for partial
   success.
3. `response_metadata.next_cursor`, empty string meaning the end.
4. Numbered rate-limit tiers published per method.
5. `v0=`-prefixed HMAC signatures with a five-minute replay window.

---

## Do not copy

### HTTP 200 for failures

**Measured, not inferred.** Slack's documentation describes `ok` and `error`
and never states the accompanying status. It is `200`:

```
auth.test            200    {"ok":false,"error":"not_authed"}
conversations.list   200    {"ok":false,"error":"not_authed"}
chat.postMessage     200    {"ok":false,"error":"not_authed"}

Authorization: Bearer xoxb-not-a-real-token
auth.test            200    {"ok":false,"error":"invalid_auth"}
```

Re-run it yourself: [`scripts/verify/slack-error-status.sh`](../../scripts/verify/slack-error-status.sh).
Full output in [VERIFICATION.md](../../VERIFICATION.md#slack-what-status-does-an-application-error-return).

An unauthenticated request is `200 OK`. So is a missing channel. So is a
permission failure. The cost is not theoretical:

- Every HTTP client's `raise_for_status()` is useless. Every caller must
  hand-roll error checking, and the ones who forget ship code that treats
  failure as success.
- Load balancers, CDNs, uptime checks and APM dashboards all report a healthy
  API while every call fails. Your error rate graph is flat during an outage.
- Retry middleware cannot work. A `429` carried inside a `200` body is
  invisible to the layer whose job is backing off.
- Caches may store a failure as a successful response.

**Use the `ok` envelope and real status codes together.** They are not
alternatives. `401` with `{"ok": false, "error": "not_authed"}` costs nothing
and serves both the client that reads bodies and every piece of infrastructure
that reads statuses. Slack cannot change this now; you have not shipped yet.

### The rest

- **Two pagination styles.** Cursors on modern methods, `page`/`count` on
  `files.list` and the `search.*` family — which Slack's own docs call
  "archaic". Ship one.
- **A `token` body parameter alongside the `Authorization` header.** Two ways to
  authenticate means two code paths to secure and two ways to leak.
- **A deprecated `token` field in event payloads**, still delivered, next to the
  signature that replaced it. Remove the thing you deprecated.
- **Timestamps as strings that double as IDs.** `"1469470591.759709"` is an
  epoch-with-microseconds string used as a message ID. It sorts lexically only
  by luck, and it means your ID changes meaning if you ever re-time an event.
  Separate identity from time.

---

## Sources

Slack documentation, read 2026-12-25 (the `api.slack.com` paths now redirect to
`docs.slack.dev`):
[Web API overview](https://docs.slack.dev/apis/web-api/) ·
[pagination](https://docs.slack.dev/apis/web-api/pagination) ·
[rate limits](https://docs.slack.dev/apis/web-api/rate-limits) ·
[tokens](https://docs.slack.dev/authentication/tokens) ·
[Events API](https://docs.slack.dev/apis/events-api/) ·
[verifying requests](https://docs.slack.dev/authentication/verifying-requests-from-slack) ·
[HTTP request URLs](https://docs.slack.dev/apis/events-api/using-http-request-urls)

Measured against the live API because the docs do not state it: the HTTP status
of an application-level error.

Not verified: whether `response_metadata` carries `messages` or `warnings`
fields (only `next_cursor` appears in the pages above), per-method tier
assignments beyond `conversations.list` (Tier 2), and token rotation for bot and
user tokens.
