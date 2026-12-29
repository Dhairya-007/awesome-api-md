# API.md — Coinbase Exchange style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Coinbase
> Exchange REST API — the institutional trading API, not the consumer
> Coinbase App or the CDP wallet APIs.
>
> **Pick this style when** you run a market or anything else latency-
> sensitive where every request is signed, clocks matter, prices must never
> pass through a float, and the REST API sits beside a streaming feed that
> is the real source of truth.
>
> **Do not pick it when** your clients are browsers or low-code tools.
> Request signing with a passphrase is a barrier by design.

## Identity in one line

Four `CB-ACCESS-*` headers signing `timestamp + method + path + body`,
decimal strings for every quantity, `CB-BEFORE` / `CB-AFTER` cursor headers,
client order IDs addressable as `client:<uuid>`, and a token bucket you can
compute yourself.

---

## Rules

### Hosts

- One REST host per environment, with the streaming and FIX endpoints beside
  it:

  | | Production | Sandbox |
  |---|---|---|
  | REST | `https://api.exchange.coinbase.com` | `https://api-public.sandbox.exchange.coinbase.com` |
  | WebSocket | `wss://ws-feed.exchange.coinbase.com` | `wss://ws-feed-public.sandbox.exchange.coinbase.com` |

- Separate keys and logins per environment. Say what the sandbox does not do
  (Coinbase's has no transfers and only a subset of order books).
- Request URLs are **lowercase**; paths are short plural nouns with no version
  segment: `/orders`, `/orders/{order_id}`, `/fills`, `/products`, `/time`.
- Publish the deployment schedule (REST, WebSocket and FIX deploy Monday,
  Wednesday and Thursday at 2PM ET) so clients know when to expect blips.

### Request signing

The defining feature.

- Every private request carries four headers:

  | Header | Value |
  |---|---|
  | `CB-ACCESS-KEY` | The API key |
  | `CB-ACCESS-SIGN` | Base64 HMAC-SHA256 of the prehash, keyed with the base64-**decoded** secret |
  | `CB-ACCESS-TIMESTAMP` | Unix seconds (decimals allowed) |
  | `CB-ACCESS-PASSPHRASE` | A passphrase the user chose when creating the key |

- The prehash is a plain concatenation:

  ```text
  timestamp + METHOD + requestPath + body
  1734567890.123POST/orders{"price":"1.0","size":"1.0","side":"buy","product_id":"BTC-USD"}
  ```

  `METHOD` is upper case; `requestPath` is the path only; `body` is the exact
  JSON string sent, or empty for `GET`.
- Reject any request whose timestamp is more than **30 seconds** from server
  time, and offer an unauthenticated `GET /time` so clients can correct their
  clocks.
- Make keys **narrow**: each is scoped to one profile and carries a subset of
  `View`, `Trade`, `Transfer` and `Manage`. Say in the docs which permission
  each endpoint needs, and warn that `Transfer` bypasses 2FA.

### Numbers

- **Every price, size, fee and amount is a decimal string**: `"price": "1.0"`,
  `"size": "1.0"`, `"filled_size"`, `"executed_value"`, `"fill_fees"`. Exact
  decimals never pass through a binary float in any client.
- Let the caller express an order either in base currency (`size`) or in quote
  currency (`funds`), exactly one of the two.
- Products are named `BASE-QUOTE`: `BTC-USD`.

### Orders: two IDs, one namespace

- The server assigns `id` (a UUID). The client may send `client_oid`, which
  **must be a lowercase UUIDv4**.
- Look up and cancel by either, with the client's ID in a **namespace prefix**:

  ```text
  GET    /orders/{id}
  GET    /orders/client:1985ca2d-61ef-49f1-bfce-6c39d8462914
  DELETE /orders/client:1985ca2d-61ef-49f1-bfce-6c39d8462914
  ```

  The prefix makes the two kinds of ID impossible to confuse.
- The cancel response echoes whichever ID the client used.
- `200` on create means **received by the matching engine** — not filled.
  Orders then move through `received`, `open`, `done` (with `done_reason`
  and `reject_reason`), and the stream may report the order before the REST
  response arrives. Tell clients to correlate on `client_oid` in the feed.
- Model trading semantics as small closed vocabularies: `time_in_force`
  (`GTC`, `GTT`, `IOC`, `FOK`), self-trade prevention `stp` (`dc`, `co`, `cn`,
  `cb`), `post_only`, order `type` (`limit` default, `market`, `stop`).
- State limits as numbers: at most 500 open orders per product per profile;
  open orders never expire.

### Pagination in headers

- Cursor pagination on every endpoint that returns an array; the body is the
  bare array.
- Return the cursors as **response headers**: `CB-BEFORE` (the first item)
  and `CB-AFTER` (the last). The client passes them back as `before` /
  `after` query parameters with `limit` (default and max 1000):

  ```text
  GET /orders?after=7&limit=30
  ```

- Document the direction loudly: first page is newest; `before` means
  **newer**, `after` means **older**.

### Errors

- A one-field body: `{ "message": "Invalid Price" }` with a `4xx`/`5xx`.
- Status codes: `400` invalid request, `401` invalid API key, `403` no access
  to the resource, `404` not found, `429` rate limited, `500` server error.
- A cancel that cannot happen (already filled, already cancelled) is an error
  whose `message` says why.

### Rate limits as an algorithm

- Throttle public endpoints by IP and private endpoints by profile.
- Publish rate **and** burst per class: public 10/s (burst 15), private 15/s
  (burst 30), `/fills` 10/s (burst 20).
- Publish the algorithm itself — a lazy-fill token bucket,
  `tokens = min(burst, previous + elapsed * refresh_rate)`, one token per
  request — with a worked example, so a client can implement the same bucket
  locally and never hit `429`.

---

## Recognisable markers

1. `CB-ACCESS-KEY`, `CB-ACCESS-SIGN`, `CB-ACCESS-TIMESTAMP`,
   `CB-ACCESS-PASSPHRASE`.
2. Prehash `timestamp + method + requestPath + body`, 30-second clock window.
3. `"price": "1.0"` — every quantity a string.
4. `CB-BEFORE` / `CB-AFTER` headers with `before` meaning newer.
5. `/orders/client:<uuid>`.

---

## Do not copy

- **A one-field error body.** `{"message": "..."}` gives clients nothing to
  branch on but text. Add a stable `code` (or use
  [RFC 9457](../rfc9457/API.md)).
- **A passphrase as a third secret.** It travels with every request beside the
  signature, so it adds a thing to leak rather than a factor. Sign with the
  secret alone, or use asymmetric keys.
- **`before` = newer.** Even the docs warn it "can be unintuitive." Name
  cursors by what they return (`newer_than`, `older_than`) or offer one `next`.
- **Silently ignoring a malformed `client_oid`.** A non-UUIDv4 value "will be
  accepted via REST but NOT processed and will not be visible in future REST
  calls." Reject it with `400`.
- **A `client_oid` that is not an idempotency key.** It labels the order but is
  "NOT used after the `received` message." If you accept a client ID on
  create, make a repeat with the same ID return the original order.
- **No version anywhere.** Unversioned paths deployed three times a week leave
  clients with no way to pin behaviour. Add a version header from day one.

---

## Sources

Coinbase Exchange documentation, read 2026-12-29:
[REST API welcome](https://docs.cdp.coinbase.com/exchange/rest-api/api-reference) ·
[authentication](https://docs.cdp.coinbase.com/exchange/rest-api/authentication) ·
[rate limits](https://docs.cdp.coinbase.com/exchange/rest-api/rate-limits) ·
[pagination](https://docs.cdp.coinbase.com/exchange/rest-api/pagination) ·
[requests and status codes](https://docs.cdp.coinbase.com/exchange/rest-api/requests) ·
[systems and operations](https://docs.cdp.coinbase.com/exchange/introduction/systems-operations) ·
[sandbox](https://docs.cdp.coinbase.com/exchange/introduction/sandbox) ·
[trading concepts](https://docs.cdp.coinbase.com/exchange/concepts/trading) ·
[create a new order](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/orders/create-new-order) ·
[get a single order](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/orders/get-single-order) ·
[cancel an order](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/orders/cancel-an-order)

Not verified: the `429` body; the prehash example's timestamp value (illustrative);
anything about the Coinbase App, Advanced Trade or CDP APIs, which are out of
scope here.
