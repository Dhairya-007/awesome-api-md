# API.md — Twitch style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Twitch's Helix API
> and EventSub.
>
> **Pick this style when** your platform emits a high volume of live events
> that third-party apps subscribe to selectively — "tell me when *this*
> channel does *that*" — and you need to meter those subscriptions, version
> each event type on its own, and deliver over more than one transport.
>
> **Do not pick it when** your consumers want rich single-object reads or
> transactional writes. Helix is a lookup API with an excellent event system
> attached.

## Identity in one line

Every response is `{ "data": [...] }`, lookups batch by repeating the query
parameter, rate limits are a token bucket in points, and events are
subscriptions of a versioned `type` plus a `condition`, each with a cost.

---

## Rules

### Take this: subscriptions as first-class, versioned, metered objects

The single best idea in this API.

- Make "I want these events" a resource the client creates:

  ```jsonc
  // POST /helix/eventsub/subscriptions
  {
    "type": "channel.follow",
    "version": "2",
    "condition": { /* which broadcaster, which moderator, ... */ },
    "transport": {
      "method": "webhook",
      "callback": "https://example.com/callback",
      "secret": "s3cre77890ab"
    }
  }
  ```

- **Version each event type independently.** `channel.follow` can be at `2`
  while another type is still at `1`. A breaking change to one payload does
  not force every subscriber onto a new API version.
- Express the filter as a typed `condition` object, defined per type, so a
  subscriber receives only the events it can act on.
- Accept the request with **`202`** — the subscription exists but may still be
  verifying.
- **Meter subscriptions by cost.** Each subscription reports `cost`; the
  account reports `total_cost` against `max_total_cost`. Expensive
  subscriptions (all events for a popular channel) and cheap ones then share
  one honest budget.
- Cap duplicates: Twitch allows at most 3 subscriptions with the same `type` and
  `condition`.
- Let the subscriber pick a transport — `webhook`, `websocket` or a `conduit`
  that fans out across many connections — with the same payloads on each.

### Take this: tell subscribers when you stop

- Send a `revocation` message when you end a subscription, with the reason in
  `subscription.status`: `user_removed`, `authorization_revoked`,
  `notification_failures_exceeded`, `version_removed`.
- A subscriber that stopped receiving events then knows whether to re-auth, fix
  its endpoint, or upgrade a version — instead of guessing at silence.

### Take this: webhook delivery with everything in headers

- Each request carries the metadata a receiver needs before it parses the body:

  | Header | Meaning |
  |---|---|
  | `Twitch-Eventsub-Message-Id` | Unique per message; the same on a resend |
  | `Twitch-Eventsub-Message-Retry` | This is a resend |
  | `Twitch-Eventsub-Message-Type` | `notification`, `webhook_callback_verification` or `revocation` |
  | `Twitch-Eventsub-Message-Signature` | `sha256=<hex HMAC>` |
  | `Twitch-Eventsub-Message-Timestamp` | RFC 3339, UTC |
  | `Twitch-Eventsub-Subscription-Type` | e.g. `channel.follow` |
  | `Twitch-Eventsub-Subscription-Version` | the version subscribed to |

- Sign `message_id + timestamp + raw_body` with HMAC-SHA256 and the
  subscription's `secret`. A failed signature check should return `4xx`.
- Deliver **at least once**, keep the message ID stable across resends, and tell
  receivers to dedupe on it and to reject timestamps older than 10 minutes.
- Body: `subscription` (with `id`, `status`, `type`, `version`, `cost`,
  `condition`, `transport`, `created_at`) and `event`.
- Verify a webhook by sending `webhook_callback_verification` with a
  `challenge` field. The receiver must answer `200`, `text/plain`, with the
  raw challenge string as the entire body — no JSON wrapping.
- Require a `2xx` "within a few seconds." Repeated slow responses revoke the
  subscription with `notification_failures_exceeded`.

### Take this: one envelope, always a list

- Every read returns `{ "data": [ ... ] }`, even for a single object. A client
  that handles one user handles a hundred.
