# API.md — Zoom style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Zoom's REST API and
> webhooks.
>
> **Pick this style when** your endpoints differ wildly in cost — a cheap
> lookup next to a report that scans a month of data — and you want to rate
> limit by *weight class* rather than one number, and when your webhook
> receivers are customer servers you need to prove are really theirs.
>
> **Do not pick it when** you want a structured error taxonomy or stable
> cursors. Zoom's errors are a number and a sentence, and its page tokens
> expire.

## Identity in one line

Endpoints sorted into rate-limit weight classes, `next_page_token` lists that
end on an empty string, server-to-server OAuth with no refresh token, and
webhook URLs that must answer a challenge before — and every 72 hours after —
they receive anything.

---

## Rules

### Take this: rate limits by weight class

The single best idea in this API.

- Assign **every endpoint to a category** by how much it costs you to serve, and
  publish the category on the endpoint's reference page. Zoom's four are
  Light, Medium, Heavy and Resource-intensive.
- Set limits per category **and** per plan. Zoom's free accounts get 4 Light
  requests per second and 6,000 a day; Business+ gets 80 Light requests per
  second; Heavy and Resource-intensive share a combined daily cap (30,000 a day
  on Pro, 60,000 on Business+).
- Add limits **per user** where abuse is per user. Meeting create and update is
  capped at 100 per 24 hours per user on free accounts and 300 on paid.
- Distinguish the two `429`s in the message so a client knows whether to wait
  a second or a day: "You have reached the maximum per-second rate limit for
  this API. Try again later." versus "You have reached the maximum daily rate
  limit for this API."
- Why it is worth copying: one global limit either starves cheap calls or lets
  expensive ones through. A category makes the cost visible to the integrator
  at design time, before the first `429`.

### Take this: webhook endpoints that prove ownership

- Before sending a single event, POST a challenge to the configured URL. Zoom's
  event is `endpoint.url_validation`, with a `plainToken` in the payload.
- The receiver answers with JSON containing `plainToken` and `encryptedToken`
  — the token hashed with the app's webhook secret token.

  ```jsonc
  // request payload
  { "event": "endpoint.url_validation", "payload": { "plainToken": "<random>" } }
  // receiver's 200 response
  { "plainToken": "<random>", "encryptedToken": "<plainToken hashed with the secret>" }
  ```

- **Revalidate on a schedule.** Zoom revalidates production and development
  URLs every 72 hours. A URL that has changed hands, or a receiver that has
  lost its secret, stops getting events within three days.
- This blocks the attack where someone registers *your* URL as their
  webhook target and turns you into the recipient of a flood.

### Take this: a signature over timestamp and body, with a version prefix

- Send `x-zm-request-timestamp` and `x-zm-signature` on every delivery.
- The signed message is `v0:{timestamp}:{raw body}`. HMAC-SHA256 with the
  secret token, hex-encode, and prefix with the scheme version: `v0=<hex>`.
- The `v0` prefix is the cheap part to steal. It lets you add `v1` later and
  send both during a migration, without a new header.

### Take this: a fixed event envelope

- Every event has the same three top-level fields: `event` (the type, dotted
  like `endpoint.url_validation`), `event_ts` and `payload`. Inside `payload`,
  `account_id` names the tenant and `object` holds the resource.

  ```jsonc
  {
    "event": "<resource>.<action>",
    "event_ts": 1767052800000,
    "payload": { "account_id": "<account>", "object": { /* ... */ } }
  }
  ```

- Require an answer within **three seconds**; treat any `2xx` as delivered.
- Retry server-side failures three times on a widening schedule: 5 minutes
  after the first attempt, then 20 minutes later, then 60 minutes later.
  **Do not retry `4xx`.** A receiver that says "bad request" will say it again.

### Take this: server-to-server OAuth without a refresh token

- For internal integrations, offer a client-credentials-style grant bound to one
  account: `POST https://zoom.us/oauth/token` with
  `grant_type=account_credentials` and `account_id`, authenticated with
  `Authorization: Basic base64(client_id:client_secret)`.
- Tokens live one hour (3600 seconds). **There is no refresh token**; the client
  asks again with the same grant. One code path instead of two.
- The response's `scope` reflects the scopes chosen in the app settings, so a
  client can check what it actually got.
- Call the API with `Authorization: Bearer <token>` against
  `https://api.zoom.us/v2/`. Accept `me` as a user ID — `GET /v2/users/me` —
  so a token can describe its own principal without the client knowing an ID.

### Pagination

- Page with `next_page_token` and `page_size`.
- A non-empty `next_page_token` means more results; **an empty string means the
  last page.** Clients loop until it is empty.
- Size limits follow the rate-limit category: up to 300 per page on Light
  list endpoints; 30, 50 or 100 on Heavy ones, depending on the endpoint.
- Responses carry `page_size` and `total_records`.

### Errors

- Use the HTTP status family: `2xx` success, `4xx` and `5xx` failure.
- On failure, return a body with a numeric Zoom `code` and a `message`, and
  document each code on an error-codes page.

---

## Recognisable markers

1. A rate-limit category (Light, Medium, Heavy, Resource-intensive) on every
   endpoint.
2. `endpoint.url_validation` with `plainToken` and `encryptedToken`.
3. `x-zm-signature: v0=<hex>` over `v0:{timestamp}:{body}`.
4. `{ "event", "event_ts", "payload": { "account_id", "object" } }`.
5. `next_page_token` that ends the list by becoming `""`.

---

## Do not copy

- **Expiring page tokens without saying so on the list endpoint.** Zoom's
  `next_page_token` expires (15 minutes, on the endpoints that say so), and a
  slow client fails mid-traversal with a generic error. Make cursors
  stateless, or put the lifetime in every list response.
- **Two pagination methods at once.** `page_number` and `page_count` are "being
  phased out in favor of `next_page_token`," so clients written against the
  old method still exist. Ship one method from the first release.
- **An empty string as end-of-list.** `""` and `null` and a missing key all mean
  different things in different languages. Omit the field or set it to
  `null`, and document which.
- **Rate-limit state only in prose.** The rate-limit page tells a client which
  category it is in, not how much quota is left. Return remaining quota and a
  reset time in headers on every response.
- **Numeric codes with no published table on the main page.** A `code` is
  only useful if its meaning is one link away from the response.
- **`total_records` on expensive lists.** Counting is a query. If a list is
  Heavy, drop the total and keep the token.

---

## Sources

Zoom developer documentation, read 2026-12-29:
[API overview](https://developers.zoom.us/docs/api/) ·
[pagination](https://developers.zoom.us/docs/api/pagination/) ·
[rate limits](https://developers.zoom.us/docs/api/rate-limits/) ·
[webhooks](https://developers.zoom.us/docs/api/webhooks/) ·
[Server-to-Server OAuth](https://developers.zoom.us/docs/internal-apps/s2s-oauth/)

Not verified: the error-codes page (the URL tried returned 404), so the exact
error body and the meaning of individual codes are not quoted here; the
15-minute `next_page_token` lifetime comes from search results quoting an
account endpoint's reference and Zoom forum replies, not from a page read in
full; which rate-limit headers Zoom returns (the rate-limits page does not name
them); the exact hash construction for `encryptedToken` (the
webhooks page read says only that the token is hashed with the secret); and the
units of `event_ts` (the example value above is illustrative).
