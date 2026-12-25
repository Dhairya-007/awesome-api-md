# API.md — Discord style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design time-sortable identifiers and rate limits that a
> client can actually obey.
>
> **Pick this style when** many independent third-party clients hammer your API
> and you need them to self-regulate per resource rather than per account, and
> when your identifiers must be sortable and generatable without a database
> round trip.
>
> **Do not pick it when** you have few clients and low write volume. Bucketed
> rate limits are real machinery to build and to document.

## Identity in one line

Snowflake IDs that encode their own creation time, and rate limits scoped to a
bucket per route per top-level resource, advertised in headers the client is
told to trust over its own assumptions.

---

## Rules

### Snowflake identifiers

A 64-bit integer with structure:

| Field | Bits | Meaning |
|---|---|---|
| Timestamp | 63 to 22 (42 bits) | Milliseconds since the Discord epoch, `1420070400000` |
| Worker ID | 21 to 17 (5 bits) | Which generator |
| Process ID | 16 to 12 (5 bits) | Which process on it |
| Increment | 11 to 0 (12 bits) | Incremented per ID on that process |

```
timestamp = (snowflake >> 22) + 1420070400000
worker    = (snowflake & 0x3E0000) >> 17
process   = (snowflake & 0x1F000)  >> 12
increment =  snowflake & 0xFFF
```

What this buys you:

- **Sortable by creation time** without an index on a timestamp column. `ORDER
  BY id` is chronological.
- **Generatable without coordination.** Any worker mints IDs with no central
  sequence and no collisions, because worker and process are in the bits.
- **Paginable by time.** Build a bound from a timestamp —
  `(timestamp_ms - EPOCH) << 22` — and pass it as `before` or `after`. No
  separate cursor type.
- **Self-dating.** Given an ID in a log you know when the object was made.

Costs, which are real: your epoch is now a permanent constant, 42 bits of
milliseconds runs out (~69 years from your epoch), and the worker and process
bits are a deployment constraint baked into your identifier format.

### Emit them as strings

**Always serialise a snowflake as a JSON string.** Discord's reason, verbatim:
"they are always returned as strings in the HTTP API to prevent integer
overflows in some languages."

A JSON number is an IEEE double with 53 bits of integer precision. A 64-bit ID
silently loses its low bits in JavaScript — which is to say the increment and
process fields, which is to say two IDs created in the same millisecond
collide. This is not a theoretical concern; it is the single most common bug
against any API with 64-bit IDs.

So: `"id": "80351110224678912"`. If you emit a 64-bit integer as a number, you
have shipped a data-corruption bug to every browser client.

### Rate limits in buckets

Not one budget per account. A budget per **bucket**, where a bucket is a route
scoped by its top-level resource.

- Limits apply per route and globally, per token.
- A route's identity may include the method, so `GET` and `DELETE` on the same
  path can be separate buckets.
- **The top-level resource scopes the bucket.** Channels (`channel_id`), guilds
  (`guild_id`) and webhooks (`webhook_id`) each get their own. Exhausting
  `/channels/1234` does not block `/channels/9876`. Discord does not use the
  term "major parameters", though everyone else does.

Advertise it on every response:

```http
X-RateLimit-Limit: 5
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 1470173023          # epoch seconds
X-RateLimit-Reset-After: 1             # seconds, may carry decimals
X-RateLimit-Bucket: abcd1234           # the bucket's identity
```

`X-RateLimit-Bucket` is the member worth copying. Several routes may share one
underlying limit, and the header is how a client discovers that at runtime.
Discord's own advice: "use this header as a unique identifier for a rate limit,
which will allow you to group shared limits as you encounter them."

And the corollary, which you should write into your own docs: **"rate limits
should not be hard coded into your app."** Publishing the numbers invites
clients to encode them; publishing a bucket identity invites them to discover
them.

### The 429

```jsonc
{
  "message": "You are being rate limited.",
  "retry_after": 64.57,    // seconds, as a float
  "global": false
}
```

- `retry_after` is **seconds as a float**, beside a `Retry-After` header
  carrying the same value rounded up. Two representations, one of them precise.
- `X-RateLimit-Scope` distinguishes `user`, `global` and `shared` (a per-resource
  limit you share with others). A client can tell "I was greedy" from "this
  resource is busy".
- `X-RateLimit-Global: true` appears only when the global limit was the one hit.

### Punish invalid traffic separately

Beyond rate limits, Discord bans IPs that make too many *invalid* requests —
10,000 responses of `401`, `403` or `429` in 10 minutes. A `429` scoped
`shared` does not count.

This is the right instinct: a client that is merely busy and a client that is
broken need different responses. Retrying into a `401` forever is not a rate
problem and backing off will never fix it.

