# API.md — Sentry style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Sentry's web API.
>
> **Pick this style when** your API is also self-hosted, resources are scoped
> under organization and project slugs, clients poll for new data, and you
> want scopes that map one-to-one onto HTTP verbs.
>
> **Do not pick it when** you need a documented error format or real
> versioning. Sentry's `/api/0/` has never had a `1`, and its docs say it
> prioritises "usability over correctness".

## Identity in one line

`/api/0/organizations/{org_slug}/...`, cursors in a `Link` header that always
offers `next` *and* `previous` with a `results="true|false"` flag, scopes named
`<resource>:<read|write|admin>` by verb, and per-endpoint fixed-window plus
concurrency limits reported in `X-Sentry-Rate-Limit-*`.

---

## Rules

### URLs

- Prefix everything with `/api/0/` and keep responses JSON. The root reports
  its version: `GET /api/0/` → `{ "version": "0" }`.
- Scope resources by **slug or ID, interchangeably**:
  `/api/0/projects/{organization_id_or_slug}/{project_id_or_slug}/issues/`.
  Humans use slugs; stored references should use IDs.
- Use trailing slashes consistently; every Sentry path in the pages read ends
  in `/`.
- Answer `OPTIONS` with a description of the endpoint, and send `Allow` on
  responses (`Allow: GET, HEAD, OPTIONS`).

### Verbs

- `GET` reads, `POST` creates, `PUT` updates and **accepts partial data where
  possible**, `DELETE` deletes.
- Send JSON bodies with `Content-Type: application/json`. Selection parameters
  may still go in the query string, even on `PUT` and `DELETE`.

### Bulk mutation by selection

- Let one `PUT` change many records, chosen by repeated `id` parameters or by a
  search query:

  ```http
  PUT /api/0/projects/acme/backend/issues/?id=1&id=2
  Content-Type: application/json

  {"status": "resolved"}
  ```

- For status changes, allow omitting `id` to mean "all matching `query`"
  (default `is:unresolved`).
- If some IDs are out of the caller's scope, Sentry's bulk mutate succeeds
  "without any data mutation". Say so in the docs if you do the same — and
  consider not doing it (see *Do not copy*).

### Pagination: cursors for polling

- Return cursors in a `Link` header, never in the body:

  ```http
  Link: <https://sentry.io/api/0/organizations/acme/issues/123456/events/?&cursor=0:0:1>; rel="previous"; results="false"; cursor="0:0:1",
        <https://sentry.io/api/0/organizations/acme/issues/123456/events/?&cursor=0:100:0>; rel="next"; results="true"; cursor="0:100:0"
  ```

- **Always return both `previous` and `next`, even when they are empty**, and
  mark each with `results="true"` or `results="false"`. A poller can hold on to
  the `previous` cursor and ask later whether anything new has appeared.
- Stop when `rel="next"` has `results="false"`.
- Repeat the cursor as its own `cursor="..."` parameter on each link so
  clients need not parse the URL.

### Authentication and scopes

- `Authorization: Bearer <token>` for everything.
- Offer three kinds of credential: internal-integration tokens (for an
  organization), personal user tokens (for user-specific endpoints), and OAuth
  2.0 authorization-code with PKCE (`code_challenge_method=S256`) for
  third-party apps.
- **Name scopes by resource and map them to verbs**:

  | Resource | `GET` | `PUT`/`POST` | `DELETE` |
  |---|---|---|---|
  | Organizations | `org:read` | `org:write` | `org:admin` |
  | Projects | `project:read` | `project:write` | `project:admin` |
  | Teams | `team:read` | `team:write` | `team:admin` |
  | Members | `member:read` | `member:write` | `member:admin` |
  | Issues & events | `event:read` | `event:write` | `event:admin` |

  A reader of the API reference can work out the scope from the method alone.
- Add task-shaped scopes where a workflow cuts across resources: `org:ci` for
  CI and deployment (source maps, releases, code mappings), `project:releases`
  for every verb on releases.
