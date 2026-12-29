# API.md — Netlify style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Netlify REST API.
>
> **Pick this style when** your central operation is shipping a large set of
> files atomically — a deploy, a build artifact, a dataset snapshot — and you
> want clients to send only what changed, with a draft mode that does not go
> live.
>
> **Do not pick it when** you need rich errors or cursor paging; Netlify's
> conventions are deliberately plain, GitHub-like page numbers and `Link`
> headers.

## Identity in one line

`https://api.netlify.com/api/v1/`, a site addressable by ID or by its own
domain, deploys created from a path-to-SHA1 manifest that answers with the
`required` hashes to upload, a polled `state` field, and webhooks signed as a
JWS.

---

## Rules

### URLs and identity

- Version in the path and keep old URLs working: `https://api.netlify.com/api/v1/`.
  Netlify's promise is to "bump the version marker and maintain stable support
  for the old URLs" if it breaks compatibility.
- **Accept a resource's natural address as its ID.** Wherever the API takes
  `{site_id}`, it also takes the site's domain:

  ```http
  GET /api/v1/sites/3970e0fe-8564-4903-9a55-c5f8de49fb8b
  GET /api/v1/sites/www.example.com
  GET /api/v1/sites/mysite.netlify.app
  ```

- Keep one identifier even when the UI renames the concept. Netlify's UI calls
  it Project ID or App ID; the API still calls it `site_id`, and documents that
  `siteId`, `siteID`, `--site` and `NETLIFY_SITE_ID` are the same value. Write
  that mapping down; users will otherwise assume they are different.
- Ask callers to identify themselves:
  `User-Agent: MyApp (YOUR_NAME@EXAMPLE.COM)`.
- Timestamps are ISO 8601 (`"created_at": "2013-09-17T05:13:08Z"`). Field names
  are `snake_case`.

### Authentication

- OAuth 2.0 bearer tokens for everything: `Authorization: Bearer <token>`.
  Personal access tokens for scripts, with an expiry chosen at creation;
  the OAuth authorization flow for public integrations, which must not ask
  users to paste tokens.
- Invalidate every token on password reset.
- Deny personal tokens access to SSO-protected teams by default; let the user
  grant it explicitly when creating the token.

### Deploys: send a manifest, upload only what is missing

The design worth copying.

- Create a deploy with a map of **path → content hash**:

  ```http
  POST /api/v1/sites/{site_id}/deploys
  ```

  ```json
  {
    "files": {
      "/index.html": "907d14fb3af2b0d4f18c2d46abe8aedce17367bd",
      "/main.css": "f18c2d7367bd9046abe8aedce17d14fb3af2b0d4"
    },
    "functions": { "hello-world": "708b029d8aa9c8fa513d1a25b97ffb6efb12b423" }
  }
  ```

- Answer with the deploy ID and **only the hashes you do not already have**:

  ```json
  { "id": "1234", "required": ["907d14fb3af2b0d4f18c2d46abe8aedce17367bd"],
    "required_functions": ["708b029d8aa9c8fa513d1a25b97ffb6efb12b423"] }
  ```

  Two files with the same hash are uploaded once.
- Upload each required file to its path under the deploy, raw:

  ```http
  PUT /api/v1/deploys/{deploy_id}/files/index.html
  Content-Type: application/octet-stream
  ```

  Functions go to `PUT /api/v1/deploys/{deploy_id}/functions/hello-world?runtime=js`.
  Make uploads safe to retry.
- When everything required has arrived, process the deploy and switch it live
  atomically.
- Offer a one-shot alternative for small sites: `POST` a ZIP with
  `Content-Type: application/zip` (Netlify: up to 25,000 files per
  extraction). Let site creation take the same body, so one request can create
  and deploy.

### Long-running work: async and poll

- Cap request duration (Netlify terminates API requests after 30 seconds) and
  let large manifests opt into asynchronous processing with `"async": true`.
- Return the deploy ID immediately; clients poll
  `GET /api/v1/sites/{site_id}/deploys/{deploy_id}` and read `state`, which moves
  through `preparing` → `prepared` / `uploading` / `uploaded` → `ready`.
- Support **draft deploys** (`"draft": true`): processed like any other deploy
  but not published, so a client can preview before it goes live.

### Pagination

- Paginate any list over 100 items; `page` (from 1) and `per_page` (up to 100).
- Put navigation in a `Link` header with `next`, `prev` and `last`:

  ```http
  Link: <https://api.netlify.com/api/v1/sites?page=3&per_page=20>; rel="next",
        <https://api.netlify.com/api/v1/sites?page=5&per_page=20>; rel="last"
  ```

### Rate limits

- A general limit (500 requests per minute) plus **stricter limits on the
  expensive verb** — deploys are limited to 3 per minute and 100 per day.
- Report on every response:

  ```http
  X-RateLimit-Limit: 500
  X-RateLimit-Remaining: 56
  X-RateLimit-Reset: 1372700873
  ```

### Webhooks (deploy notifications)

- Send outgoing notifications with a JSON object relevant to the event, and,
  if the receiver configured a secret, a **JWS** in `X-Webhook-Signature`:
  HS256-signed claims `iss: "netlify"` and `sha256` (hex SHA-256 of the body).
- Receivers verify with any JWT library, check `iss`, then compare `sha256`
  with a hash of the raw body.

---

## Recognisable markers

1. `"files": { "/index.html": "<sha1>" }` answered by `"required": [...]`.
2. `GET /api/v1/sites/www.example.com` — a domain in place of an ID.
3. Deploy `state` moving `preparing` → `uploading` → `ready`, with `draft` deploys.
4. Deploys rate-limited separately: 3 per minute, 100 per day.
5. `X-Webhook-Signature` carrying a JWT with a `sha256` claim.

---

## Do not copy

- **SHA-1 for file digests.** It is fine for deduplication and weak for
  integrity, and Netlify already uses SHA-256 for functions in the same
  request. Use SHA-256 for both.
- **Page-number pagination with `rel="last"`.** Computing the last page means
  counting. Use cursors for anything that grows.
- **A renamed concept with an old field name.** `site_id` meaning "Project ID"
  or "App ID" needs a paragraph of explanation. If you rename in the UI, alias
  in the API and document which is canonical.
- **File paths in URLs that break on `#` or `?`.** Netlify warns callers to
  escape paths and avoid those characters. Upload by hash instead
  (`PUT /deploys/{id}/blobs/{sha}`) and keep paths in the manifest.
- **An email address in `User-Agent`.** It ends up in logs. Ask for an app
  name and version, and identify the caller by its token.
- **Polling as the only completion signal.** Offer a webhook or SSE stream for
  `state` changes as well.

---

## Sources

Netlify documentation, read 2026-12-29:
[Get started with the Netlify API (URLs, auth, rate limits, pagination, deploys, sites)](https://docs.netlify.com/api/get-started/) ·
[Deploy notifications (payload signature)](https://docs.netlify.com/deploy/deploy-notifications/)

Not verified: the error body format (the get-started guide documents none);
the OpenAPI reference at open-api.netlify.com was not read; webhook retry
behaviour. The blob-by-hash endpoint in *Do not copy* is a suggestion, not a
Netlify endpoint. Nothing here was checked against the live API.
