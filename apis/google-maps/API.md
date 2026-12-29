# API.md — Google Maps Platform web services style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a metered, key-authenticated query API where
> **the caller must name every field it wants, and the field list sets the
> price**, with a closed status vocabulary that separates "no results" from
> "you did something wrong".
>
> **Pick this style when** each request has a real marginal cost (third-party
> data, compute, licensing), responses can be very wide, and you bill or quota
> per call, so that asking for less should cost less.
>
> **Do not pick it when** your clients are humans exploring the API. A
> mandatory field mask is friction by design.
>
> **Different from `apis/google-aip`**, which covers Google's general API
> design guide, and from `apis/mapbox`. This file is the Maps web services as
> shipped, in two generations.

## Identity in one line

Legacy `GET .../geocode/json?key=` calls with a `status` enum in the body;
new `POST places:searchText` calls with `X-Goog-Api-Key`, a required
`X-Goog-FieldMask`, and a bill that follows the mask.

---

## Rules

### Field masks are required, and they set the price

The reason to choose this style.

- **There is no default field list.** A request without a field mask is an
  error, not "give me everything":

  ```bash
  curl -X POST -d '{"textQuery": "pizza in New York", "pageSize": 5}' \
    -H 'Content-Type: application/json' \
    -H 'X-Goog-Api-Key: API_KEY' \
    -H 'X-Goog-FieldMask: places.id,nextPageToken' \
    'https://places.googleapis.com/v1/places:searchText'
  ```

- Accept the mask as the `X-Goog-FieldMask` header or as a `$fields` / `fields`
  URL parameter. Comma-separated, **no spaces anywhere**.
- Paths follow the response: list methods prefix with the collection
  (`places.displayName,places.formattedAddress`), single-object methods do not
  (`displayName,formattedAddress`). Paging fields such as `nextPageToken` must
  be named too.
- **Tie the price to the fields.** Fields fall into billing SKUs, and asking
  only for the fields you need keeps a request in a cheaper one. `*` works for
  testing and bills at the most expensive SKU; say plainly not to use it in
  production.
- The result: a caller who wants IDs only pays for IDs only, and a wide object
  can grow without making everyone's responses slower or dearer.

### Two generations, one migration path

- **Legacy services** are `GET`s with parameters in the URL and the output
  format as a path segment:

  ```
  https://maps.googleapis.com/maps/api/geocode/json?address=...&key=API_KEY
  ```

  HTTPS is required; `json` (recommended) or `xml`.
- **New services** are `POST`s with a JSON body, the key in `X-Goog-Api-Key`
  (or an OAuth token), JSON responses only, and `camelCase` fields.
- Publish a mapping for every renamed parameter and field when you replace a
  generation: `query` → `textQuery`, `pagetoken` → `pageToken`, `language` →
  `languageCode`, `type` → `includedType` (one value),
  `business_status` → `businessStatus`, `place_id` → `id`.

### Status vocabulary (legacy)

- Every legacy response carries a `status` from a closed set:

  | `status` | Meaning | Retry? |
  |---|---|---|
  | `OK` | At least one result | — |
  | `ZERO_RESULTS` | Valid request, nothing found | No |
  | `OVER_DAILY_LIMIT` | Key missing or invalid, billing off, or a self-imposed cap reached | No |
  | `OVER_QUERY_LIMIT` | Over quota | Later |
  | `REQUEST_DENIED` | Request refused | No |
  | `INVALID_REQUEST` | Required parameter missing | No |
  | `UNKNOWN_ERROR` | Server-side failure | Yes |

- `ZERO_RESULTS` is the one worth keeping: an empty answer to a good question
  is not an error, and a client should not retry it or log it as one.
- Add an `error_message` with detail when the status is not `OK`, and say it
  may be absent and its wording may change.
- Always return `results`, empty when nothing matched, so clients never
  null-check the collection.
- In the new generation, move status and message to the HTTP response itself.

### Results that resist misuse

- Give every place a stable `place_id` (new: `id`, plus a resource name
  `places/{id}`) that works across all the Maps APIs.
- Return the human string **and** the parsed parts: `formatted_address` for
  display, `address_components[]` (`long_name`, `short_name`, `types[]`) for
  code, and tell clients not to parse the former.
