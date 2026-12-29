# API.md — YouTube Data API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the YouTube Data API
> v3.
>
> **Pick this style when** your resources are wide — dozens of independent
> facets on one object, some cheap to compute and some expensive — and you
> need to budget a large population of API-key clients by what their calls
> cost you, not by how many they make.
>
> **Do not pick it when** you are designing a new Google-style API from
> scratch; the `google-aip` file in this repo is the current house style.
> This file is the older, still widely copied, `part`-and-quota shape.

## Identity in one line

Resources split into named `part`s that a caller must ask for, a daily quota
priced per method in units, `kind: "youtube#..."` on every object and list,
and `nextPageToken` with a `pageInfo` summary.

---

## Rules

### Take this: resources made of named parts

The single best idea in this API.

- Split each resource into **named groups of fields** — `snippet`,
  `contentDetails`, `statistics`, `status`, `player`, `topicDetails`,
  `localizations`, and so on — and make the caller say which ones it wants.
- Make `part` **required** "for any API request that retrieves or returns a
  resource," including writes, where it also says which parts the request
  body contains.

  ```http
  GET /youtube/v3/videos?part=snippet,statistics&id=VIDEO_ID
  ```

  ```jsonc
  {
    "kind": "youtube#videoListResponse",
    "etag": "<etag>",
    "items": [{
      "kind": "youtube#video",
      "etag": "<etag>",
      "id": "VIDEO_ID",
      "snippet": { "publishedAt": "<ISO 8601>", "title": "..." },
      "statistics": { "viewCount": "<string>", "likeCount": "<string>" }
    }],
    "pageInfo": { "totalResults": 1, "resultsPerPage": 1 }
  }
  ```

- Parts are coarse and stable; group fields by **how they are produced**
  (editorial metadata, processing results, live counters), so each part maps
  to one backend and can be cached on its own schedule.
- Layer a fine-grained `fields` filter on top for bandwidth:
  `fields=items(id,snippet(title,position))`. Commas select, `*` is a
  wildcard, parentheses nest, `/` reaches into a sub-object. Say plainly that
  `part` selects groups and `fields` trims within them — "the `part`
  parameter cannot be used to filter nested properties."

### Take this: a quota priced per method

- Give each project a daily budget in **units** — YouTube's default is 10,000
  — and publish a price for every method:

  | Method | Cost |
  |---|---|
  | `videos.list` | 1 |
  | `commentThreads.list` | 1 |
  | `videos.update` | 50 |
  | `playlistItems.insert` | 50 |
  | `captions.download` | 200 |

- Price writes far above reads ("usually costs `50` units") so a script that
  edits in a loop runs out long before one that reads.
- Give the heaviest operations **separate small allowances**: YouTube gives 100
  `search.list` and 100 `videos.insert` calls a day outside the shared pool.
- Charge **every** request, including invalid ones: "All API requests,
  including invalid requests, incur a quota cost of at least one point." And
  charge each page of a paginated list again.
- Return `403` with reason `quotaExceeded` when the budget is gone.
- Why it is worth copying: requests-per-second limits protect the servers;
  a priced quota protects the business, and tells the integrator in advance
  which design is affordable.

### Take this: a type name on everything

- Every resource has `kind`, a namespaced type string: `"youtube#video"`. Every
  list response has its own kind: `"youtube#videoListResponse"`.
- Every resource and list has an `etag`.

### Take this: ETags for reads and for writes

- Re-request with the cached ETag and get `304 Not Modified` if nothing changed.
- Send the ETag on update or delete; a mismatch fails the write. Lost updates
  become an error instead of a surprise.

### Take this: resumable uploads as a protocol

- Start an upload with a metadata request that returns a **session URI**:
  `POST https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=...`
  with `X-Upload-Content-Length` and `X-Upload-Content-Type`, the resource as
  the body. The response's `Location` header is the session.
