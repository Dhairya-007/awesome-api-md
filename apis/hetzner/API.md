# API.md — Hetzner Cloud style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an infrastructure API the way the Hetzner Cloud
> API works: every state change returns an **Action** to wait on, resources
> carry Kubernetes-style labels you can select on, and errors use one closed
> table of `snake_case` codes per status.
>
> **Pick this style when** you run a cloud or orchestration API where most
> writes are asynchronous, clients are scripts and Terraform providers that
> wait on completion, and grouping by labels matters more than rich queries.
>
> **Do not pick it when** your writes are synchronous. Wrapping every change
> in an Action object is overhead you do not need.
>
> **Compared with `apis/digitalocean`**, which shares the resource-root
> envelope: here each verb is its own URL (`/actions/poweron`) rather than a
> `type` in one actions body, the Action reports `progress` and the
> `resources` it touches, and a running Action **locks** the resource (`423`).

## Identity in one line

`POST /v1/servers/{id}/actions/poweron` → `201 {"action": {"command":
"start_resource", "status": "running", "progress": 0, "resources": [...]}}`,
then poll until `success` or `error`.

---

## Rules

### URLs and objects

- `https://api.hetzner.cloud/v1/...`, plural nouns: `/v1/servers`,
  `/v1/servers/{id}`, `/v1/volumes`.
- Wrap responses in a root named after the resource: `{"server": {...}}`,
  `{"servers": [...], "meta": {...}}`.
- `snake_case` fields, integer `id`s, RFC 3339 timestamps
  (`"started": "2016-01-30T23:55:00Z"`).
- Catalogue items are short names: location `nbg1`, server type `cpx22`,
  image `ubuntu-24.04`.
- Scope tokens to **one project**. A token sees only that project's
  resources; another project needs another token.

### Writes return Actions

- Anything that changes infrastructure returns an **Action** describing the
  asynchronous work:

  ```json
  {
    "action": {
      "id": 42,
      "command": "start_resource",
      "status": "running",
      "progress": 0,
      "started": "2016-01-30T23:55:00Z",
      "finished": null,
      "resources": [ { "id": 42, "type": "server" } ],
      "error": null
    }
  }
  ```

- `status` is `running`, `success` or `error`. On `error`, the `error` object
  carries `code` and `message` (`"action_failed"`).
- `resources` lists every resource the Action touches, as `{id, type}` pairs.
- Creates return the resource **and** its Action: `POST /v1/servers` →
  `201` with `server`, `action`, `next_actions` and, where relevant,
  `root_password` (shown once).
- Deletes return `200` with an `action`, not `204`.
- Tell clients to wait for `success` before relying on the change, and not
  to poll too fast — polling counts against the rate limit.

### Verbs are action URLs

- One `POST` URL per verb under `/{resource}/{id}/actions/`:
  `.../actions/poweron`, `/poweroff`, `/shutdown`, `/reboot`, `/reset`,
  `/rebuild`, `/change_type`, `/create_image`, `/enable_backup`,
  `/attach_to_network`, `/change_protection`.
- List and fetch them: `GET /v1/servers/{id}/actions`,
  `GET /v1/servers/{id}/actions/{action_id}`, and across a resource type at
  `GET /v1/servers/actions`.
- `PUT /v1/servers/{id}` only edits plain attributes (`name`, `labels`).
  Everything with side effects is an action.

### Locking and protection

- While an Action runs, the resource is locked. A conflicting request gets
  `423` with code `locked`. Clients retry after the running Action finishes.
- Let owners protect resources from deletion or rebuild
  (`change_protection`); a protected operation gets `423 protected`.

### Labels

- Every resource has `labels`: a map of string to string.

  ```json
  { "labels": { "environment": "development", "example.com/my": "label", "just-a-key": "" } }
  ```

- Keys are an optional DNS-subdomain prefix plus `/` plus a name of at most
  63 characters, alphanumeric at both ends with `-`, `_`, `.` inside. Values
  are at most 63 characters, same alphabet, may be empty.
- Keys and values are case sensitive. Reserve your own prefix
  (`hetzner.cloud/` is reserved there).
- Filter collections with `label_selector`:

  | Expression | Matches |
  |---|---|
  | `k=v` / `k==v` | Value equals |
  | `k!=v` | Key present and value differs |
  | `k` / `!k` | Key present / absent |
  | `k in (v1,v2)` / `k notin (v1,v2)` | Set membership; `notin` requires the key |
  | `k1==v,!k2` | Comma means AND |

### Query parameters

