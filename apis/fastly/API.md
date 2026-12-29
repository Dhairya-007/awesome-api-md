# API.md — Fastly style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a configuration API the way Fastly's works:
> configuration lives in **immutable numbered versions** that you clone, edit,
> validate and activate, and cache invalidation is a first-class API keyed on
> tags the origin attaches to its responses.
>
> **Pick this style when** your API configures something that runs in
> production — a CDN, a proxy, a rules engine, a feature-flag set — where a
> half-applied change is an outage, operators need instant rollback, and
> "what was live at 14:02?" must have an answer.
>
> **Do not pick it when** resources are independent records. Versioning a
> whole configuration as one unit only pays off when its parts must change
> together.

## Identity in one line

`PUT /service/{id}/version/{n}/clone` → edit the new draft → `GET .../validate`
→ `PUT .../activate`; and `POST /service/{id}/purge/{surrogate_key}` to
invalidate everything tagged with a key.

---

## Rules

### Base and authentication

- `https://api.fastly.com`, TLS 1.2 required. No version segment in the path;
  the versioning that matters is of the customer's configuration.
- Authenticate with a custom header: `Fastly-Key: YOUR_FASTLY_TOKEN`.
- Give tokens **scopes**. `global` (the default) can do whatever its creator
  can; `purge_select` can only purge, and only by URL or surrogate key. Issue
  the narrow token to CI and to the origin.
- Offer **automation tokens** for systems — tied to the account, not a person,
  so they survive staff leaving — alongside personal user tokens.

### Configuration is versioned

- A service's configuration is a sequence of numbered versions. Every child
  object — backends, domains, headers, conditions — lives **inside** a
  version: `POST /service/{service_id}/version/{version_id}/backend`.
