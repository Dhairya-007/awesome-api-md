# API.md — DigitalOcean style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an infrastructure API the way DigitalOcean's v2
> API works: plain JSON resources keyed by their own name, slugs for the
> catalogue, and long-running work exposed as first-class **action** objects.
>
> **Pick this style when** you are building a developer-facing cloud or
> infrastructure API that should be learnable from `curl` in an afternoon,
> where most operations are CRUD and the slow ones (boot, resize, snapshot)
> need to be pollable.
>
> **Do not pick it when** you need strong evolution guarantees or very large
> collections. Page-number pagination with a total count, and a single `v2`
> forever, are the costs of the simplicity.

## Identity in one line

`{"droplet": {...}}` for one, `{"droplets": [...], "links": {...}, "meta":
{"total": 43}}` for many, and `POST /v2/droplets/{id}/actions` with
`{"type": "reboot"}` for anything that is not CRUD.

---

## Rules

### URLs and methods

- One version segment, plural nouns: `GET /v2/droplets`,
  `GET /v2/droplets/$DROPLET_ID`, `POST /v2/domains`.
- Methods mean exactly their HTTP meaning:
  - `GET` is read-only.
  - `DELETE` is idempotent; a successful delete is `204` with an empty body.
  - `PUT` sets the full state and is idempotent.
  - `PATCH` exists only where a resource supports partial modification.
  - `HEAD` returns the same headers as `GET` — rate limits, pagination — so
    clients can check them cheaply.
- Request bodies are JSON with `Content-Type: application/json`. Filters go
  in the query string: `/v2/images?private=true`.

### Response roots

- Wrap every response in a key named after the resource: **singular** for one
  object, **plural** for a collection.

  ```jsonc
  // GET /v2/droplets/3164444
  { "droplet": { "id": 3164444, "name": "example.com" } }

  // GET /v2/droplets
  { "droplets": [ { "name": "example.com" }, { "name": "second.com" } ],
    "links": { "pages": { "next": "https://api.digitalocean.com/v2/droplets?page=2",
                          "last": "https://api.digitalocean.com/v2/droplets?page=3" } },
    "meta": { "total": 43 } }
  ```

- Field names are `snake_case`. Timestamps are ISO 8601 strings
  (`"started_at": "2020-11-14T16:29:21Z"`).
- Refer to catalogue items by **slug**, not opaque ID: regions `nyc3`, sizes
  `s-1vcpu-1gb`, images `ubuntu-20-04-x64`. Slugs are readable in scripts and
  stable enough to hard-code.

### Pagination

- Page-number pagination: `?page=2&per_page=50`. Default 20, maximum 200.
- When a collection fits in one page, omit `links` entirely.
- Otherwise return `links.pages` with only the relations that make sense:
  `first`, `prev`, `next`, `last`. The first page has no `first` or `prev`.
- Return `meta.total`, the total count, on collections.

### Long-running work: actions

The idea worth stealing.

- An operation that takes time is **accepted**, not completed: return `202
  Accepted` and the resource in its pending state. "202 does not indicate the
  success or failure of the operation."
- Tell the caller where to watch: `links.actions` is an array of
  `{ "id": 7515, "rel": "create", "href": "https://api.digitalocean.com/v2/actions/7515" }`.
- An **action** is its own resource, at `/v2/actions/{id}` and scoped under
  the resource:

  ```json
  {
    "action": {
      "id": 36804636,
      "status": "in-progress",
      "type": "create",
      "started_at": "2020-11-14T16:29:21Z",
      "completed_at": null,
      "resource_id": 3164444,
      "resource_type": "droplet",
      "region_slug": "nyc3"
    }
  }
  ```

- `status` is a closed enum: `in-progress`, `completed`, `errored`.
- Non-CRUD verbs are **posted as actions**, discriminated by `type`:
  `POST /v2/droplets/$DROPLET_ID/actions` with `{"type": "power_off"}`,
  `{"type": "resize", "size": "<size slug>", "disk": true}`, `{"type": "snapshot"}`. The
  response is `201` with the new action.
- Document what each action guarantees. DigitalOcean's `shutdown` "guarantees
  that the command is issued, not that it succeeds"; the recommended sequence
  is `shutdown`, wait, then `power_off`.

### Bulk by tag

- Tags are the bulk mechanism. Pass `tag_name` to act on everything tagged:
  `POST /v2/droplets/actions?tag_name=web` with `{"type": "power_cycle"}`, or
  `DELETE /v2/droplets?tag_name=web` (`204`).
- Allow only a safe subset of actions in bulk, and say which.
- Multi-create sends `names` (array, up to ten) instead of `name` and returns
  `droplets` plus one action link per create.

### Errors