### Shape

- `https://discord.com/api/v{version}` — major version in the path. Omitting it
  routes to the current default.
- **Publish a version table with states**: available, deprecated, discontinued.
  Discontinued versions fail with `400`, so a client learns loudly.
- `Authorization: Bot <token>` or `Bearer <token>` — the token *type* is part of
  the header value, which makes the credential kind explicit at every call site.
- **Require a structured `User-Agent`**: `DiscordBot ($url, $version)`.
  Requests without one may be blocked. It is how you contact the author of a
  misbehaving integration instead of banning an IP.
- Fields are `snake_case`; timestamps are ISO 8601.
- Document nullability and optionality separately, in the type: a `?` prefix
  means nullable, a `?` suffix on the name means optional. "May be absent" and
  "may be null" are different contracts and most docs conflate them.
- Pagination is `before`, `after` and `limit`, taking snowflakes — the IDs are
  the cursors.

### Errors

A numeric application code beside the HTTP status, and a nested field map:

```jsonc
{
  "message": "Invalid Form Body",
  "code": 50035,
  "errors": {
    "activities": {
      "0": {
        "platform": {
          "_errors": [
            { "code": "BASE_TYPE_CHOICES", "message": "Value must be one of ('desktop', 'android', 'ios')." }
          ]
        }
      }
    }
  }
}
```

- The shape mirrors the request body, with array indices as object keys (`"0"`),
  and every leaf is an `_errors` array of `{code, message}`. A client can walk
  it to the exact field without parsing prose — the same job
  [JSON:API's `source.pointer`](../jsonapi/API.md#errors) does with a pointer
  string.
- `code` is a stable Discord number, distinct from the HTTP status: `50035`
  invalid form body, `50014` invalid token, `10003` unknown channel.

**Measured, not documented:** a bare authentication failure does not use that
structure at all.

```
GET /users/@me          HTTP 401  {"message": "401: Unauthorized", "code": 0}
GET /nonexistent-route  HTTP 404  {"message": "404: Not Found", "code": 0}
```

`code` is `0` — the catch-all "General error" — and the response carries **no
rate-limit headers whatsoever**. So the rich error model begins only once a
request is authenticated and routed; before that you get a stub. Worth knowing
if you are writing a client that expects `X-RateLimit-Bucket` on everything.

---

## Recognisable markers

1. 64-bit snowflake IDs, always serialised as strings.
2. `X-RateLimit-Bucket` identifying a shared limit at runtime.
3. Per-resource rate-limit scoping, so one channel cannot starve another.
4. `retry_after` as a float in the body, beside an integer `Retry-After`.
5. A `User-Agent` of `DiscordBot ($url, $version)`, enforced.

---

## Do not copy

- **Two representations of the same wait.** `retry_after: 64.57` and
  `Retry-After: 65` are the same instruction twice, and a client that reads the
  wrong one is wrong by up to a second. Pick one; a float header is legal.
- **A `code` of `0` on auth failures.** If your error vocabulary has specific
  codes, use them everywhere. A general code on the most common failure wastes
  the mechanism exactly where clients need it.
- **Dropping rate-limit headers on `401`.** A client cannot self-regulate on
  responses that carry no budget. Those `401`s count toward a ban, which makes
  the omission worse.
- **Routes that opt out of the convention.** Emoji endpoints "do not follow the
  normal rate limit conventions" and are limited per guild instead. An
  exception you have to read prose to discover defeats a discoverable header.
- **Versioning in the path with a silent default.** An unversioned request
  getting "the current default" means a client can be moved to new behaviour
  without asking. [GitHub](../github/API.md#versioning) defaults to the
  *oldest* supported version for this reason.
- **Snowflakes, if you do not need them.** They bind you to an epoch, a bit
  layout and a worker-numbering scheme forever. A UUIDv7 gets you
  time-sortability with none of the deployment coupling.

---

## Sources

Discord documentation, read 2026-12-25. The `discord.com/developers/docs/*`
URLs now redirect to `docs.discord.com`:
[API reference](https://docs.discord.com/developers/reference) ·
[rate limits](https://docs.discord.com/developers/topics/rate-limits) ·
[opcodes and status codes](https://docs.discord.com/developers/topics/opcodes-and-status-codes)

Measured against the live API: the unauthenticated error body (`code: 0`) and
the absence of rate-limit headers on a `401`. Neither is documented.

Not verified: the term "major parameters" does not appear in Discord's own
pages — the equivalent concept there is the top-level resource ID. The default
API version is not marked in the version table as rendered. The duration of a
Cloudflare ban is not stated. The `snake_case` field convention is inferred
from examples; the docs never state it.