- The version endpoints:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/service/{service_id}/version` | List versions |
| `POST` | `/service/{service_id}/version` | Create an empty version |
| `GET` | `/service/{service_id}/version/{version_id}` | Get one |
| `PUT` | `/service/{service_id}/version/{version_id}` | Update its `comment` etc. |
| `PUT` | `.../{version_id}/clone` | Copy into a new editable version |
| `GET` | `.../{version_id}/validate` | Check before activating |
| `PUT` | `.../{version_id}/activate` | Make it live |
| `PUT` | `.../{version_id}/deactivate` | Take it down |
| `PUT` | `.../{version_id}/lock` | Freeze it |

- A version object: `number`, `active`, `locked`, `deployed`, `staging`,
  `testing`, `comment`, `service_id`, `created_at`, `updated_at`,
  `deleted_at`.
- **Locked versions are immutable**: "Objects can not be added or edited on
  locked versions." Every child object reports `locked`, so a client knows
  before trying.
- The workflow an agent should implement: clone the active version, make all
  changes on the clone, validate, activate. Rollback is activating the
  previous number. History is the list of versions with their `comment`s.
- Activation is the only step that touches production, and it switches the
  whole configuration at once.
- Allow activation per environment (`.../activate/{environment_name}`) for
  staging before production.

### Cache invalidation: surrogate keys

The second idea worth stealing.

- Let the origin **tag** responses: `Surrogate-Key: template-product
  product-id-724253 offers`. Keys are space-separated, no spaces inside a key,
  each at most 1 KB, the header at most 16 KB.
- Strip `Surrogate-Key` before the response reaches end users (Fastly does,
  except when debugging).
- Purge by tag, not by URL:

| Method | Path | Purges |
|---|---|---|
| `POST` | `/purge/{cached_url}` | One URL |
| `POST` | `/service/{service_id}/purge/{surrogate_key}` | Everything tagged with the key |
| `POST` | `/service/{service_id}/purge` | Up to 256 keys: JSON `{"surrogate_keys": [...]}` or `Surrogate-Key: key_1 key_2` |
| `POST` | `/service/{service_id}/purge_all` | Everything |

- Purge responses carry `status` and an `id` identifying the purge, which is
  what support will ask for.
- Support **soft purge** with `Fastly-Soft-Purge: 1`: mark content stale
  instead of deleting it, so the edge can still serve it if the origin is
  down. Supported for URL, key and batch purges.
- `purge_all` cannot be soft and invalidates everything immediately. Tell
  users that a constant key on every object (`all`) gives a softer
  equivalent.

### Request formats

- Most configuration endpoints accept
  `Content-Type: application/x-www-form-urlencoded` and return JSON — e.g.
  backend create.
- Newer product areas (TLS) use JSON:API: `application/vnd.api+json` with
  `filter[state]=issued` and `page[number]=` parameters
  (`apis/jsonapi` covers that format).
- Batch purge takes `application/json`.

### Lists

- Classic collections take `page`, `per_page`, `sort` (the field) and
  `direction` as query parameters: `GET /service?page=1&per_page=20`.

### Rate limits

- Separate budgets by risk: writes 1,000 per hour by default; reads (`GET`,
  `HEAD`) 6,000 per minute; anonymous 6,000 per minute; URL and key purges an
  average of 100,000 per hour per customer.
- `Fastly-RateLimit-Remaining` and `Fastly-RateLimit-Reset` (Unix timestamp)
  on responses; `429 Too Many Requests` when exceeded.

---

## Recognisable markers

1. `/service/{service_id}/version/{version_id}/...` paths for every config
   object.
2. Clone → edit → validate → activate, with `locked` versions.
3. `Surrogate-Key` tagging and `POST /service/{id}/purge/{key}`.
4. `Fastly-Soft-Purge: 1`.
5. A vendor auth header, `Fastly-Key`, and `purge_select`-scoped tokens.

---

## Do not copy

- **Form-encoded request bodies.** They force flat parameters for nested
  config. Accept JSON.
- **Two API generations side by side.** Form-encoded classic endpoints and
  JSON:API newer ones mean two pagination styles, two error shapes and two
  client code paths. Pick one format for new work.
- **A custom auth header.** `Fastly-Key` works, but `Authorization: Bearer`
  is what proxies, log scrubbers and HTTP libraries already treat as secret.
- **Verbs as `PUT` sub-paths** (`PUT .../activate`). Activation is not an
  idempotent replace of a resource. Use `POST` for actions, or model
  `active_version` as a field you `PATCH`.
- **`Fastly-RateLimit-*` with a Unix reset.** Use the IETF `RateLimit` fields
  with delta-seconds (`apis/rfc6585`).
- **`purge_all` without a soft mode.** One call empties the cache and sends the
  whole load to the origin. If you offer it, require a separate scope and
  confirmation.

---

## Sources

Fastly documentation, read 2026-12-29:
[API reference overview](https://www.fastly.com/documentation/reference/api/) (base URL, `Fastly-Key`, TLS, rate limits) ·
[Purging API](https://www.fastly.com/documentation/reference/api/purging/) ·
[Version API](https://www.fastly.com/documentation/reference/api/services/version/) ·
[Backend API](https://www.fastly.com/documentation/reference/api/services/backend/) ·
[Service API](https://www.fastly.com/documentation/reference/api/services/service/) ·
[API tokens](https://www.fastly.com/documentation/reference/api/auth-tokens/) ·
[Working with surrogate keys](https://www.fastly.com/documentation/guides/full-site-delivery/purging/working-with-surrogate-keys/)

Request content types were confirmed in Fastly's generated Go client,
[fastly/fastly-go](https://github.com/fastly/fastly-go) (`api_backend.go`:
`application/x-www-form-urlencoded`; `api_purge.go`: `application/json` for
batch purge; `api_tls_subscriptions.go`: `application/vnd.api+json`,
`filter[...]`, `page[number]`; `model_purge_response.go`: `status`, `id`).

Not verified:

- The live API (requires a token).
- Allowed values and defaults for `sort` and `direction`, and the values of a
  purge response's `status`, are not documented on the pages read.
- Whether single-URL purge requires authentication was not stated on the
  pages read.
- The error response body format was not documented on any page read and is
  omitted.