- Say how good an answer is: `geometry.location_type` is `ROOFTOP`,
  `RANGE_INTERPOLATED`, `GEOMETRIC_CENTER` or `APPROXIMATE`, and
  `partial_match` flags an inexact match.
- Localised text is an object, not a string: `displayName` has `text` and
  `languageCode`.
- Attach attribution to each result (`attributions`) instead of to the whole
  response.

### Pagination (new Text Search)

- `pageSize` from 1 to 20 (default 20) and a `nextPageToken` in the response
  while more exist; send it back as `pageToken`.
- Require every other parameter to match the first request; otherwise fail with
  `INVALID_ARGUMENT`.
- Cap the whole result set and say so: at most 60 results across all pages,
  "subject to change".
- Warn that identical requests may return different lists.

### Robust clients

- Limit URLs to 16,384 characters across all web services.
- Build URLs from parts and treat user input as literal, encoding it; never
  re-encode a signed URL after signing.
- Retry 4xx/5xx responses and dropped connections **with increasing delays**,
  but not errors a retry cannot fix (`INVALID_REQUEST`, `ZERO_RESULTS`).
- Tell clients not to assume the same response shape for different queries,
  and to extract only the values they need.

### Keys

- Restrict every key with **one application restriction** (websites, IP
  addresses, Android apps by package and SHA-1, iOS apps by bundle ID) and
  **one or more API restrictions**.
- One key per app, so a leak is rotated without touching the others. Store
  keys outside the source tree. Rotation creates a new key with the same
  restrictions.
- For URL-based APIs that run in browsers (Static Maps, Street View), require
  a **digital signature** made server-side with a signing secret, on top of the
  key.

---

## Recognisable markers

1. `X-Goog-FieldMask` required on every new-style request, billed per field.
2. `status: "ZERO_RESULTS"` as a success with no results.
3. `place_id` / `places/{id}` reusable across every Maps API.
4. `POST /v1/places:searchText` custom-method URLs beside legacy
   `/maps/api/{service}/{json|xml}`.
5. API keys restricted by app and by API, plus signed URLs for static images.

---

## Do not copy

- **Status in the body.** The legacy services describe failures only through a
  `status` field. The new generation moved status to the HTTP response, which
  is the admission. Use HTTP status codes, with a machine-readable code beside
  them.
- **One status for several problems.** `OVER_DAILY_LIMIT` means a bad key,
  billing being off, a cap being hit *or* an invalid payment method. Give each
  its own code.
- **A field name that changes meaning.** Legacy `name` was the place's name;
  in the new API `name` is the resource name and the place's name moved to
  `displayName.text`. Rename the old field, never repurpose it.
- **Keys in query strings.** Legacy `key=API_KEY` ends up in logs and
  referrers. Use a header, as the new services do.
- **XML as a peer format.** It doubles the surface for a format almost nobody
  should choose.
- **Casing that changes with the generation.** `snake_case` then `camelCase`
  forces every client to map names twice during a migration. Pick one at the
  start.

---

## Sources

Google Maps Platform documentation, read 2026-12-29:
[Geocoding requests and responses](https://developers.google.com/maps/documentation/geocoding/requests-geocoding) ·
[web service best practices](https://developers.google.com/maps/documentation/geocoding/web-service-best-practices) ·
[Places: choose fields](https://developers.google.com/maps/documentation/places/web-service/choose-fields) ·
[Text Search (New)](https://developers.google.com/maps/documentation/places/web-service/text-search) ·
[migrate to Text Search (New)](https://developers.google.com/maps/documentation/places/web-service/migrate-text) ·
[migrate the Places response](https://developers.google.com/maps/documentation/places/web-service/migrate-response) ·
[API security best practices](https://developers.google.com/maps/api-security-best-practices)

These pages were read through a summarising fetch, so quoted wording is close
but may not be exact.

Not verified: the HTTP status that accompanies a non-`OK` legacy `status`
(the pages do not say), the JSON error body of the new services, how long a
`pageToken` stays valid, and the exact SKU each Places field maps to. Not read
(the fetch failed): the Routes API field-mask page, so this file does not claim
that Routes behaves the same way.
