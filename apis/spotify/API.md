# API.md — Spotify Web API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Spotify's Web API.
>
> **Pick this style when** you publish a large read-mostly catalogue whose
> availability varies by where the user is or what they pay for, when most
> clients are apps acting for a signed-in user, and when objects need to be
> addressable from a URL, a deep link and an API call alike.
>
> **Do not pick it when** your API is write-heavy or transactional. Spotify's
> conventions are about reading a catalogue well; they say little about
> writes, idempotency or webhooks.

## Identity in one line

Three spellings of every identity (`spotify:track:<id>`, the bare base-62 ID,
and `https://open.spotify.com/...`), paging objects that carry their own
`next` URL, and catalogue responses that change shape with `market`.

---

## Rules

### Take this: one identity, three forms

- Give every object a **base-62 ID** (`6rqhFgbbKwnb9MLmUQDhG6`), a **URI** that
  names its type (`spotify:track:6rqhFgbbKwnb9MLmUQDhG6`) and a **web URL**
  that opens the app if installed and the web player if not
  (`https://open.spotify.com/track/6rqhFgbbKwnb9MLmUQDhG6`).
- Return all three on the object, plus `type` and the API `href`:

  ```jsonc
  {
    "id": "6rqhFgbbKwnb9MLmUQDhG6",
    "type": "track",
    "uri": "spotify:track:6rqhFgbbKwnb9MLmUQDhG6",
    "href": "https://api.spotify.com/v1/tracks/6rqhFgbbKwnb9MLmUQDhG6",
    "external_urls": { "spotify": "https://open.spotify.com/track/6rqhFgbbKwnb9MLmUQDhG6" }
  }
  ```

- The URI is the one to steal: `scheme:type:id` is self-describing in a log,
  pasteable into any surface of the product, and parseable without a lookup.
  Accept it wherever a list of mixed objects is accepted.

### Take this: paging objects that link themselves

- Wrap every list in a paging object with the same seven fields: `href`,
  `items`, `limit`, `offset`, `total`, `next`, `previous`.

  ```jsonc
  {
    "href": "https://api.spotify.com/v1/albums/4aawyAB9vmqN3uQ7FjRGTy/tracks?offset=0&limit=20",
    "items": [ /* ... */ ],
    "limit": 20,
    "offset": 0,
    "total": 12,
    "next": null,
    "previous": null
  }
  ```

- `limit` defaults to 20, minimum 1, maximum 50.
- Tell clients to treat `next` as opaque: "When the response includes a `next`
  URL, use it as returned to fetch the next page." `null` means the end.
- For time-ordered feeds, switch to a **cursor** paging object in which
  `offset`/`previous` are replaced by `cursors: { "after", "before" }`.
  Recently-played takes `after` or `before` as Unix milliseconds; the two are
  mutually exclusive.

### Take this: responses that know where the user is

The single best idea in this API.

- Accept a `market` parameter — an ISO 3166-1 alpha-2 country code, or
  `from_token` to use the signed-in user's country — on catalogue reads.
- When `market` is given, **change the answer rather than filter it**:
  drop `available_markets` and add `is_playable`, a boolean for that market.
- If the requested item is unavailable but an equivalent is, return the
  equivalent with a `linked_from` object describing the original. The client
  plays what it got and never shows a dead row.
- If there is no equivalent, return the original's metadata with
  `is_playable: false` and a `restrictions` object whose `reason` says why:
  `market`, `product` or `explicit`.
- Say which ID to use for writes. Spotify's rule: to save, remove, check or
  add a relinked track, "use the original from `linked_from`." Writes address
  what the user chose, reads return what can be played.
- Why it is worth copying: licensing, plan tier and parental settings are
  facts about the *viewer*, not the object. Encoding them in the response
  keeps one ID per object while still telling the client the truth.

### Take this: scopes named `area-verb-qualifier`

- Name OAuth scopes in lowercase, hyphenated, area first:
  `user-read-private`, `user-library-modify`, `playlist-modify-public`,
  `user-read-recently-played`, `ugc-image-upload`.
- Split read from modify, and public from private, so a consent screen can
  say exactly what changes.