- **Batch lookups by repeating the parameter**, not by commas:
  `GET /helix/users?login=twitch&login=twitchdev&login=twitchgaming`. Cap the
  total across parameters — Get Users allows 100 `id` and `login` values in
  sum.
- "One malformed value fails the whole request," with `400`. Say so; partial
  success on a lookup is a trap.

### Pagination

- Lists that can continue include a `pagination` object with a `cursor`.
- Page size is `first`; continue with `after=<cursor>`, go back with
  `before=<cursor>`. "The cursor marks the top of the next page of results."
- An empty `pagination` object means no more pages in that direction.

### Take this: rate limits as a token bucket, in points

- Give each client a bucket of points that refills over a minute; a request
  costs one point by default. An empty bucket returns `429`.
- Report the bucket on every response:
  `Ratelimit-Limit` (the bucket's rate), `Ratelimit-Remaining` (points left),
  `Ratelimit-Reset` (Unix epoch seconds when it refills).
- On `503`, tell clients to "retry once."

### Authentication

- Two headers on every Helix call: `Authorization: Bearer <token>` and
  `Client-Id: <client id>`. A `Client-Id` that does not match the token's
  client is a `401`.
- Two token kinds: **app access tokens** for data that needs no user's
  permission, **user access tokens** for everything else.
- **Make clients validate.** Apps "must validate the OAuth token when it starts
  and on an hourly basis thereafter" with
  `GET https://id.twitch.tv/oauth2/validate`, which returns `client_id`,
  `scopes`, `expires_in`, `login` and `user_id`. Revocation by the user then
  reaches the app within an hour even if it makes no other calls.

---

## Recognisable markers

1. `{ "data": [...] }` on every response, single objects included.
2. Repeated query parameters (`?login=a&login=b`) for batch lookups.
3. EventSub subscriptions of `type`, `version`, `condition`, `transport`.
4. `Twitch-Eventsub-Message-*` headers and `sha256=` signatures.
5. `Ratelimit-Limit` / `Ratelimit-Remaining` / `Ratelimit-Reset` in points.

---

## Do not copy

- **`Client-Id` alongside a bearer token.** The token already identifies the
  client. A second header that must match it is one more way to get a `401`.
  Derive the client from the token.
- **Mandatory hourly validation as policy.** Twitch audits apps and "reserves the
  right to take punitive action" over it. If revocation matters, push it to
  apps (an event, or short-lived tokens), rather than requiring every app
  to poll.
- **A reset header whose unit is guessed from its name.** Twitch's
  `Ratelimit-Reset` is a Unix epoch timestamp; other APIs use near-identical
  names for seconds remaining or for milliseconds. Put the unit in the name or
  in the first line of the docs.
- **Exact challenge bytes.** A verification that fails because a framework
  added a newline or JSON quotes is a support ticket. Accept the challenge in
  a JSON body, or check that it is contained in the response.
- **An empty object as end-of-list.** `"pagination": {}` versus a missing
  `cursor` is a distinction clients get wrong. Omit `cursor`, and say so.
- **`version` as a string of an integer.** `"version": "2"` invites `"2.0"`.
  Make it an integer, or a documented string format.

---

## Sources

Twitch developer documentation, read 2026-12-29:
[API guide](https://dev.twitch.tv/docs/api/guide/) ·
[Get Users](https://dev.twitch.tv/docs/api/reference/users) ·
[API reference index](https://dev.twitch.tv/docs/api/reference/) ·
[authentication](https://dev.twitch.tv/docs/authentication/) ·
[validating tokens](https://dev.twitch.tv/docs/authentication/validate-tokens/) ·
[EventSub overview](https://dev.twitch.tv/docs/eventsub/) ·
[handling webhook events](https://dev.twitch.tv/docs/eventsub/handling-webhook-events/) ·
[managing subscriptions](https://dev.twitch.tv/docs/eventsub/manage-subscriptions/)

Not verified: the shape of Helix error bodies (no example on the pages read);
the bucket size in points per minute; the path `/helix/eventsub/subscriptions`
for creating subscriptions (the page shows the body, not the path); the status
code for a duplicate subscription; scope naming conventions; and whether
EventSub delivery preserves order.
