# API.md — Linode (Akamai Cloud) style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an infrastructure API the way the Linode API v4
> works: every list paginated in one `data`/`page`/`pages`/`results` envelope,
> filtering and sorting as a JSON document in an `X-Filter` header, and an
> account-wide event feed for anything that takes time.
>
> **Pick this style when** your clients need rich, ad hoc filtering on many
> collections without you designing query parameters for each, and when a
> single activity log of everything that happened to an account is valuable
> in itself.
>
> **Do not pick it when** your clients are browsers behind caches, or tools
> that cannot set custom headers on `GET`: a filter in a header is invisible to
> URLs, logs and HTTP caches.

## Identity in one line

`GET /v4/linode/instances` with `X-Filter: {"region": "us-ord", "+order_by":
"label"}`, answered with `{"data": [...], "page": 1, "pages": 3, "results":
300}`.

---

## Rules

### URLs

- Version in the path, `v4` for stable and `v4beta` for beta operations, on
  one host: `https://api.linode.com/v4/...`. Every operation accepts both;
  beta-only features are labelled **Beta** in the reference.
- Group resources by product, then plural noun:
  `/v4/linode/instances/{linodeId}`, `/v4/account/events/{eventId}`.
- Verbs on a resource are `POST` sub-paths, not a generic actions endpoint:
  `POST /v4/linode/instances/{linodeId}/boot`, `/reboot`, `/shutdown`. They
  return `200` with an empty object `{}` once the work has **started**.

### Objects

- Integer `id`, a human `label`, `tags`, `created` and `updated` on resources:

  ```jsonc
  {
    "id": 123,
    "label": "example-linode",
    "region": "us-ord",
    "type": "g6-standard-2",
    "image": "linode/debian13",
    "status": "running",
    "tags": [],
    "created": "2018-01-01T00:01:01",
    "updated": "2018-01-01T00:01:01"
  }
  ```

- Catalogue values are readable slugs: regions `us-ord`, plans
  `g6-standard-2`, images namespaced by publisher (`linode/debian13`).
- Field names `snake_case`. Times are ISO 8601 **in UTC**, always, regardless
  of the user's profile timezone.
- Mark fields read-only in the schema. `id`, `region`, `type`, `status`,
  `created` cannot be changed by `PUT`.

### Updates

- Update with `PUT`, sending only the fields you are changing:
  `PUT /v4/linode/instances/{linodeId}` with
  `{"label": "linode123", "watchdog_enabled": true}` → `200` and the full
  updated object.
- **Arrays are replaced, not merged.** Sending `tags` replaces the whole list;
  "you need to include existing `tags` to maintain them." Document this on
  every array field.

### Pagination

- **Every** collection is paginated. There is no unpaginated list.
- `?page=` starts at 1; `?page_size=` defaults to 100, range 25–500.
- One envelope everywhere:

  ```json
  { "data": [ ], "page": 1, "pages": 3, "results": 300 }
  ```

- A `page` beyond the end returns the last page rather than an error.

### Filtering and sorting: `X-Filter`

The distinctive part. Send a JSON object in the `X-Filter` request header:

```http
GET /v4/linode/types
X-Filter: {"+or": [{"vcpus": 1}, {"class": "standard"}], "+order_by": "memory", "+order": "desc"}
```

| Operator | Value | Meaning |
|---|---|---|
| (bare key) | any | Equality: `{"class": "standard"}` |
| `+and` | array | All conditions |
| `+or` | array | Any condition |
| `+gt`, `+gte`, `+lt`, `+lte` | number | Comparisons: `{"memory": {"+gte": 61440}}` |
| `+contains` | string | Substring match |
| `+neq` | string | Exclude matches |
| `+order_by` | string | Sort key; must itself be filterable |
| `+order` | `asc`/`desc` | Default `asc`; requires `+order_by` |

- Several keys in one object are ANDed.
- Reach nested fields with dot notation: `{"entity.type": "linode"}`.
- **Declare which fields are filterable.** The reference labels them
  "Filterable"; the OpenAPI marks them `x-linode-filterable: true`. Only those
  may be used.

### Events: one feed for asynchronous work

- Record every state-changing action as an event at
  `GET /v4/account/events`, kept for 90 days.
- Event fields: `id`, `action` (`linode_boot`, `linode_create`,
  `volume_attach`, ...), `status`, `entity` (`id`, `label`, `type`, `url`),
  `secondary_entity`, `percent_complete`, `time_remaining`, `duration`,
  `message`, `username`, `seen`, `created`.
- `status` values: `scheduled`, `notification`, `started`, `in_progress`,
  `completed`, `finished`, `failed`.
- Clients poll events (filtered by `entity.id` and `action` via `X-Filter`)
  to learn when a `boot` or `create` finished. Mark them read with
  `POST /v4/account/events/{eventId}/seen`.
