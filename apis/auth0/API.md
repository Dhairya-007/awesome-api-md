# API.md — Auth0 Management API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an identity-administration API the way Auth0's
> Management API v2 works: users with provider-qualified IDs, two metadata
> buckets with different owners, Lucene search over profiles, and
> `verb:resource` scopes on short-lived machine tokens.
>
> **Pick this style when** you are building the admin plane of an identity or
> account system — the API that a back office, a provisioning script or a
> SCIM bridge calls to create users, assign roles and import accounts — where
> callers are machines with narrowly scoped tokens.
>
> **Do not pick it when** you are building the end-user login flow itself.
> That is OAuth 2.0 and OpenID Connect (`apis/oauth2`,
> `apis/openid-connect`); this is the API *behind* them.

## Identity in one line

`GET /api/v2/users?q=email.domain:"example.com"&search_engine=v3&include_totals=true`
with a token scoped `read:users`, returning users whose IDs look like
`auth0|507f1f77bcf86cd799439020`.

---

## Rules

### Base and tokens

- One tenant, one host: `https://{tenantDomain}/api/v2/...`.
- Callers use a **Management API access token** whose audience is
  `https://{yourDomain}/api/v2/`.
- Scopes are `verb:resource`: `read:users`, `update:users`,
  `update:users_app_metadata`, `read:user_idp_tokens`. Document the scopes
  each endpoint accepts; a missing one is `403` with
  `Insufficient scope, expected any of: read:users`.
- Split especially sensitive fields behind their own scope. Identity-provider
  tokens on a user are returned "only if scope read:user_idp_tokens is
  defined."
- Tokens cannot be revoked once issued, so keep them short-lived. Auth0's
  default is 86,400 seconds and it recommends the shortest lifetime you can.

### Identifiers

- User IDs are **provider-qualified**: `{provider}|{id}`, e.g.
  `auth0|507f1f77bcf86cd799439020`. The prefix tells you which connection
  (database, social, enterprise) the identity came from, and two providers
  can never collide.
- Other objects use type prefixes: connection IDs match
  `^con_[A-Za-z0-9]{16}$`; jobs are `job_...`.

### Two metadata buckets

The idea worth stealing.

- `user_metadata` — preferences and profile details the **user** may edit
  (through a form you build). Not a secure store.
- `app_metadata` — access information the **application** controls:
  permissions, plan, external IDs. Users cannot edit it.
- Give them separate update scopes (`update:current_user_metadata` versus
  `update:users_app_metadata`) so a self-service client can never touch
  entitlements.

### Updates

- `PATCH /api/v2/users/{id}`:
  - Ordinary properties **replace** the old values.
  - `user_metadata` and `app_metadata` **merge**, but only at the first level;
    nested objects are replaced whole.
  - Supported attributes are unset by sending `null`.
- Changing identity fields (`email`, `email_verified`, `phone_number`,
  `phone_verified`, `username`, `password`) on a secondary identity requires
  naming its `connection`.
- `403` also covers "user doesn't match the token subject" for self-service
  tokens.

### Listing and search

- Offset paging: `page` (**zero-based**) and `per_page` (up to 50 on public
  cloud, 100 on private, per the API overview).
- Totals are opt-in: `include_totals=true` turns the bare array into
  `{"start": 0, "limit": 50, "length": 50, "total": 1234, "users": [...]}`.
