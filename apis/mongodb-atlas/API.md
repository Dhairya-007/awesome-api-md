# API.md — MongoDB Atlas Administration API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a management API the way the Atlas
> Administration API v2 works: **each resource is versioned separately** by a
> release date in the `Accept` media type, versions move through a published
> lifecycle that ends in `410 Gone`, and errors carry a stable `errorCode`
> constant.
>
> **Pick this style when** different parts of a large control-plane API evolve
> at different speeds, you need to ship a breaking change to one resource
> without bumping the whole API, and you can commit to a fixed deprecation
> window that clients can plan around.
>
> **Do not pick it when** your API is small enough to version as one unit.
> Per-resource dates mean a client may pin a dozen different versions, and
> must look each one up.
>
> **Compared with `apis/stripe`**, which pins one date per account: here the
> date is per **resource**, carried in the media type.

## Identity in one line

`Accept: application/vnd.atlas.2023-02-01+json` on every call, `results` /
`totalCount` / `links` lists, and `{"error": 404, "errorCode":
"RESOURCE_NOT_FOUND", "reason": "Not Found", "detail": ..., "parameters": [...]}`.

---

## Rules

### Base and resources

- HTTPS only, under `https://cloud.mongodb.com/api/atlas/v2/...`. Resources
  nest under organizations and projects: `/api/atlas/v2/orgs`,
  `/api/atlas/v2/groups/{groupId}/clusters`. A project is a "group" in the
  URLs; the spec notes "Groups and projects are synonymous terms." IDs are
  24-hex-digit strings.
- `GET` read, `POST` create, `PUT` replace, `PATCH` update the given fields,
  `DELETE` remove, `HEAD` headers only. Not every resource supports every
  method; document which.
- `Content-Type: application/json` on bodies.
- **Reject unknown fields** with `400` rather than ignoring them. A typo in a
  field name then fails loudly instead of silently doing nothing.
- Dates are ISO 8601 strings in UTC. Clients must not depend on field order.

### Versioning per resource, in the media type

The idea worth stealing.

- A client selects a version with the vendor media type in `Accept`:
  `Accept: application/vnd.atlas.<yyyy-mm-dd>+json`, where the date is the
  **release date of that resource's version**, listed in the reference and
  changelog.

  ```bash
  curl -H "Accept: application/vnd.atlas.2023-02-01+json" \
       -H "Authorization: Bearer $TOKEN" \
       "https://cloud.mongodb.com/api/atlas/v2/groups/$GROUP_ID/clusters"
  ```

- A request that omits the version, or names one that does not exist, gets
  **`406 Not Acceptable`**. There is no silent default.
- Breaking changes ship only as a new dated version of that resource. A
  stable version receives only non-breaking changes.
- Preview endpoints use `Accept: application/vnd.atlas.preview+json` and are
  not for production; they may change with about 30 days' notice.

### A published lifecycle

| State | Meaning |
|---|---|
| preview | Evaluation only; short deprecation window |
| stable | Supported for production; non-breaking changes only |
| deprecated | Automatically, when a newer stable version of the resource ships |
| sunset | Removed one year after deprecation; requests get **`410 Gone`** |

- Announce deprecation on every response from a deprecated version:

  ```http
  Deprecation: Wed, 1 Feb 2023 00:00:00 GMT
  Sunset: Sun, 1 Jun 2025 00:00:00 GMT
  ```

- State the support period as a number (Atlas: twelve months after
  deprecation for new versions) so clients can schedule upgrades.

### Lists

- `pageNum` (1-based, default 1), `itemsPerPage` (default 100, maximum 500),
  `includeCount` (default `true`).
- Response:

  ```jsonc
  {
    "results": [ /* entities */ ],
    "totalCount": 42,
    "links": [ { "rel": "self", "href": "https://cloud.mongodb.com/api/atlas/v2/..." } ]
  }
  ```

- `links` is an array of `{rel, href}` objects with one to three relations:
  `self` (always), `previous` (omitted on the first page), `next` (omitted on
  the last).
- No results is `200` with an empty `results` array, never `404`.
- Let clients turn the count off (`includeCount=false`) when they do not
  need it.

### Envelope for limited clients

- `?envelope=true` wraps the response for clients that cannot read HTTP
  status or headers: a single entity becomes `{"status": ..., "content":
  ...}`; a list gains a `status` field.
- `?pretty=true` pretty-prints; whitespace is stripped by default.

### Errors

