# API.md — HCP Terraform (Terraform Cloud) style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a workflow API the way HCP Terraform's v2 API
> works: JSON:API documents with `dash-case` attributes, long-running **runs**
> modelled as an explicit state machine, and every object telling the caller
> what it is allowed to do next.
>
> **Pick this style when** your API drives multi-step jobs with human gates —
> plan, review, approve, apply; build, test, deploy — that CI systems and a web
> UI both use, and where hiding whether a resource exists matters as much as
> access control.
>
> **Do not pick it when** your consumers are simple scripts. JSON:API's
> `data`/`attributes`/`relationships` nesting is heavy for a single field
> change.
>
> **Pair it with** `apis/jsonapi` for the base format. This file covers what
> HCP Terraform adds on top.

## Identity in one line

`POST /api/v2/runs` with a JSON:API document, then `POST
/runs/:run_id/actions/apply` when `actions.is-confirmable` is true; a `404` for
anything you may not see.

---

## Rules

### Base, version, format

- `https://app.terraform.io/api/v2/...`. Every v2 endpoint uses the `/api/v2`
  prefix.
- Bodies are JSON:API (`Content-Type: application/vnd.api+json`): a top-level
  `data` with `type`, and usually `attributes` and `relationships`.
- `type` values are plural, `dash-case`: `runs`, `workspaces`,
  `configuration-versions`.
- **Attribute names are `dash-case`**: `is-destroy`, `auto-apply`,
  `status-timestamps`, `has-changes`, `trigger-reason`.
- IDs are prefixed strings: `ws-6jrRyVDv1J8zQMB5` for workspaces, `cv-...`
  for configuration versions.
- Human-chosen names can appear in paths where they are unique within a
  parent: `POST /organizations/:organization_name/workspaces`.

```json
{
  "data": {
    "type": "runs",
    "attributes": { "message": "Custom message", "is-destroy": false },
    "relationships": {
      "workspace": { "data": { "type": "workspaces", "id": "ws-6jrRyVDv1J8zQMB5" } }
    }
  }
}
```

### Long-running work is a state machine

- A run is created (`201`) and then moves through **named statuses**
  (`data.attributes.status`): `pending`, `fetching`, `plan_queued`,
  `planning`, `planned`, `cost_estimating`, `cost_estimated`,
  `policy_checking`, `policy_override`, `policy_soft_failed`,
  `policy_checked`, `confirmed`, `apply_queued`, `applying`, `applied`, and
  the terminal `planned_and_finished`, `discarded`, `errored`, `canceled`,
  `force_canceled`.
- Publish the full list with a meaning for each, and which are final.
  Clients poll until a final state.
- Record when each state was entered in `status-timestamps`.
- Status values are `snake_case` even though attribute names are
  `dash-case`. Keep enum values and field names in separate conventions on
  purpose, and document it.

### Verbs are `actions/` sub-resources

- Transitions a human or CI triggers are `POST` to an `actions` path with no
  body: `POST /runs/:run_id/actions/apply`, `/discard`, `/cancel`,
  `/force-cancel`, `/force-execute`;
  `POST /workspaces/:workspace_id/actions/lock`, `/unlock`.
- Return `202 Accepted` with no body when the transition is queued.
- Return **`409 Conflict`** when the object is not in a state that allows the
  transition — "the run isn't paused for confirmation", "Workspace already
  locked".
- Escalating verbs exist separately (`cancel` then `force-cancel` after a
  cool-off) rather than as a flag on the gentle one.

### Tell the client what it can do

- Embed **`actions`** — booleans for what the object's state allows:
  `is-confirmable`, `is-cancelable`, `is-discardable`,
  `is-force-cancelable`.
- Embed **`permissions`** — booleans for what *this caller* may do:
  `can-apply`, `can-cancel`, `can-discard`, `can-force-cancel`,
  `can-update`, `can-force-delete`.
- UIs render buttons from these instead of reimplementing the state machine
  and the permission model client-side. The server stays the only authority.