- Say up front that new `action` values may appear, so clients do not treat
  the enum as closed.

### Errors

```json
{ "errors": [ { "field": "label", "reason": "Label must be unique." } ] }
```

- Always an `errors` array, so validation can report several problems at once.
- `field` names the offending input; omit it when no field is involved.
- `reason` is human-readable.
- `2xx` is success; everything else is an error. Codes documented include
  `400`, `401`, `403`, `404`, `405`, `406`, `415`, `429`, `500`, `504`.

### Authentication and scopes

- `Authorization: Bearer <token>`, a personal access token or OAuth token.
- Scopes are `<area>:read_only` or `<area>:read_write`: `linodes:read_write`,
  `domains:read_only`, `object_storage:read_write`.
- Echo scopes on responses: `X-OAuth-Scopes` (what the token has, `*` for
  everything) and `X-Accepted-OAuth-Scopes` (what this operation needs). A
  `403` then explains itself.

### Rate limits and lifecycle headers

- `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset` (UTC epoch
  seconds), `Retry-After` (seconds); over the limit is `429`.
- Different limits per operation class: 200/min for paginated `GET`s,
  1600/min for everything else, and tighter dedicated limits for expensive
  operations (creating a Linode: 20 per 15 seconds). Publish them.
- Announce retirement with `Deprecation` and `Sunset` response headers; after
  the sunset date the operation returns `404`.
- `X-Spec-Version` reports the API version that handled the request.

---

## Recognisable markers

1. `X-Filter` JSON header with `+or`, `+gte`, `+order_by`.
2. `{"data": [...], "page": 1, "pages": N, "results": M}` on every list.
3. `{"errors": [{"field": ..., "reason": ...}]}`.
4. `POST /linode/instances/{id}/boot` returning `{}`, tracked via
   `/account/events`.
5. `area:read_only` / `area:read_write` scopes echoed in `X-OAuth-Scopes`.

---

## Do not copy

- **Filters in a header.** They cannot be bookmarked, cached or logged with the
  URL, and some HTTP clients strip unknown headers. If you like the JSON
  operators, accept the same document in a query parameter.
- **Total counts on every page.** `pages` and `results` mean counting the
  collection on each request. Fine for account-sized data; drop them at
  scale.
- **`PUT` with partial-update semantics.** It is a `PATCH` in all but name,
  and array replacement surprises people. Use `PATCH` with
  `application/merge-patch+json` (`apis/json-merge-patch`), which has the same
  array rule but a standard name.
- **`Deprecation` as bare Unix epoch.** RFC 9745 defines `Deprecation` as a
  Structured Field Date (`Deprecation: @1688169599`). Send that form, so
  generic clients can parse it.
- **The deprecated `read` field on events** ("always `false`"). Remove fields
  rather than freezing them.
- **`X-RateLimit-*`.** Prefer the IETF `RateLimit` fields (`apis/rfc6585`).

---

## Sources

Linode API v4 reference on Akamai TechDocs, read 2026-12-29:
[Pagination](https://techdocs.akamai.com/linode-api/reference/pagination) ·
[Filtering and sorting](https://techdocs.akamai.com/linode-api/reference/filtering-and-sorting) ·
[Errors](https://techdocs.akamai.com/linode-api/reference/errors) ·
[Rate limits](https://techdocs.akamai.com/linode-api/reference/rate-limits) ·
[Time values](https://techdocs.akamai.com/linode-api/reference/time-values) ·
[Response headers](https://techdocs.akamai.com/linode-api/reference/response-headers) ·
[Get started](https://techdocs.akamai.com/linode-api/reference/get-started) ·
[API summary](https://techdocs.akamai.com/linode-api/reference/api-summary) ·
[Create a Linode](https://techdocs.akamai.com/linode-api/reference/post-linode-instance) ·
[Update a Linode](https://techdocs.akamai.com/linode-api/reference/put-linode-instance) ·
[Boot a Linode](https://techdocs.akamai.com/linode-api/reference/post-boot-linode-instance) ·
[List events](https://techdocs.akamai.com/linode-api/reference/get-events)

Not verified:

- The live API (requires a token). The instance object above is trimmed from
  the documented example fields; the `created` value is the time-values page's
  example.
- The meaning of the documented `299` status sub-page was not read.
- The error example with `field` is illustrative; the documented example is
  `{"errors": [{"reason": "Invalid JSON"}]}`.
- The boot page itself does not mention events; tracking it via
  `/account/events` (action `linode_boot`) is inferred from the events page.
- [RFC 9745](https://www.rfc-editor.org/rfc/rfc9745.html) was checked only
  for its §2.1 syntax, not read in full.
- The old [linode/linode-api-docs](https://github.com/linode/linode-api-docs)
  repository is archived and was not used.