- Offset paging stops at the first 1000 records ("You can only page through
  the first 1000 records"). Design the cursor path below for anything
  bigger.
- Where supported, **checkpoint pagination**: `from` (a checkpoint ID) and
  `take`; the response's `next` checkpoint is valid for 24 hours.
- Search with Lucene query syntax in `q`, selecting the engine with
  `search_engine=v3`:
  `q=email.domain:"example.com"`, `q=name:*example*`,
  `q=logins_count:[100 TO *]`, `q=user_metadata.addresses.cities:"Paris"`.
  Values are case-sensitive except for normalised profile fields.
- Sort with `sort=field:1` (ascending) or `field:-1` (descending), e.g.
  `created_at:1`. Choose fields with `fields=` and `include_fields=true|false`.
- A search that runs too long returns `503` "The query exceeded the timeout."

### Bulk work is a job

- Bulk imports are asynchronous **jobs**, not batch endpoints:
  `POST /api/v2/jobs/users-imports` as `multipart/form-data` with a `users`
  file, `connection_id`, `upsert` (default `false`), `external_id`,
  `send_completion_email` (default `true`).
- Return `202` with a job object: `id` (`job_...`), `type`
  (`users_import`), `status` (`pending`), `connection`, `connection_id`,
  `created_at`.
- Document side effects plainly: imported users get `email_verified: false`
  when the email is added or updated.

### Rate limits and tracing

- Token-bucket limits (bucket size = burst; refill rate = sustained).
- On `429`, send `X-RateLimit-Limit`, `X-RateLimit-Remaining` and
  `X-RateLimit-Reset`; the endpoint docs tell callers to check them.
- Let callers correlate operations in tenant logs with `X-Correlation-ID`.

---

## Recognisable markers

1. `provider|id` user IDs: `auth0|...`, and `con_` / `job_` prefixes.
2. `user_metadata` versus `app_metadata`, merged one level deep on `PATCH`.
3. `q=` Lucene search with `search_engine=v3`.
4. `read:users`-style scopes on a token whose audience is `/api/v2/`.
5. `include_totals=true` wrapping a list in `start`/`limit`/`length`/`total`.

---

## Do not copy

- **`include_totals` changing the response type.** Without it the body is an
  array; with it, an object. Clients need two parsers. Always return an
  object.
- **Zero-based `page`.** Almost every other offset API starts at 1. If you use
  offsets, start at 1 — or use cursors.
- **A 1000-record ceiling on paging.** Users discover it in production.
  Lead with checkpoint/cursor pagination.
- **Versioned search engines in a query parameter** (`search_engine=v1|v2|v3`
  with different syntaxes and rules). Version the API, not one parameter.
- **Shallow merge on metadata only.** One object with two update semantics —
  replace for some fields, one-level merge for others — is hard to reason
  about. Use JSON Merge Patch throughout (`apis/json-merge-patch`).
- **Irrevocable access tokens** with a 24-hour default. Shorten the default,
  or offer introspection so tokens can be cut off.

---

## Sources

Auth0 documentation, read 2026-12-29:
[Management API v2 overview](https://auth0.com/docs/api/management/v2)
(tokens, scopes claim, pagination, checkpoint pagination, `X-Correlation-ID`) ·
[Get users](https://auth0.com/docs/api/management/v2/users/get-users) ·
[Update a user](https://auth0.com/docs/api/management/v2/users/patch-users-by-id) ·
[Create import users job](https://auth0.com/docs/api/management/v2/jobs/post-users-imports) ·
[Management API access tokens](https://auth0.com/docs/secure/tokens/access-tokens/management-api-access-tokens) ·
[User metadata](https://auth0.com/docs/manage-users/user-accounts/metadata) ·
[User search query syntax](https://auth0.com/docs/manage-users/user-search/user-search-query-syntax) ·
[Management API rate limits](https://auth0.com/docs/troubleshoot/customer-support/operational-policies/rate-limit-policy/management-api-endpoint-rate-limits)

Not verified:

- The live API (requires a tenant).
- **The error body format.** None of the pages read showed a JSON error body,
  so this file does not specify one.
- The meaning and format of `X-RateLimit-Reset` (the rate-limit page did not
  document the headers; they are named in the Get users `429` description).
- The `per_page` maximum differs between the overview (50 public / 100
  private) and the Get users reference (0–100); check per endpoint.
- The token request itself (client credentials grant to the tenant's token
  endpoint) is on pages not read.
- How to check a job's status (e.g. a `GET` on the job) was not confirmed.
