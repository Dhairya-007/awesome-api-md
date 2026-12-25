# API.md — Shopify style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an API versioned on a calendar and rate-limited
> by cost rather than by request count.
>
> **Pick this style when** third parties build businesses on your API and you
> still need to change it — a platform with an app store, a marketplace, an
> integrations ecosystem. It is the most considered answer here to "how do I
> ship breaking changes without stranding thousands of apps."
>
> **Do not pick it when** you have one client, or when you cannot commit to a
> release train. The calendar is a promise, and missing it is worse than never
> having made it.

## Identity in one line

A version per quarter supported for a year, requests that fall forward instead
of failing, and a budget measured in what a query costs rather than how many you
sent.

---

## Rules

### Versioning on a calendar

- The version is a `YYYY-MM` date naming a quarter: `2026-01`, `2026-04`,
  `2026-07`, `2026-10`. It sits in the path:
  `/admin/api/2026-10/products.json`.
- **Ship one every quarter, on a published date.** Shopify releases at 17:00
  UTC on the first day of the quarter. The predictability is the feature: an
  integrator can plan an upgrade before the release exists.
- **Support each stable version for at least 12 months**, with at least nine
  months of overlap between consecutive releases. That overlap is what makes
  the deadline humane — there is always a long window where both the old and
  new version work.
- Three channels, and say which is which:
  - **Stable** — "Recommended for production. Guaranteed not to change for its
    supported lifetime."
  - **Release candidate** — published the same day as the previous stable
    release, may contain backwards-incompatible changes, not for production.
  - **Unstable** — updated continuously, for early testing only.
- Echo the version actually used in a response header
  (`X-Shopify-API-Version`). A client can then detect that it did not get what
  it asked for, which matters because of the next rule.

### Fall forward, do not reject

This is the decision worth stealing, and it is the opposite of what most APIs do.

- When a request names a version that is no longer accessible, **serve it with
  the oldest accessible stable version** rather than returning an error.
- The response header tells the caller which version actually ran, so a client
  that checks can detect the fall-forward; a client that does not keeps working.
- The trade is explicit: an abandoned integration keeps functioning instead of
  going dark on a date nobody was watching, and the cost is that it silently
  changes behaviour. For a platform where a broken app means a merchant cannot
  take orders, that is the right way round.
- Compare GitHub, which returns `400` for an unknown version and `410 Gone` for
  a retired one. Both are defensible. Choose by what breaking looks like for
  your users: a failed API call, or a quietly different answer.

### Rate limits: count requests, or price them

Shopify runs both models at once, which makes it the clearest illustration of
the difference.

**Leaky bucket, for an API where every call costs about the same.** Each request
drops a marble into a bucket that leaks at a fixed rate. Every request counts
equally regardless of response size.

- Default: a bucket of 40 with a leak of 2 per second, per app per store.
  Higher plans scale both by the same factor.
- Report the state on **every** response, not just rejections:
  `X-Shopify-Shop-Api-Call-Limit: 32/40` — current count over bucket size.
- Over the limit is `429` with `Retry-After` in seconds (`Retry-After: 2.0`).
  Shopify calls it "a pass or fail operation" with no queueing: be equally
  explicit, because a client that expects queueing will not back off.
- Scope per app **and** per tenant, so one app cannot starve another and one
  store cannot starve the rest.

**Calculated cost, for an API where one call can ask for anything.** Assign each
field a cost, total the query before you run it, and charge the bucket in
points.

- Defaults worth copying: scalars and enums cost 0, an object costs 1, a
  connection is sized by its `first`/`last` argument, a mutation costs 10, and
  an interface or union costs the maximum of its possible selections.
- Compute a **requested** cost before execution and an **actual** cost after,
  then refund the difference. A query that asked for 250 records and matched 3
  should not be billed for 250.