```http
HTTP/1.1 403 Forbidden

{ "id": "forbidden", "message": "You do not have access for the attempted action.", "request_id": "..." }
```

- `id` is a short `snake_case` identifier corresponding to the status:
  `not_found` for `404`, `forbidden`, `too_many_requests`.
- `message` is for humans and includes how to fix it where possible.
- `request_id`, where available, is what support asks for.

### Authentication and scopes

- `Authorization: Bearer $DIGITALOCEAN_TOKEN` on every request.
- **Prefix tokens by kind**: `dop_v1_` personal access tokens, `doo_v1_`
  OAuth application tokens, `dor_v1_` refresh tokens. A leaked token is
  classifiable at a glance and greppable by secret scanners.
- Scopes are `<resource>:<verb>` and map onto CRUD:
  `droplet:read` (GET), `droplet:create` (POST), `droplet:update`
  (PUT/PATCH), `droplet:delete` (DELETE). Document the scopes each endpoint
  needs; dangerous actions can require extra ones (`restore` needs
  `droplet:admin`).

### Rate limits

- Limit per token, with two windows: 5,000 requests per hour and 250 per
  minute.
- Send `ratelimit-limit`, `ratelimit-remaining` and `ratelimit-reset` on every
  response. Over the limit is `429` with
  `{"id": "too_many_requests", "message": "API Rate limit exceeded."}`, and
  `retry-after` in seconds when the burst window tripped.
- Document stricter per-endpoint limits separately (DigitalOcean lists SSH key
  listing and CDN purge).

### CORS

- Support CORS so browser dashboards can call you, and list rate-limit and
  pagination headers in `Access-Control-Expose-Headers`.

---

## Recognisable markers

1. Singular/plural resource roots: `{"droplet": ...}` vs `{"droplets": [...]}`.
2. `202 Accepted` plus `links.actions` for slow creates.
3. `POST /{resource}/{id}/actions` with a `type` discriminator for verbs.
4. Slugs for regions, sizes and images (`nyc3`, `s-1vcpu-1gb`).
5. `links.pages.{first,prev,next,last}` and `meta.total`.

---

## Do not copy

- **`ratelimit-reset` as a Unix epoch of the oldest request.** Each request has
  its own one-hour timer, so the reset value moves in surprising ways and
  needs synchronised clocks. Use the IETF `RateLimit` fields with
  delta-seconds (`apis/rfc6585`).
- **Page numbers and `meta.total` on big collections.** Fine for a few hundred
  Droplets; expensive and unstable under inserts at scale. Use cursors.
- **`id` meaning two things.** Errors use `id` for the error code while every
  resource uses `id` for its primary key. Call the error field `code`.
- **Resource-named roots everywhere.** They make every client unwrap a
  different key. If you have no legacy, a uniform `data` key is easier to
  generate clients for.
- **Integer IDs for some resources, UUIDs for others.** Droplets and actions
  are integers, VPCs are UUIDs (`vpc_uuid`). Pick one ID type.

---

## Sources

Read 2026-12-29, from DigitalOcean's public OpenAPI source
([digitalocean/openapi](https://github.com/digitalocean/openapi), which
generates the [API reference](https://docs.digitalocean.com/reference/api/digitalocean/)):

- [`specification/description.yml`](https://github.com/digitalocean/openapi/blob/main/specification/description.yml)
  — Requests, HTTP Statuses, Responses, Meta, Links & Pagination, Rate Limit,
  Parameters, CORS.
- [`DigitalOcean-public.v2.yaml`](https://github.com/digitalocean/openapi/blob/main/specification/DigitalOcean-public.v2.yaml)
  — `bearer_auth` security scheme (token prefixes, scopes).
- [`resources/actions/models/action.yml`](https://github.com/digitalocean/openapi/blob/main/specification/resources/actions/models/action.yml)
  and [`shared/models/action_link.yml`](https://github.com/digitalocean/openapi/blob/main/specification/shared/models/action_link.yml).
- [`resources/droplets/droplets_create.yml`](https://github.com/digitalocean/openapi/blob/main/specification/resources/droplets/droplets_create.yml),
  [`dropletActions_post.yml`](https://github.com/digitalocean/openapi/blob/main/specification/resources/droplets/dropletActions_post.yml),
  [`dropletActions_post_byTag.yml`](https://github.com/digitalocean/openapi/blob/main/specification/resources/droplets/dropletActions_post_byTag.yml),
  [`droplets_destroy_byTag.yml`](https://github.com/digitalocean/openapi/blob/main/specification/resources/droplets/droplets_destroy_byTag.yml),
  and the cURL example for droplet create.

Not verified against the live API: every call needs a token. The single
`droplets` list example above is assembled from the documented shapes, not
captured. The action `status` example value `in-progress` is the model's
default; the documented example shows `completed`.