```json
{
  "detail": "Cannot find resource /api/atlas/v1.0/softwareComponents/version.",
  "error": 404,
  "errorCode": "RESOURCE_NOT_FOUND",
  "parameters": [ "/api/atlas/v1.0/softwareComponents/version" ],
  "reason": "Not Found"
}
```

| Field | Type | Meaning |
|---|---|---|
| `error` | integer | The HTTP status, repeated |
| `reason` | string | The status text |
| `errorCode` | string | `UPPER_SNAKE` named constant — what clients branch on |
| `detail` | string | Human-readable description |
| `parameters` | array | The values interpolated into `detail`, in order |

- `parameters` lets a client extract the values (a path, a wait time) without
  parsing `detail`.
- Publish the full list of `errorCode` values.

### Rate limits

- Token buckets per **endpoint set** and **scope** (organization, project,
  user or IP): a `capacity`, a `refillRate` and a `refillDurationSeconds`.
  Two endpoints share a bucket only if they share both.
- Send `RateLimit-Limit` and `RateLimit-Remaining` when you can, and
  `Retry-After` in seconds on `429`. Tell clients the headers may be absent.
- `429` body: `errorCode: "RATE_LIMITED_TOKEN_BUCKET"`, with `parameters`
  `[path, retryAfter, capacity, refillRate, refillSeconds]`.
- Expose the limits that apply to the caller: `GET /api/atlas/v2/rateLimits`.
- Say that limits are not part of the contract and may change.

### Authentication

- Prefer **service accounts**: OAuth 2.0 client credentials, a client ID and
  rotatable secret, access tokens valid one hour, sent as
  `Authorization: Bearer`. No refresh tokens; request a new token near expiry.
- Legacy API keys (public + private key) use HTTP Digest, so the private key
  never crosses the network.

---

## Recognisable markers

1. `Accept: application/vnd.atlas.YYYY-MM-DD+json`, with `406` if missing.
2. `Deprecation` and `Sunset` headers, then `410 Gone` after sunset.
3. `{"results": [...], "totalCount": N, "links": [...]}`.
4. Errors with `error`, `errorCode`, `reason`, `detail`, `parameters`.
5. `/groups/{groupId}/...` paths and `?envelope=true`.

---

## Do not copy

- **`406` for a missing version.** Strict, but every first `curl` a newcomer
  types fails. Pin new credentials to the current version by default and
  require the header only to change it.
- **"group" in URLs for what the product calls a project.** A rename that never
  reached the API. Name paths after the concepts users see.
- **`error` holding the status number.** A field called `error` that is an
  integer surprises everyone. Put the status in `status`, or omit it; it is
  already in the status line.
- **The `envelope=true` mode.** It exists for clients that cannot read status
  codes. Very few such clients remain; it doubles the response shapes.
- **Inconsistent support periods in the docs.** The versioning page says both
  "up to twelve months" and twenty-four months for the first releases.
  Publish one table.
- **HTTP Digest.** Harder to implement than bearer tokens and weak by modern
  standards; Atlas itself calls API keys legacy.

---

## Sources

MongoDB Atlas documentation, read 2026-12-29:
[Atlas Administration API overview](https://www.mongodb.com/docs/atlas/api/atlas-admin-api-ref/)
(methods, conventions, lists, envelope, errors, response codes) ·
[API versioning overview](https://www.mongodb.com/docs/atlas/api/versioned-api-overview/)
(Accept header, `406`, lifecycle, `Deprecation`/`Sunset`, `410`) ·
[API rate limits](https://www.mongodb.com/docs/atlas/api/api-rate-limit/)
(token buckets, headers, `RATE_LIMITED_TOKEN_BUCKET`, `/rateLimits`) ·
[API authentication methods](https://www.mongodb.com/docs/atlas/api/api-authentication/)
(service accounts, Digest API keys)

Also read: the v2 OpenAPI document,
[mongodb/openapi `openapi/v2.json`](https://github.com/mongodb/openapi/blob/main/openapi/v2.json),
for the `/api/atlas/v2/groups/{groupId}/clusters` path and its parameters
(`envelope`, `includeCount`, `itemsPerPage`, `pageNum`, `pretty`), the
`Link` schema (`rel`, `href`) and the `groupId` description.

Not verified:

- The live API (requires credentials).
- The token endpoint URL for service accounts (on the "Generate Service
  Account Token" page, not read).
- The response `Content-Type` (not documented on the pages read).
- The meaning of each `RATE_LIMITED_TOKEN_BUCKET` parameter is inferred from
  the sample's `detail` text.
