# API.md — Mapbox style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Mapbox's web
> services APIs.
>
> **Pick this style when** your API is called directly from browsers and
> mobile apps with a token that ships inside the app, most requests are
> cacheable reads served from a CDN, and your inputs are coordinates and
> other compact values that fit in a URL.
>
> **Do not pick it when** credentials must never appear in a URL, or when
> your write traffic matters as much as your reads. Mapbox is designed around
> a public token in a query string.

## Identity in one line

A version per API in the path (`/styles/v1/`, `/directions/v5/`), the owner's
username as the first path segment, `longitude,latitude` everywhere, tokens
prefixed `pk`, `sk` and `tk` with `area:verb` scopes, and pagination only
through the `Link` header.

---

## Rules

### Take this: tokens whose prefix says whether they can leak

The single best idea in this API.

- Issue three kinds of token and make the kind visible in the first characters:
  - **`pk`** — public. Carries only public scopes (`styles:read`,
    `styles:tiles`, `fonts:read`, `datasets:read`). Safe to embed in an app.
  - **`sk`** — secret. Can carry secret scopes (`styles:write`,
    `tokens:write`). "Do not expose access tokens with secret scopes."
  - **`tk`** — temporary, with an expiration "up to 1 hour in the future."
- **Refuse to put a secret scope on a public token.** The type is enforced, not
  advisory.
- A token "cannot be given more scopes than the token that created it." Token
  minting can only narrow.
- Name scopes `area:verb` and list the scope on every endpoint's reference
  page: `styles:read`, `styles:list`, `styles:write`, `styles:protect`,
  `styles:download`.
- Let public tokens carry **URL restrictions** (up to 100 per token) so a token
  copied out of a web page fails from another origin with `403`. Say plainly
  that this is "a best-effort mitigation, not a guarantee," and that localhost
  is blocked unless listed.
- Rotation advice belongs in the docs: create a new token, deploy it, then delete
  the old one; use distinct tokens per project and client.

### Take this: put the owner and the version in the path

- Address resources as `/{api}/{version}/{username}/{id}`:
  `GET https://api.mapbox.com/styles/v1/{username}/{style_id}`.
- **Version each API independently**: "Each Mapbox API has a version string
  that is specified in the base URL." Styles are at `v1` while Directions is at
  `v5`. A breaking change to routing does not touch styles.
- The owner in the path makes tenancy visible in every log line and lets a
  public token read another account's published style without an ID lookup.

### Take this: one coordinate order, stated everywhere

- Coordinates are **`longitude,latitude`** — "they should be formatted in the
  order `longitude, latitude`" — matching GeoJSON, in every API.
- Put compact geometric inputs in the path so they are cacheable:
  `GET /directions/v5/{profile}/{coordinates}` where `{coordinates}` is "a
  semicolon-separated list of between two and 25 `{longitude},{latitude}`
  coordinate pairs":

  ```http
  GET /directions/v5/mapbox/cycling/-122.42,37.78;-122.45,37.91?access_token=<public token>
  ```

- Profiles are namespaced by owner: `mapbox/driving-traffic`,
  `mapbox/driving`, `mapbox/walking`, `mapbox/cycling`.
- State URL limits and the escape hatch. The CDN imposes an 8,192-byte limit
  (`414 URI too long` beyond it), and Directions accepts `POST` for large
  requests because of "a size limit of approximately 8100 bytes on `GET`
  request URLs."

### Take this: a domain outcome separate from the HTTP status

- When a request was valid but the answer is "nothing," return `200` with a
  domain `code` in the body:

  | `code` | Status | Meaning |
  |---|---|---|
  | `Ok` | `200` | Normal success |
  | `NoRoute` | `200` | No route between the coordinates |
  | `NoSegment` | `200` | A coordinate is too far from any road |
  | `ProfileNotFound` | `404` | Unknown routing profile |
  | `InvalidInput` | `422` | The request was not valid |

- "There is no road here" is a correct answer, not a client error. Distinguish it
  from a malformed request so clients can show the right message.

### Pagination

- Paginate through the `Link` header only: follow `rel="next"`, with an optional
  `limit`. "Your application must use the `Link` header for pagination instead
  of constructing your own URLs." The cursor format then stays yours to
  change.

### Take this: rate-limit headers on every response

- Send `X-Rate-Limit-Interval` (seconds), `X-Rate-Limit-Limit` and
  `X-Rate-Limit-Reset` (a Unix timestamp) on normal responses, and say so: "The
  presence of these headers is expected and does not mean there is an error
  condition."
- Publish per-API limits, split by read and write where they differ: Styles is
  2,000 reads and 50 writes per minute; Directions is 300 requests per minute.
  Return `429` beyond them.

### Writes and drafts

- Keep a **draft** beside every published resource and address it by path:
  `/styles/v1/{username}/{style_id}/draft/...`. Editors work on the draft;
  apps read the published version.
- Errors carry a human-readable message with the status, and the message names
  what is missing: `This endpoint requires a token with {scope} scope` (`403`).
- Support CORS "with no domain restrictions" for read APIs that browsers call
  directly.

---

## Recognisable markers

1. `pk`, `sk` and `tk` token prefixes with `styles:read`-style scopes.
2. `/{api}/v{n}/{username}/...` paths with a different `v` per API.
3. `{longitude},{latitude};{longitude},{latitude}` in the path.
4. `X-Rate-Limit-Interval`, `X-Rate-Limit-Limit`, `X-Rate-Limit-Reset`.
5. A body `code` of `Ok` or `NoRoute` on a `200`.

---

## Do not copy

- **Tokens in the query string.** "You must supply a valid access token by using
  the `access_token` query parameter in every request." That puts every token
  in CDN, proxy and analytics logs. Accept `Authorization: Bearer` and keep the
  query parameter for public tokens only.
- **Responses you cannot send back.** "If you request a style and then use the
  unaltered response to update the style, this action will fail. You must
  remove the `created` and `modified` properties." Ignore read-only fields on
  write instead of rejecting them.
- **No optimistic concurrency on updates.** The Styles API documents no ETag or
  version check, so two editors' `PATCH`es race. Accept `If-Match`.
- **Error strings as codes.** `Not Authorized - Invalid Token` in the `code`
  column is a sentence, not an identifier. Use `invalid_token` and put the
  sentence in `message`.
- **`PATCH` that fails "cross-version."** If a body's format version must match,
  say so in the media type, not in a rejection rule.
- **Version strings that do not sort as one API.** `v1`, `v5` and others across
  services are fine for teams, hard for customers. Publish one table of current
  versions.

---

## Sources

Mapbox documentation, read 2026-12-29:
[API overview](https://docs.mapbox.com/api/overview/) ·
[access tokens guide](https://docs.mapbox.com/accounts/guides/tokens/) ·
[Styles API](https://docs.mapbox.com/api/maps/styles/) ·
[Directions API](https://docs.mapbox.com/api/navigation/directions/)

Not verified: the exact token string format after the prefix (the guide names
`pk`, `sk` and `tk` but does not show the separator); the content type of a
Directions `POST`; HTTP caching headers;
whether `Authorization: Bearer` is accepted (the overview documents only the
query parameter); and the shape of the error JSON beyond the message
strings and `code` values in the tables.
