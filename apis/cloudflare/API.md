# API.md — Cloudflare style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an enveloped API that still uses HTTP correctly.
>
> **Pick this style when** you want a uniform response shape — one parser, one
> place for warnings, room to add metadata later — without giving up status
> codes. It is the counter-example to the enveloped APIs that return `200` for
> everything.
>
> **Do not pick it when** you want a bare body. An envelope costs every caller
> one unwrap on every call, forever.

## Identity in one line

`{ success, errors, messages, result }` on every response, carried **alongside**
a correct HTTP status rather than instead of one.

---

## Rules

### The envelope, and the thing that makes it work

Every response has the same four members:

```jsonc
// 200
{
  "success": true,
  "errors": [],
  "messages": [{ "code": 10000, "message": "This API Token is valid and active", "type": null }],
  "result": { "id": "100bf38cc8393103870917dd535e0628", "status": "active" }
}
```

- `success` is a boolean. `result` holds the payload, and is `null` on failure.
- `errors` is an array of objects, each with a **numeric `code`** and a
  `message`.
- `messages` is a separate array for things that are not failures — warnings,
  advisories, "this worked but note that". This is the envelope's real
  justification: a status code cannot say "it worked, and you should know
  something", and most APIs therefore throw that information away.
- `errors` and `messages` are always present, as `[]` when empty. A client
  never has to check for existence before iterating.

**And the part to copy: the status code is still correct.** Verified against
the live API, because Cloudflare's own documentation does not say:

```
no credentials     HTTP 403  {"success":false,"errors":[{"code":9106,...},{"code":9107,...}],...}
malformed token    HTTP 400  {"success":false,"errors":[{"code":6003,...}],...}
unknown route      HTTP 404  {"success":false,"errors":[{"code":10404,"message":"No route for that URI"}],...}
```

Re-run it: [`scripts/verify/cloudflare-envelope-and-status.sh`](../../scripts/verify/cloudflare-envelope-and-status.sh).