- `PUT` the bytes to the session URI.
- After an interruption, ask how much arrived; the server answers
  **`308 Resume Incomplete`** with a `Range` header, and the client resumes
  with `Content-Range: bytes FIRST-LAST/TOTAL`.
- Retry `500`, `502`, `503` and `504` with exponential backoff.
- Upload hosts and paths are separate (`/upload/...`) from metadata endpoints,
  so large bodies never reach the ordinary API front end.

### Pagination

- Lists take `maxResults` (1–50, default 5 on `videos.list`) and `pageToken`.
- Responses carry `nextPageToken`, `prevPageToken` and `pageInfo` with
  `totalResults` and `resultsPerPage`.
- Lookup by ID is not paginated: `id` accepts up to 50 comma-separated IDs,
  and `maxResults` and `pageToken` are ignored with it.
- Require **exactly one** filter where filters are alternatives: `videos.list`
  takes one of `chart`, `id` or `myRating`.

### Errors

- Each error has an HTTP status and a camelCase **reason**. Document reasons in
  three tiers: core errors shared by all methods (`badRequest`,
  `invalidValue`, `authTokenExpired`, `quotaExceeded`), common request errors
  (`missingRequiredParameter`, `invalidPageToken`), and per-method reasons
  (`videoNotFound` from `commentThreads.list`).
- Per-method sections then say only what is new, and state that they "could
  also return errors listed in" the shared tiers.

### Formats

- Instants are ISO 8601 (`snippet.publishedAt`). Durations are ISO 8601
  durations: `contentDetails.duration` is `PT15M51S`.
- Writes "always require user authorization" (OAuth 2.0); public reads can use
  an API key.

---

## Recognisable markers

1. A required `part=snippet,contentDetails,statistics` on every call.
2. `kind: "youtube#video"` and `kind: "youtube#videoListResponse"`.
3. A per-method quota cost table in units against a daily budget.
4. `nextPageToken`, `prevPageToken` and `pageInfo.totalResults`.
5. `308 Resume Incomplete` during uploads.

---

## Do not copy

- **Counts as strings.** `statistics.viewCount` is typed `string`. A count is a
  number; if you fear overflow in JavaScript, say so and use a string
  deliberately, everywhere, with a documented reason.
- **`part` on writes with destructive semantics.** On `videos.update`, "when
  updating a part, omitted properties such as `snippet.description` and
  `snippet.tags` are cleared," so a client that sets only the title wipes the
  description. Use field masks or `PATCH` merge semantics.
- **Charging for invalid requests.** It punishes developers for bugs in their
  first hour. Charge for work done; rate-limit the rest.
- **`totalResults` on every list.** A total costs a count query, and the list
  is already paged by token. Omit it, or say whether it is exact.
- **`308` for "keep going."** `308` is Permanent Redirect in RFC 9110; YouTube's
  "Resume Incomplete" reuses the number. Return `200` with progress in a body,
  or use the IETF resumable upload draft.
- **A namespaced `kind` in JSON.** `"youtube#video"` predates JSON-LD and media
  types and solves nothing a plain `"video"` would not.

---

## Sources

YouTube Data API documentation (Google for Developers), read 2026-12-29:
[getting started](https://developers.google.com/youtube/v3/getting-started) ·
[quota costs](https://developers.google.com/youtube/v3/determine_quota_cost) ·
[errors](https://developers.google.com/youtube/v3/docs/errors) ·
[Videos resource](https://developers.google.com/youtube/v3/docs/videos) ·
[Videos: list](https://developers.google.com/youtube/v3/docs/videos/list) ·
[Videos: update](https://developers.google.com/youtube/v3/docs/videos/update) ·
[resumable uploads](https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol)

Not verified: the JSON shape of an error body (the errors page documents
types and reasons in tables, without a sample); whether `totalResults` is
exact; whether quota cost varies with `part`; and the base path
`/youtube/v3/` for non-upload calls, which is inferred from the upload URL.
The example response is assembled from the documented skeleton.