- Cap a single query independently of the bucket (Shopify's is 1,000 points),
  rejected before execution.
- Return the accounting in the response so a client can self-regulate:
  `requestedQueryCost`, `actualQueryCost`, and a `throttleStatus` carrying
  `maximumAvailable`, `currentlyAvailable` and `restoreRate`.
- Offer a debug header that breaks the cost down per field.
- Exempt bulk operations from both the per-query cap and the bucket, and give
  them their own asynchronous path instead.

**Which to use:** count requests when calls are uniform, price them when the
caller chooses how much work to ask for. If a single request can range from
trivial to enormous, a request count is not a rate limit, it is a lottery.

### Cursor pagination with opaque, temporary links

- Links come back in a `Link` response header with `rel="next"` and
  `rel="previous"` — those two values only.
- The cursor is a `page_info` parameter and is **opaque**: it "can't be modified
  and must be used exactly as it appears."
- **No `Link` header means no further pages.** Only a `rel="previous"` link
  means you are on the last page.
- `limit` defaults to 50, maximum 250.
- When following a cursor, a caller may add only `limit` (and `fields` where
  supported). Any other parameter can fail the request — because the cursor
  already encodes the filters, and letting a caller change them mid-walk is how
  you get inconsistent pages.
- **Reject the old offset parameter outright.** "Any request that sends the
  `page` parameter will return an error." A deprecated pagination style that
  still half-works is worse than one that is gone.
- Say plainly that pagination takes no snapshot: ordering by a mutable field
  can miss or duplicate records. Shopify documents this rather than implying
  consistency it cannot provide.

### Shape

- `/admin/api/{version}/{resource}.json`, with `GET`, `POST`, `PUT`, `DELETE`.
- Responses wrap in the resource name — `{"product": {...}}` for one,
  `{"customers": [...]}` for many.
- Fields are `snake_case`: `body_html`, `created_at`, `compare_at_price`.
- Timestamps are ISO 8601 with an offset: `2026-02-12T13:48:32-05:00`.
- Money is a string: `"price": "0.00"`. This one is deliberate and right —
  decimal money in a JSON number is a float, and floats lose cents.
- Sparse fieldsets via `?fields=id,title`.
- Auth is a single header: `X-Shopify-Access-Token`.
- Carry a cross-API identifier on every resource. Shopify's REST objects
  include `admin_graphql_api_id` (`gid://shopify/Product/1123581321`), so a
  caller holding a REST object can move to GraphQL without a lookup. If you run
  two interfaces, give each object its name in the other.

---

## Recognisable markers

1. A `YYYY-MM` quarter in the path, with a matching response header.
2. An unsupported version served by the oldest supported one instead of failing.
3. `X-Shopify-Shop-Api-Call-Limit: 32/40` on every response.
4. A query cost and `throttleStatus` returned inside the response body.
5. Opaque `page_info` cursors in a `Link` header, and a hard error on `page`.

---

## Do not copy

- **Running two full APIs and deprecating one.** The REST Admin API has been
  "a legacy API as of October 1, 2024," and since April 1, 2025 new public apps
  must be built exclusively on GraphQL — while REST remains documented,
  versioned and serving traffic. Every integrator now has to know which of two
  APIs to learn and which features exist in only one. Ship one interface.
- **A `.json` suffix in the path.** Content type belongs in the `Accept`
  header. The suffix is a 2012 artifact.
- **Wrapping responses in the resource name.** `{"product": {...}}` adds a key
  the caller must unwrap on every single call and buys nothing a `Content-Type`
  does not already say.
- **Integer IDs.** `"id": 11235813213455` is sequential and enumerable. Shopify
  has effectively conceded this by carrying the `gid://` form alongside it.
- **GraphQL returning 200 for errors.** Shopify's docs admit it directly: the
  GraphQL API "can return a 200 OK response code in cases that would typically
  produce 4xx or 5xx errors in REST." Same objection as the
  [Slack file](../slack/API.md#http-200-for-failures), same remedy.
- **Two different error shapes.** REST returns `{"errors": "a string"}` and
  GraphQL returns `{"errors": [...]}`. One API, one error shape; see
  [RFC 9457](../rfc9457/API.md) for a shape you do not have to invent.
- **An offset cap that reports as a rate limit.** A `page` offset above 100,000
  returns `429`. It is not a rate problem and a client backing off will never
  succeed. Use `400` and say what the limit is.

---

## Sources

Shopify documentation, read 2026-12-25 (the docs showed `2026-10` as the latest
stable version at that time):
[versioning](https://shopify.dev/docs/api/usage/versioning) ·
[limits](https://shopify.dev/docs/api/usage/limits) ·
[REST pagination](https://shopify.dev/docs/api/admin-rest/usage/pagination) ·
[REST rate limits](https://shopify.dev/docs/api/admin-rest/usage/rate-limits) ·
[GraphQL rate limits](https://shopify.dev/docs/apps/build/apis/graphql-admin/rate-limits) ·
[Admin REST](https://shopify.dev/docs/api/admin-rest) ·
[Admin GraphQL](https://shopify.dev/docs/api/admin-graphql)

Not verified: an `X-Shopify-API-Deprecated-Reason` header is **not** mentioned
on any page read, despite being widely cited elsewhere — do not assume it
exists. The Advanced plan's REST bucket size is not stated. The docs render the
pagination header as both `link` and `Link`; HTTP header names are
case-insensitive either way. Nothing here was checked against the live API,
which requires a store and an access token.