This is the whole lesson of the file. An envelope and HTTP semantics are not
alternatives. Compare the [Slack file](../slack/API.md#http-200-for-failures),
where the same shape arrives with `200` on every failure and takes
`raise_for_status()`, retry middleware and your error-rate dashboard with it.
Cloudflare gets the uniform shape *and* keeps every piece of generic HTTP
infrastructure working. There is no trade-off here; the other way round is just
worse.

### Error codes

- Numeric and stable, like [Twilio's](../twilio/API.md#take-this-the-numeric-error-dictionary):
  `9106` missing auth header, `6003` invalid request headers, `10404` no route.
- **Return every error, not the first.** Calling with no credentials returns
  two: `9106` for the missing email header and `9107` for the missing key. A
  caller fixes both in one round trip.
- **Nest a cause under `error_chain`.** A `6003` "Invalid request headers"
  carries `error_chain: [{ "code": 6111, "message": "Invalid format for
  Authorization header" }]`. The outer code is the category a client branches
  on; the chain is the specific reason a human needs. Undocumented, and the
  most interesting thing in the API.

### Pagination

- Offset-based: `?page=2&per_page=100`, with a `result_info` object beside
  `result`:

  ```jsonc
  "result_info": { "page": 1, "per_page": 20, "count": 1, "total_count": 200, "total_pages": 10 }
  ```

- `count` is how many came back in this page; `total_count` is the collection.
- Sorting via `order` and `direction` (`ASC` / `DESC`).
- Putting paging metadata in its own object rather than at the top level is
  right: it keeps the envelope's four members stable and means paging fields can
  be added without colliding with anything.
- The offset model itself is the weak part — see *Do not copy*.

### Rate limits

- A global budget per user, counted across every access method: 1,200 requests
  per five minutes, "cumulatively regardless of whether the request is made via
  the dashboard, API key, or API token." Counting the dashboard against the same
  budget is unusual and honest — it is the same backend either way.
- A separate per-IP ceiling (200/second), and a cost-based budget for GraphQL.
- Over the limit is `429`, and Cloudflare blocks *all* calls for the rest of the
  window rather than throttling. Say so if you do that; a client expecting
  gradual degradation will not back off hard enough.
- Report state with the standardised `RateLimit` and `RateLimit-Policy` headers
  (`"default";r=50;t=30`) rather than inventing `X-` headers, plus `retry-after`
  on rejection. Using the IETF draft shape means generic tooling can read it.

### Shape and auth

- `https://api.cloudflare.com/client/v4/` — the major version in the path, and
  "the stable base URL".
- Scope by tenant in the path: `/zones/{zone_id}/...`,
  `/accounts/{account_id}/...`.
- Fields are `snake_case`. Timestamps are ISO 8601 UTC with fractional seconds
  (`2022-12-09T23:11:06.010263Z`), and date fields end in `_on`.
- `Authorization: Bearer <token>` — "the RFC standard" interface. Tokens are
  prefixed and scannable (`cfut_`), which means a leaked one is recognisable in
  a log or a public repo.
- Offer tokens that are **not tied to a person**: "Use Account API tokens if you
  prefer service tokens that are not associated with users." A service
  credential that dies when someone leaves is an outage waiting for a
  resignation.

---

## Recognisable markers

1. `{ success, errors, messages, result }` on every single response.
2. A correct HTTP status alongside it, not instead of it.
3. Numeric error codes, several at once, with `error_chain` for the cause.
4. `result_info` carrying `page` / `per_page` / `count` / `total_count`.
5. `cfut_`-prefixed tokens and standardised `RateLimit` headers.

---

## Do not copy

- **Offset pagination.** `page` and `per_page` skip and duplicate rows whenever
  the collection changes mid-walk, which on DNS records or audit logs is
  constantly. Every other style in this repo uses cursors. See
  [UNIVERSAL.md](../../UNIVERSAL.md#pagination).
- **`total_count` on every list.** It is an expensive query almost nobody needs,
  and once it is in the envelope you can never take it out.
- **Mixed path casing.** The API has both `snake_case` segments
  (`/tokens/permission_groups`, `/custom_trust_store`) and `kebab-case` ones
  (`/abuse-reports`, `/payment-methods`). Pick one.
- **Verbs as path segments.** `/subscriptions/cancel-downgrade`,
  `/payment-methods/{id}/set-as-default`. Model the action as a resource or a
  field.
- **Legacy `X-Auth-Email` + `X-Auth-Key` alongside Bearer tokens.** A global key
  with full account access, still accepted, is the credential that will leak.
  Ship one auth mechanism.
- **The envelope at all, if you do not need `messages`.** Be honest about why
  you want it. If nothing will ever go in `messages` and your status codes are
  already correct, the envelope is a wrapper every client unwraps forever for
  nothing. Cloudflare earns it; most APIs copying the shape do not.

---

## Sources

Cloudflare documentation, read 2026-12-25:
[API index](https://developers.cloudflare.com/api/) ·
[making API calls](https://developers.cloudflare.com/fundamentals/api/how-to/make-api-calls/) ·
[limits](https://developers.cloudflare.com/fundamentals/api/reference/limits/) ·
[creating a token](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/) ·
[edge error responses](https://developers.cloudflare.com/fundamentals/reference/error-responses/)

Measured against the live API, because the documentation does not state it:
whether the envelope carries a correct HTTP status (it does), the shape of an
`errors[]` entry, the `error_chain` member, and the `10404` no-route code. The
pages that would have documented the envelope and pagination —
`/fundamentals/api/reference/errors/` and `.../pagination/` — both return 404,
which is why these came from the wire.

Not verified: the maximum `per_page`, whether cursor pagination exists anywhere
in the API, and whether the legacy global key is formally deprecated. The
`result_info` field list is from response examples, not a specification.
