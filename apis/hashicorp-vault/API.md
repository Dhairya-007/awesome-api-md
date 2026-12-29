# API.md — HashiCorp Vault style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a secrets or credentials API the way Vault's
> HTTP API works: everything is a **path**, every secret it hands out comes
> with a **lease** that can be renewed or revoked, and authorization is
> decided by matching the path and HTTP verb against policies.
>
> **Pick this style when** your API issues things that must expire — database
> credentials, cloud keys, certificates, short-lived tokens — and you need to
> revoke them individually or by prefix, audit who got what, and hand them
> over without the intermediary seeing them.
>
> **Do not pick it when** you serve ordinary business resources. A path
> namespace with pluggable engines and leases on every read is a lot of
> machinery for a CRUD API.

## Identity in one line

`GET /v1/database/creds/readonly` with `X-Vault-Token`, answered with
`{"lease_id": ..., "renewable": true, "lease_duration": 3600, "data": {...}}`;
renew with `POST /v1/sys/leases/renew`, revoke by prefix.

---

## Rules

### Paths, not resources

- One prefix: `/v1/`. After it, the first segment selects a **mounted
  engine** at an operator-chosen path (`/v1/secret/...`, `/v1/database/...`,
  `/v1/aws/...`) and the engine owns the rest. System endpoints live under
  `/v1/sys/`, auth methods under `/v1/auth/`.
- Make paths self-describing verbs where they create something:
  `/database/creds/:name` *generates* credentials on read.
- Multi-tenancy is a header, not a path prefix: `X-Vault-Namespace: admin`
  makes the request path relative to that namespace.
- `?help=1` on any path returns its help text.

### Methods

- `GET` read, `POST`/`PUT` write (treated as synonyms), `DELETE` delete,
  `PATCH` partial update where supported.
- A custom **`LIST`** method for listing keys under a path, with
  `GET ?list=true` as the equivalent for clients that cannot send it. Keys
  ending in `/` are folders.
- Never put sensitive values in a `GET` query string; take them in a body.

### The response envelope

Every response uses the same top-level shape:

```jsonc
{
  "request_id": "…",
  "lease_id": "",          // non-empty when the secret is leased
  "renewable": false,
  "lease_duration": 0,     // seconds
  "data": { /* engine-specific */ },
  "wrap_info": null,
  "warnings": [ "…" ],     // non-fatal problems, e.g. a policy that does not exist
  "auth": null             // populated by login and token-create
}
```

- `warnings` lets a request succeed while still telling the caller something
  is off. Use it instead of failing on a soft problem.
- Logins put the token in `auth`: `client_token`, `accessor`, `policies`,
  `token_policies`, `metadata`, `lease_duration`, `renewable`,
  `entity_id`, `token_type`, `orphan`.

### Leases

The idea worth stealing.

- A **dynamic** secret (generated on demand) comes with a `lease_id`, a
  `lease_duration` in seconds and a `renewable` flag.
- Lease IDs are paths: the prefix is always where the secret was requested
  (`aws/creds/deploy/abcd-1234...`). That makes **revoke by prefix** possible:
  `POST /v1/sys/leases/revoke-prefix/aws/` kills every credential that engine
  issued.
- Renew: `POST /v1/sys/leases/renew` with
  `{"lease_id": "...", "increment": 1800}`. The increment is **advisory**; the
  server may grant less. Return the new `lease_duration` and tell clients to
  read it rather than assume.
- Revoke one: `POST /v1/sys/leases/revoke`. Look one up:
  `POST /v1/sys/leases/lookup`.
- Revocation invalidates the secret immediately, at the source (the database
  user is dropped), and prevents further renewal.

### Tokens and accessors

- Authenticate with `X-Vault-Token: <token>` or
  `Authorization: Bearer <token>`.
- Give every token an **accessor**: a second identifier that can look up or
  revoke the token (and its children) without being able to use it. Logs,
  dashboards and operators handle accessors; only the client holds the
  token.

### Response wrapping

- A client sends `X-Vault-Wrap-TTL: 15s` (seconds or a duration string).
  Instead of the secret, the server returns a **single-use wrapping token**
  in `wrap_info`, valid for that TTL.
- The final recipient calls `sys/wrapping/unwrap` to get the real response.
  Only one party can ever unwrap it, so interception becomes detectable.
- Wrap info carries the token, its TTL, creation time, creation path, and the
  wrapped token's accessor when the payload is itself a token.

