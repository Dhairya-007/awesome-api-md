# API.md — X API v2 style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will return lean objects by default, let callers opt into
> fields and related objects per type, report every failure as RFC 7807
> problem details, and say exactly which rate-limit bucket a `429` came from.
>
> **Pick this style when** your objects are big, your clients each want a
> different slice of them, and related objects (authors, media, quoted items)
> repeat across a page and should be sent once.
>
> **Do not pick it when** clients are simple scripts that want one complete
> object per call. Assembling `data` with `includes` is work every client must
> do.

## Identity in one line

Minimal objects, `tweet.fields` / `expansions` with related objects side-loaded
into `includes`, `meta.next_token` cursors, problem-details errors, and minor
versions you can pin with a header.

---

## Rules

### Minimal by default, fields by request

- Return the smallest useful object. A post lookup returns only `id`, `text`
  and `edit_history_tweet_ids` unless asked for more.
- Give **each object type its own fields parameter**: `tweet.fields`,
  `user.fields`, `media.fields`, `poll.fields`, `place.fields`.

  ```bash
  GET /2/tweets/1234567890?tweet.fields=created_at,public_metrics,lang
  ```

- A field is all or nothing. `public_metrics` returns every metric; there is
  no `public_metrics.like_count`.
- A missing field means `null` or empty. Do not send `null`s for fields
  nobody asked for.
- IDs are **strings** (`"id": "2244994945"`), never JSON numbers.

### Expansions and `includes`

The reason to choose this style.

- Related objects are referenced by ID in `data` and, on request, sent once in
  a sibling `includes` object grouped by type:

  ```json
  {
    "data": { "id": "1234567890", "text": "Hello world!", "author_id": "2244994945" },
    "includes": {
      "users": [{ "id": "2244994945", "name": "X Developers", "username": "xdevelopers" }]
    }
  }
  ```

- Name expansions after the field that holds the reference: `author_id`,
  `referenced_tweets.id`, `referenced_tweets.id.author_id`,
  `attachments.media_keys`, `attachments.poll_ids`, `geo.place_id`,
  `pinned_tweet_id`. Several go in one comma-separated `expansions` list.
- Expanded objects come with default fields. Fields on them need **both** the
  expansion and that type's fields parameter:
  `expansions=author_id&user.fields=description,public_metrics`.
- Objects in `includes` carry no position. Clients join them back by ID.
- A page of 100 posts by five authors carries five user objects, not 100.

### Pagination

- `max_results` sets the page size (each endpoint has its own default and
  maximum). The response puts the cursors under `meta`:

  ```json
  {
    "data": [ { "id": "1234", "text": "..." } ],
    "meta": { "result_count": 100, "next_token": "7140w9gefhslx3", "previous_token": "77qp89slxjd" }
  }
  ```

- Send a cursor back as `pagination_token`. When `next_token` is absent, you
  are done.
- A page shorter than `max_results` does not mean the end. Only a missing
  `next_token` does.
- Tokens are opaque and may expire. Results are newest first, within and
  across pages.
- For "anything new since I last looked", use `since_id`, not repeated paging.

### Errors

- Use RFC 7807 problem details, with a `type` URI per kind of failure:

  ```json
  {
    "title": "Invalid Request",
    "detail": "The 'query' parameter is required.",
    "type": "https://api.x.com/2/problems/invalid-request"
  }
  ```

- Keep the `type` set closed and specific: `invalid-request`,
  `resource-not-found`, `not-authorized-for-resource`, `client-forbidden`,
  `missing-scopes`, `unsupported-authentication`, `credits-depleted`,
  `usage-capped`, `rate-limit-exceeded`. Use `about:blank` only for a generic
  error that the status already explains.
- **Add fields that tell the client how to fix it.** `missing-scopes` carries a
  `missing_scopes` array; `unsupported-authentication` carries
  `provided_auth_type` and `supported_auth_types`; `credits-depleted` (`402`)
  carries a `billing_url`; `usage-capped` (`429`) carries `used` and `cap`.
- **Report partial failure inside a `200`.** A lookup of several IDs returns
  what it found in `data` and the rest in `errors`, each with `resource_id`
  and `resource_type`:

  ```json
  {
    "data": [ { "id": "123", "text": "Hello" } ],
    "errors": [ {
      "resource_id": "456", "resource_type": "tweet",
      "title": "Not Found Error",
      "detail": "Could not find tweet with id: [456].",
      "type": "https://api.x.com/2/problems/resource-not-found"
    } ]
  }
  ```

- Statuses: `200`, `201` (create), `204` (delete), `400`, `401`, `402`,
  `403`, `404`, `409`, `429`, `500`, `502`, `503`, `504`.
- Stamp every response, success or failure, with `x-request-id` (16 hex
  characters) and ask for it in support requests.

### Rate limits

- Limit per endpoint, per app (app-only bearer token) and per user (user
  tokens) separately, usually per 15 minutes or 24 hours.
- Report the 15-minute window on every response:

  ```http
  x-rate-limit-limit: 900
  x-rate-limit-remaining: 847
  x-rate-limit-reset: 1705420800
  ```

  and 24-hour windows with `x-app-limit-24hour-*` and
  `x-user-limit-24hour-*` headers.