- Return token metadata on exchange: `access_token`, `refresh_token`,
  `expires_in`, `expires_at`, `token_type`, `scope` and `user`.

### Rate limits

- Limit **each caller per endpoint**, with two limiters: a fixed-window
  requests-per-second limit and a concurrent-requests limit.
- Report both on every response:

  | Header | Meaning |
  |---|---|
  | `X-Sentry-Rate-Limit-Limit` | Requests allowed in the window |
  | `X-Sentry-Rate-Limit-Remaining` | Left on this endpoint in this window |
  | `X-Sentry-Rate-Limit-Reset` | When the next window starts, epoch seconds UTC |
  | `X-Sentry-Rate-Limit-ConcurrentLimit` | Concurrent requests allowed |
  | `X-Sentry-Rate-Limit-ConcurrentRemaining` | Concurrent slots left |

- **Key the limiter on the caller's identity, not the token**, so minting more
  tokens does not buy more quota.

### Webhooks (integration platform)

- Send four headers with every delivery: `Request-ID`, `Sentry-Hook-Resource`
  (`installation`, `issue`, `event_alert`, `metric_alert`, `error`,
  `comment`, ...), `Sentry-Hook-Timestamp`, `Sentry-Hook-Signature`.
- Sign with HMAC-SHA256 hex over the **exact body bytes**, keyed by the
  integration's client secret.
- Common body: `action` (e.g. `created`), `installation.uuid` (to route to the
  right customer), `data`, and `actor` — a user, an integration
  (`"type": "application"`), or Sentry itself
  (`{"type": "application", "id": "sentry", "name": "Sentry"}`).
- Expect a response within **1 second**; anything slower is a timeout. Tell
  receivers to queue and return.

---

## Recognisable markers

1. `Link: <...>; rel="next"; results="true"; cursor="0:100:0"`.
2. `/api/0/` — version zero, forever.
3. `org:read` / `org:write` / `org:admin` — scopes by verb.
4. `X-Sentry-Rate-Limit-ConcurrentRemaining`.
5. `PUT .../issues/?id=1&id=2` bulk mutation by query parameters.

---

## Do not copy

- **A cursor format clients can read.** `0:100:0` is "identifier, row offset,
  is_prev" and the docs explain it, which invites clients to construct cursors.
  Make cursors opaque.
- **`/api/0/` with no plan for `1`.** A version you never increment is not a
  version. Use a header or a path version you are prepared to change.
- **Silent success when IDs are out of scope.** A bulk update that "will
  succeed without any data mutation" tells the caller nothing. Return the IDs
  that were and were not changed, or fail.
- **`PUT` that accepts partial data.** That is `PATCH`. Use the verb that says
  what happens.
- **Selection in the query string of a write.** `?id=1&id=2` on a `PUT` puts the
  target set where proxies log it and caches key on it. Put it in the body.
- **Webhook signatures without the timestamp.** Sentry sends
  `Sentry-Hook-Timestamp` but signs only the body, so the timestamp can be
  altered. Sign both.
- **A 1-second webhook timeout.** Tight enough to fail on a cold start. Give
  receivers several seconds and retry.

---

## Sources

Sentry documentation, read 2026-12-29:
[Requests](https://docs.sentry.io/api/requests/) ·
[Authentication](https://docs.sentry.io/api/auth/) ·
[Permissions & scopes](https://docs.sentry.io/api/permissions/) ·
[Paginating results](https://docs.sentry.io/api/pagination/) ·
[Rate limits](https://docs.sentry.io/api/ratelimits/) ·
[Bulk mutate a list of issues](https://docs.sentry.io/api/events/bulk-mutate-a-list-of-issues/) ·
[Integration platform webhooks](https://docs.sentry.io/organization/integrations/integration-platform/webhooks/)

Not verified: the error body format (none of the pages read document one);
the token string formats (the "Token and Credential Formats" page linked from
the auth page returned "Page Not Found" at the guessed URL); webhook retry
behaviour; the status code on a rate-limited response (the rate-limit page
says requests are "rejected" without naming one). Nothing here was checked
against the live API.