### Versioned secrets and check-and-set

For stored (not dynamic) secrets, as in KV version 2:

- Separate data from metadata by path: `/secret/data/:path` and
  `/secret/metadata/:path`.
- Every write creates a version; read old ones with `?version=3`.
- Optimistic concurrency in the body: `{"options": {"cas": 0}, "data": {...}}`.
  `cas: 0` means "only if it does not exist"; otherwise `cas` must equal the
  current version. Operators can make `cas` mandatory.
- Three removal verbs: **delete** (soft, latest or named versions),
  **undelete** (restore), **destroy** (permanent, by version list), plus
  deleting the metadata to remove everything.
- Partial metadata updates use `PATCH` with JSON merge patch
  (`apis/json-merge-patch`).

### Policies follow paths and verbs

- Authorization is path globs plus capabilities, deny by default:

  ```hcl
  path "secret/data/teamb/*" { capabilities = ["read", "list"] }
  path "secret/+/teamb"      { capabilities = ["read"] }
  ```

- Capabilities map to HTTP verbs: `create`/`update` (POST/PUT), `read`
  (GET), `patch` (PATCH), `delete` (DELETE), `list` (LIST); plus `sudo` for
  root-protected paths and `deny`, which wins over everything.
- Design paths so that one glob expresses one permission. That is what makes
  this model work.

### Errors and status codes

- Every status ≥ 400 returns `{"errors": ["message", "another message"]}`.
- `404` for a path that does not exist **or** that the caller may not see,
  so permissions do not leak; an empty `LIST` is also `404` with
  `{"errors": []}`.
- `200` with data or `204` without; clients must accept both.
- `403` bad credentials or missing access; `405` wrong method; `412` (Enterprise)
  data not yet replicated — retry with backoff; `429` over a quota;
  `501` not initialised; `503` sealed, in maintenance or overloaded.

---

## Recognisable markers

1. `/v1/{mount}/...` paths with `/v1/sys/` and `/v1/auth/`.
2. `lease_id`, `renewable`, `lease_duration` on every response.
3. `X-Vault-Token`, `X-Vault-Namespace`, `X-Vault-Wrap-TTL`.
4. A `LIST` HTTP method.
5. `{"errors": ["..."]}` — an array of plain strings.

---

## Do not copy

- **The `LIST` method.** Proxies, load balancers and HTTP libraries reject
  unknown methods, which is why `?list=true` exists. Use `GET` on a collection.
- **Errors as bare strings.** `{"errors": ["permission denied"]}` gives clients
  nothing to branch on. Use codes (`apis/rfc9457`).
- **`404` for an empty list.** An empty collection is a `200` with an empty
  array; overloading `404` makes "no items" and "no such path" look alike.
- **Non-standard status codes for health** (`472`, `473`, `429` for a standby
  node). They suit Vault's load-balancer health checks; in a normal API use
  standard codes and a body.
- **`POST` and `PUT` as synonyms.** It hides whether a write is a create or a
  replace and makes retries ambiguous.
- **No compatibility promise.** Vault's docs say backwards compatibility is
  not guaranteed even within v1. Make one if you want integrators.

---

## Sources

HashiCorp developer documentation, read 2026-12-29:
[HTTP API overview](https://developer.hashicorp.com/vault/api-docs) (prefix,
auth headers, namespaces, `LIST`, format, errors, status codes) ·
[Token auth API](https://developer.hashicorp.com/vault/api-docs/auth/token)
(create token sample response, accessors) ·
[`/sys/leases`](https://developer.hashicorp.com/vault/api-docs/system/leases)
(lookup, renew, revoke, revoke-prefix) ·
[Lease concepts](https://developer.hashicorp.com/vault/docs/concepts/lease) ·
[Response wrapping](https://developer.hashicorp.com/vault/docs/concepts/response-wrapping) ·
[KV v2 API](https://developer.hashicorp.com/vault/api-docs/secret/kv/kv-v2) ·
[Database secrets API](https://developer.hashicorp.com/vault/api-docs/secret/databases) ·
[Policies](https://developer.hashicorp.com/vault/docs/concepts/policies)

Not verified:

- The live API.
- The envelope above is from the token-create sample response; the database
  credentials sample shows only `data`, so a leased read's full envelope
  (non-empty `lease_id`) was not seen in one sample.
- The exact JSON field names inside `wrap_info` (the concepts page describes
  them in prose) were not confirmed.
- `/database/creds/readonly` uses an illustrative role name.