- On `429`, send `retry-after` in seconds, so clients need not trust their
  clocks, and say in the body which bucket blocked the request:

  ```json
  {
    "type": "about:blank", "title": "Too Many Requests", "status": 429,
    "limit_scope": "app", "limit_window": "15m",
    "limit": 450, "remaining": 0, "reset": 1796174100, "retry_after": 42
  }
  ```

### Versioning

- Major version in the path: `https://api.x.com/2/tweets`. Majors come no more
  than once a year, with migration guides.
- Report the exact minor version on every response: `api-version: 2.175`.
- Let clients **pin a minor version** with a request header:
  `x-api-minor-version: 175`. Reject a malformed or unsupported value with
  `400` and a problem body that lists the supported range. Never fall back
  silently.
- Publish what counts as breaking: removing an endpoint, field or parameter;
  adding a required parameter; changing a type; renaming; **changing status
  codes or error types**; changing scopes. Non-breaking: new endpoints,
  optional parameters, fields and scopes, new message text, and nulling a field
  for privacy or security.

### Edits as new versions

- An edit creates a **new ID**. Each object lists its versions, oldest first,
  in `edit_history_tweet_ids`; a single entry means it was never edited.
- Expose edit state as data: `edit_controls` with `is_edit_eligible`,
  `editable_until` and `edits_remaining`.

### Webhooks

- Register with `POST /2/webhooks`. The URL must be public HTTPS with no
  explicit port.
- **Challenge-response check (CRC):** `GET` the URL with `crc_token` and
  `nonce`; the receiver answers with JSON
  `{"response_token": "sha256=<base64 HMAC-SHA256 of crc_token>"}`.
- Tell receivers to check the token's shape (`^[A-Za-z0-9_-]{48}$`) and the
  request signature **before** signing, or an attacker can get any payload
  signed.
- Run the CRC on creation, on `PUT /2/webhooks/{id}`, and every 30 minutes for
  a webhook not validated in 24 hours. Mark it invalid after 28 hours of
  failures.
- Sign every event with `X-Twitter-Webhooks-Signature-OAuth2: sha256=<base64>`,
  an HMAC-SHA256 of the raw body. Expect `200` within 10 seconds. Offer
  `POST /2/webhooks/replay` to re-send missed events.

---

## Recognisable markers

1. Per-type `*.fields` parameters and an `expansions` list.
2. Related objects side-loaded once in `includes`, joined by ID.
3. `meta.next_token` sent back as `pagination_token`.
4. Problem-details `type` URIs, including partial `errors` inside a `200`.
5. `429` bodies naming `limit_scope` and `limit_window`.

---

## Do not copy

- **Names left over from a rebrand.** Posts are still `tweet.fields`,
  `edit_history_tweet_ids` and `referenced_tweets`, and webhook headers say
  `X-Twitter-`. Name things after what they are, not after the product, so a
  rename does not leave you with two vocabularies.
- **Two signature headers.** `X-Twitter-Webhooks-Signature-OAuth2` and the
  legacy `X-Twitter-Webhooks-Signature`, keyed with different secrets, can both
  arrive during migration. Have one signing scheme with versioned key IDs.
- **A typed error list that the 429 does not use.** `rate-limit-exceeded` is
  listed as a problem type, but the documented `429` body says
  `"type": "about:blank"`. Use your own types consistently.
- **Two shapes for one validation failure.** A malformed
  `x-api-minor-version` returns `type`, `title`, `detail`, `status`; an
  unsupported one returns `errors: [{message}]` with no `status`. One error, one
  shape.
- **Rate-limit headers that describe only one window.** The `x-rate-limit-*`
  headers cover the 15-minute window; 24-hour limits need a second family of
  headers. Report every window the same way, with the window named in the
  value rather than in the header name.

---

## Sources

X developer documentation, read 2026-12-29:
[fields](https://docs.x.com/x-api/fundamentals/fields) ·
[expansions](https://docs.x.com/x-api/fundamentals/expansions) ·
[pagination](https://docs.x.com/x-api/fundamentals/pagination) ·
[response codes and errors](https://docs.x.com/x-api/fundamentals/response-codes-and-errors) ·
[rate limits](https://docs.x.com/x-api/fundamentals/rate-limits) ·
[versioning](https://docs.x.com/x-api/fundamentals/versioning) ·
[edit posts](https://docs.x.com/x-api/fundamentals/edit-posts) ·
[data dictionary](https://docs.x.com/x-api/fundamentals/data-dictionary) ·
[webhooks](https://docs.x.com/x-api/webhooks/introduction) ·
[webhooks quickstart](https://docs.x.com/x-api/webhooks/quickstart)

Not verified: anything against the live API (it needs a paid developer
account). Not read: the OAuth 2.0 scope list, the filtered-stream rules and
reconnection guidance, and how long a deprecated major version keeps working
(the versioning page says only "a defined period"). The 15-minute and 24-hour
limits quoted vary by endpoint and plan.