- Offer three OAuth flows and say when to use each: Client Credentials for
  public catalogue data with a server-held secret (no scopes); Authorization
  Code for a server acting for a user; Authorization Code with PKCE for
  browser, mobile and desktop apps that cannot keep a secret.
- Access tokens live one hour; `expires_in` is in seconds.

### Errors

- Two shapes, and say which is where. The Web API:

  ```json
  { "error": { "status": 400, "message": "invalid id" } }
  ```

- The token endpoint follows OAuth 2.0:

  ```json
  { "error": "invalid_client", "error_description": "Invalid client secret" }
  ```

- Statuses used: `200`, `201`, `202`, `204`, `304`, `400`, `401`, `403`, `404`,
  `429`, `500`, `502`, `503`.

### Rate limits and caching

- `429` always carries `Retry-After`. Distinguish a burst limit from a quota:
  the quota case adds `"reason": "QUOTA_EXCEEDED"` to the body.
- Charge multi-ID reads **per item**, and say so; a request naming fifty
  tracks costs fifty units.
- Send an `ETag` on cacheable reads and answer `If-None-Match` with `304` and
  no body.

### Formats

- Instants are ISO 8601 in UTC: `2026-11-30T14:05:00Z`.
- Partial dates are partial strings — `YYYY-MM-DD`, `YYYY-MM` or `YYYY` —
  rather than a fake first-of-January.
- Durations are integer milliseconds with the unit in the name: `duration_ms`.

---

## Recognisable markers

1. `spotify:<type>:<base62>` URIs alongside `external_urls.spotify`.
2. Paging objects with `href`, `items`, `limit`, `offset`, `total`, `next`,
   `previous`.
3. `market=from_token` and `is_playable` replacing `available_markets`.
4. `linked_from` and `restrictions.reason` on catalogue items.
5. Scopes like `user-library-read` and `playlist-modify-public`.

---

## Do not copy

- **Two error envelopes in one product.** `{ "error": { ... } }` from the API and
  `{ "error": "...", "error_description": "..." }` from the token endpoint mean
  `error` is an object in one place and a string in the other. If you must
  follow OAuth on the token endpoint, keep its field names out of the rest of
  the API.
- **A `status` inside the error with no code.** `{ "status": 400, "message":
  "invalid id" }` gives a client nothing stable to branch on. Add a
  machine-readable `code`.
- **Offset paging with `total` on large collections.** It invites deep offsets
  and costs a count. Use cursors, as recently-played already does.
- **Mixed timestamp units.** ISO 8601 for most instants, Unix milliseconds for
  playback and for the `after`/`before` cursors. Pick one per API.
- **A deprecated field still on every object.** `available_markets` is
  deprecated but still documented on track objects. Remove deprecated fields
  behind a version, rather than leaving them on indefinitely.
- **A `limit` described as "Minimum: 1" with a range of 0 to 50.** Make the
  schema and the prose agree.

---

## Sources

Spotify for Developers, read 2026-12-29:
[API calls](https://developer.spotify.com/documentation/web-api/concepts/api-calls) ·
[Spotify URIs and IDs](https://developer.spotify.com/documentation/web-api/concepts/spotify-uris-ids) ·
[rate limits](https://developer.spotify.com/documentation/web-api/concepts/rate-limits) ·
[track relinking](https://developer.spotify.com/documentation/web-api/concepts/track-relinking) ·
[authorization](https://developer.spotify.com/documentation/web-api/concepts/authorization) ·
[scopes](https://developer.spotify.com/documentation/web-api/concepts/scopes) ·
[Get Album Tracks](https://developer.spotify.com/documentation/web-api/reference/get-an-albums-tracks) ·
[Get Recently Played Tracks](https://developer.spotify.com/documentation/web-api/reference/get-recently-played)

Not verified: whether a separate field reports a release date's precision;
the `/v1` path
segment in the example `href` (the API calls page gives only
`https://api.spotify.com`); the response to a missing scope; the length of the
rate-limit window and the quota sizes; and which endpoints send `ETag`. The
example objects are assembled from documented fields, not copied from live
responses.
