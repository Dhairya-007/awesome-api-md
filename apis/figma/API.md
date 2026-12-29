# API.md — Figma REST API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Figma's REST API.
>
> **Pick this style when** your API exposes one huge document as a tree — a
> design file, a CAD model, a spreadsheet — that clients read in slices by
> node ID, render server-side, and watch for changes, and when your pricing
> has seats that should cost different amounts of API.
>
> **Do not pick it when** your API is mostly writes, or when receivers need a
> cryptographic guarantee about who sent a webhook. Figma's webhooks carry a
> shared passcode, not a signature.

## Identity in one line

A document addressed by a key lifted from its share URL, nodes fetched in
batches by `ids=1:2,1:3`, results as maps from node ID to value (or `null`),
and rate limits that depend on the endpoint's tier, the plan and the caller's
seat.

---

## Rules

### Take this: address the document by the key in its URL

- Make the identifier a user sees in the browser the one the API takes: "The
  file key can be parsed from any Figma file url:
  `https://www.figma.com/:file_type/:file_key/:file_name`."
- A support conversation, a pasted link and an API call then name the same
  object, and integrators never need a lookup endpoint.

### Take this: read a tree in slices

- `GET /v1/files/:key` returns the document tree. Let the caller bound it:
  - `ids` — "comma separated list of nodes that you care about";
  - `depth` — "how deep into the document tree to traverse";
  - `version` — a specific version ID; omit for current;
  - `geometry=paths` — include vector data only when asked.
- `GET /v1/files/:key/nodes?ids=1:2,1:3` returns just those subtrees.
- Use the **document's own node IDs** (`1:2`) in the API rather than minting
  new ones, so a plugin, a URL fragment and the REST API all agree.

### Take this: batch results as a map that tolerates partial failure

The single best idea in this API.

- Return a batch as a **map keyed by the requested ID**, and let a value be
  `null` when that one item failed:

  ```jsonc
  // GET /v1/images/:key?ids=1:2,1:3&format=png&scale=2
  {
    "images": {
      "1:2": "https://<rendered image url>",
      "1:3": null          // "rendering of that specific node has failed"
    }
  }
  ```

- The caller sees exactly which items succeeded without parsing an errors
  array, and one bad node does not fail the other ninety-nine.
- Say how long generated assets live — Figma's rendered images "expire after
  30 days" — so clients know whether to store the URL or the bytes.
- Validate parameters up front and say which: a `400` whose `err` "will
  indicate which parameter is invalid."
- Bound expensive parameters in the schema: `scale` between 0.01 and 4,
  `format` one of `jpg`, `png`, `svg`, `pdf`.

### Take this: rate limits by tier, plan and seat

- Put every endpoint in a **cost tier**. Figma's Tier 1 is core file access
  (files, nodes, image renders); Tier 2 covers comments, webhooks, versions,
  variables, teams and projects; Tier 3 covers metadata, components, styles,
  users and logs.
- Set limits per tier **and** per plan **and** per seat type. For Full and Dev
  seats, Tier 1 is 10, 15 and 20 requests per minute on Starter, Professional
  and Organization plans; View and Collab seats get Tier 1 at 20 a *month*.
- Count usage on the axis that matches who is paying: for OAuth apps,
  "per-user, per-plan, per-app"; for personal access tokens, per user and per
  plan; for plan access tokens, per token and per plan.
- On `429`, explain the limit in headers a client can act on:

  | Header | Meaning |
  |---|---|
  | `Retry-After` | Seconds to wait |
  | `X-Figma-Plan-Tier` | `enterprise`, `org`, `pro`, `starter` or `student` |
  | `X-Figma-Rate-Limit-Type` | `low` (Collab and Viewer seats) or `high` (Full and Dev) |
  | `X-Figma-Upgrade-Link` | Where the user can raise the limit |

- Why it is worth copying: a `429` that says *why* — "you are on a viewer seat
  on a Starter plan" — turns an opaque failure into a product decision the
  user can make.

### Webhooks

- Webhooks are resources managed by the API (there is no UI), scoped to a
  `context` and `context_id`.