- Array parameters repeat: `?type=uploaded&type=managed`.
- Sort with `sort=field[:asc|:desc]`, repeatable, applied in order:
  `?sort=status:asc&sort=command:desc`. Document which fields are sortable.
- Invalid sorting (contradictory orders) is ignored, not rejected.

### Pagination

- `page` (from 1) and `per_page` (default 25, maximum 50). Invalid values fall
  back to the defaults rather than erroring.
- Return `meta.pagination` in the body:

  ```json
  { "servers": [], "meta": { "pagination": {
      "page": 2, "per_page": 25, "previous_page": 1, "next_page": 3,
      "last_page": 4, "total_entries": 100 } } }
  ```

- `previous_page`, `next_page`, `last_page` and `total_entries` may be `null`
  at the edges or when the total is unknown. Make that explicit so clients do
  not depend on a count.

### Errors

```json
{
  "error": {
    "code": "invalid_input",
    "message": "invalid input in field 'broken_field': is too long",
    "details": { "fields": [ { "name": "broken_field", "messages": ["is too long"] } ] }
  }
}
```

- `code` is machine-parsable, `message` is for humans, and the shape of
  `details` **depends on `code`** — document each.
- Publish the whole table, status by status. Hetzner's includes:

| Status | `code` |
|---|---|
| `400` | `json_error` |
| `401` | `unauthorized` |
| `403` | `forbidden`, `maintenance`, `resource_limit_exceeded` |
| `404` | `not_found` |
| `409` | `uniqueness_error`, `conflict` (changed during request — retry) |
| `410` | `deprecated_api_endpoint` (with `details.announcement` URL) |
| `412` | `resource_unavailable` |
| `422` | `invalid_input`, `service_error`, `unsupported_error` |
| `423` | `locked`, `protected` |
| `429` | `rate_limit_exceeded` |
| `5xx` | `server_error`, `bad_gateway`, `unavailable`, `timeout` |

- Add operation-specific codes to each endpoint's docs
  (`placement_error`, `primary_ip_assigned`).

### Rate limits

- 3600 requests per hour per project, refilling **gradually** — one per
  second — rather than resetting at a boundary. Bursts are allowed.
- `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset` (Unix
  timestamp of full recovery); `429` when exhausted.

---

## Recognisable markers

1. `POST /{resource}/{id}/actions/{verb}` returning `{"action": ...}`.
2. Action objects with `command`, `progress`, `resources` and
   `running`/`success`/`error`.
3. `423 locked` while another Action runs.
4. `labels` maps and a `label_selector` query language.
5. `meta.pagination` with nullable `next_page` and `total_entries`.

---

## Do not copy

- **The `Link` pagination header.** Hetzner sends it but has announced its
  deprecation in favour of `meta.pagination`. Choose one mechanism at the
  start.
- **Silently correcting bad input.** Invalid `page` becomes 1, invalid
  `per_page` becomes the default, contradictory `sort` is ignored. Reject with
  `400` and say why; silent fallback hides client bugs.
- **`RateLimit-*` names with pre-standard semantics.** The names match the
  IETF draft but `RateLimit-Reset` is a Unix timestamp. Use the current
  draft's `RateLimit` / `RateLimit-Policy` fields (`apis/rfc6585`).
- **`423` for "busy".** WebDAV's Locked works, but generic clients do not
  know to retry it. If you copy it, send `Retry-After`.
- **Inconsistent parameter names in your own docs.** Hetzner's query
  parameter example uses `page_size=12` while the pagination section
  specifies `per_page`. Generate examples from the schema.

---

## Sources

Read 2026-12-29: the Hetzner Cloud API OpenAPI document,
[`cloud.spec.json`](https://docs.hetzner.cloud/cloud.spec.json) (info version
1.0.0), which renders the [API reference](https://docs.hetzner.cloud/reference/cloud).
Sections read from its overview: Authentication, Query Parameters, Errors and
Error Codes, Actions, Labels, Label Selector, Pagination, Rate Limiting,
Sorting, Deprecation Notices. Operations read: `POST /servers`,
`PUT /servers/{id}`, `DELETE /servers/{id}`, `POST
/servers/{id}/actions/poweron` (Action schema), the `/servers` path list.

Not verified:

- The live API (requires a project token).
- The [changelog entry](https://docs.hetzner.cloud/changelog#2026-10-12-link-header-deprecation)
  announcing the `Link` header deprecation was linked from the overview, not
  read.
- The `423 locked` retry advice is inferred from the error table's
  description ("there is already an Action running").
- The `next_actions` semantics (follow-up Actions after create) were seen as a
  field name only.