### Access control by obscurity

- A resource the caller cannot access returns **`404`**, identical to a
  resource that does not exist, so callers cannot probe for names or IDs.
- Missing plan entitlements also return `404` for that feature's endpoints.
- `401` means only "your token is missing or invalid".

### Tokens by purpose

- `Authorization: Bearer <token>`.
- Several token types with different reach: **user** tokens (many per user,
  act as the user), **team** tokens (one per team, for CI plans and applies),
  **organization** tokens (one per org, manage teams and workspaces, cannot
  plan or apply), **audit trail** tokens (read audit trails only).
- Pre-signed blob URLs (state downloads) need no bearer token, expire after 25
  hours, and must be treated as secrets.

### Lists, search, include

- `page[number]` (default first page) and `page[size]` (default 20, max 100).
- Return `links` (`self`, `first`, `prev`, `next`, `last`) and
  `meta.pagination` (`current-page`, `prev-page`, `next-page`,
  `total-pages`, `total-count`).
- Filter with `filter[...]` and search with `search[...]`:
  `?filter[project][id]=...`, `?search[name]=prod`, `?search[tags]=...`.
  `search[name]` is fuzzy; say so.
- Sideload with `?include=users`; related objects arrive in `included`.
- Give resources `links.self` (API) and `links.self-html` (the web UI page).

### Errors and limits

- JSON:API `errors` array with `status`, `title`, `detail`.
- `422` for a malformed body.
- 30 requests per second per **user** (not per token) on most endpoints, with
  lower limits on sensitive ones (two-factor: 5 per minute). `429` with a
  JSON:API error; `x-ratelimit-limit` header.

---

## Recognisable markers

1. `/api/v2/` JSON:API with `dash-case` attributes and `snake_case` statuses.
2. `POST /:type/:id/actions/:verb` → `202`, or `409` in the wrong state.
3. `actions.is-*` and `permissions.can-*` on every object.
4. `404` for "not allowed", `401` only for bad tokens.
5. Prefixed IDs (`ws-`, `cv-`) and `links.self-html`.

---

## Do not copy

- **Two naming conventions in one payload.** `dash-case` attributes with
  `snake_case` status values confuse code generators and humans. Pick one.
- **`dash-case` attributes at all.** They are not valid identifiers in most
  languages, so every client maps them. Use `camelCase` or `snake_case`.
- **Rate limits per user, not per token.** A CI job and a person sharing an
  account throttle each other. Limit per credential.
- **Only `x-ratelimit-limit`.** Without remaining and reset, clients learn the
  limit by hitting it. Send the IETF `RateLimit` fields (`apis/rfc6585`).
- **`total-count` and `total-pages` on every list.** Counting gets expensive;
  make it opt-in.
- **Fuzzy `search[name]` as the only name lookup.** Provide an exact-match
  filter too, or scripts pick the wrong workspace.

---

## Sources

HashiCorp developer documentation, read 2026-12-29:
[API overview](https://developer.hashicorp.com/terraform/cloud-docs/api-docs)
(base path, authentication, token types, JSON:API, response codes, errors,
rate limiting, pagination, inclusion) ·
[Runs API](https://developer.hashicorp.com/terraform/cloud-docs/api-docs/run)
(states, create, actions, attributes) ·
[Workspaces API](https://developer.hashicorp.com/terraform/cloud-docs/api-docs/workspaces)
(create, list parameters, lock, `links`, `permissions`).

Not verified:

- The live API (requires a token).
- The run status list above omits some documented intermediate states
  (`pre_plan_*`, `post_plan_*`, `tf_policy_*`, `queuing`,
  `fetching_completed`, `planned_and_saved`); read the Runs page for all.
- Response codes for `actions/unlock` were not read (the page was truncated).
- Whether `x-ratelimit-remaining` / `-reset` are sent was not documented on
  the overview page.
- The `run-` ID prefix was not seen in the pages read and is not claimed.