- Send a `PING` event on creation. If it arrives, the integration works.
- Every payload has `event_type`, `passcode`, `timestamp` (UTC ISO 8601) and
  `webhook_id`; file events add `file_key` and `file_name`, and events caused
  by a person add `triggered_by`.
- **Debounce noisy events.** `FILE_UPDATE` "triggers within 30 minutes of
  editing inactivity in a file," not on every keystroke. Model the event on
  what a receiver wants to act on — "the file settled" — not on your write
  path.
- Name events in `SCREAMING_SNAKE_CASE`: `FILE_UPDATE`, `FILE_DELETE`,
  `FILE_VERSION_UPDATE`, `LIBRARY_PUBLISH`, `FILE_COMMENT`,
  `DEV_MODE_STATUS_UPDATE`.
- Only `200 OK` is success. Retry failures three times with exponential
  backoff: 5 minutes, 30 minutes, 3 hours.
- Give receivers a kill switch: a `400 Bad Request` in response to a passcode
  mismatch "will immediately stop the webhook."
- Never echo secrets back: `GET` on a webhook returns `passcode` as an empty
  string.

### Authentication

- Personal access tokens go in `X-Figma-Token`. Tokens and OAuth apps carry
  scopes that "determine which endpoints the token has access to"; reading
  file content needs `file_content:read`.
- Plan access tokens support expirations of up to one year.
- Government customers use a separate host: `https://api.figma-gov.com`.

---

## Recognisable markers

1. File keys taken straight from `figma.com/:file_type/:file_key/:file_name`.
2. Node IDs like `1:2` in comma-separated `ids`.
3. Batch responses as `{ "<node id>": <value or null> }` maps.
4. `X-Figma-Plan-Tier` and `X-Figma-Rate-Limit-Type` on `429`s.
5. `FILE_UPDATE` webhooks debounced to 30 minutes of inactivity.

---

## Do not copy

- **A passcode in the body instead of a signature.** A shared secret repeated in
  every payload proves nothing once it has leaked, and it says nothing about
  whether the body was altered. Sign the raw body with HMAC and a timestamp
  (see the `standard-webhooks` file).
- **`403` for an expired token.** Figma documents 403 as "the developer / OAuth
  token is invalid or expired." That is `401`; keep `403` for "valid caller,
  not allowed."
- **`403` for plain HTTP.** Refuse non-TLS connections at the edge, or redirect;
  a `403` sends people looking for a permissions bug.
- **An error body defined as `err: String` and an optional `status`.** Give
  errors a stable code and a shape, not a string field that sometimes
  appears.
- **Limits measured per month for some seats.** 20 Tier 1 calls a month cannot
  support an integration of any kind; it is a paywall shaped like a rate limit.
  If that is the intent, return a distinct error that says so.
- **One logical event delivered as several.** A single library publish "may be
  delivered via multiple, separate `LIBRARY_PUBLISH` webhook events" with no
  documented way to tell when it is complete. Include a group ID and a count.

---

## Sources

Figma developer documentation, read 2026-12-29:
[REST API introduction](https://developers.figma.com/docs/rest-api/) ·
[authentication](https://developers.figma.com/docs/rest-api/authentication/) ·
[personal access tokens](https://developers.figma.com/docs/rest-api/personal-access-tokens/) ·
[rate limits](https://developers.figma.com/docs/rest-api/rate-limits/) ·
[errors](https://developers.figma.com/docs/rest-api/errors/) ·
[file endpoints](https://developers.figma.com/docs/rest-api/file-endpoints/) ·
[webhooks](https://developers.figma.com/docs/rest-api/webhooks/) ·
[webhook events](https://developers.figma.com/docs/rest-api/webhooks-events/) ·
[webhook security](https://developers.figma.com/docs/rest-api/webhooks-security/)

Not verified: the OAuth bearer header and token endpoints (not on the
authentication page read); Enterprise-plan limits (the table did not render
them clearly); the full error-code table (it rendered empty); the full list of
webhook creation fields; and whether personal access tokens have a maximum
lifetime. The image URL in the example is a placeholder.
