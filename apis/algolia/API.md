# API.md — Algolia style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Algolia's Search
> REST API.
>
> **Pick this style when** your API is a latency-critical read path called
> straight from browsers and phones, writes are bulk and can be eventually
> consistent, and you need to hand each end user a credential that can only
> see *their* slice of the data — without a round trip to mint it.
>
> **Do not pick it when** writes must be visible the moment they return, or
> when clients cannot be trusted to implement host failover. Algolia's
> availability model assumes a smart client.

## Identity in one line

Per-application hostnames with client-side failover, asynchronous writes
that return a `taskID`, batch operations as a list of `{action, body}`, and
secured API keys that a backend derives locally from a parent key with
restrictions baked in.

---

## Rules

### Take this: keys derived offline, with restrictions inside

The single best idea in this API.

- Let a backend create a scoped credential **without calling you**: Algolia's
  secured API key is created "on your server without any request to Algolia,"
  from a parent search key and a set of restrictions.
- Restrictions travel inside the key and the server enforces them on every
  request:

  | Restriction | Effect |
  |---|---|
  | `filters` | "always applied when using this API key" — e.g. `visible_by:group/Finance` |
  | `searchParams` | search parameters that are always applied |
  | `validUntil` | when the key expires |
  | `restrictIndices` | which indices it can read |
  | `restrictSources` | which IP ranges may use it |
  | `userToken` | which user the rate limit is counted against (otherwise it is per IP) |

- A derived key inherits all of its parent's restrictions and may only narrow
  them. Never allow an admin key as a parent.
- Revocation is by parent: "If a secured API key is compromised, invalidate the
  search API key used to generate it."
- Why it is worth copying: a per-user, per-request token normally costs a call to
  an auth service on every page load. A locally derived key costs a local computation, and
  the user cannot edit the filter that hides other people's data.

### Take this: hostnames per tenant, with failover in the client

- Give each application its own hosts: `https://{APPLICATION_ID}.algolia.net`,
  `https://{APPLICATION_ID}-dsn.algolia.net` where a Distributed Search
  Network is enabled.
- Publish fallback hosts and **tell clients to retry across them**:
  `https://{APPLICATION_ID}-1.algolianet.com`, `-2`, `-3`, in random order "to
  ensure an even load across the three servers."
- The fallback domain is different from the primary domain, so a DNS failure on
  one does not take out both.
- Authenticate with two headers on every request: `x-algolia-application-id`
  and `x-algolia-api-key`.

### Take this: asynchronous writes, stated as such

- Every indexing write is queued: "Indexing tasks are asynchronous ... a task is
  created on a queue and completed depending on the load on the server."
- Return a `taskID` from every write, plus what the client needs to correlate —
  `objectID` and an RFC 3339 `updatedAt` on a partial update; `objectIDs` on a
  batch.
- Expose the task: `GET /1/indexes/{indexName}/task/{taskID}` returns
  `status` `published` when done and `notPublished` otherwise.
- A `200` on a write means "queued," and the docs say so: "a successful response
  means the task was queued, not necessarily completed."

### Take this: batches as an ordered list of actions

- One endpoint for mixed writes: `POST /1/indexes/{indexName}/batch` with a
  `requests` array of `{ "action": ..., "body": ... }`:

  ```json
  {
    "requests": [
      { "action": "addObject", "body": { "name": "Betty Jane McCamey" } },
      { "action": "partialUpdateObjectNoCreate", "body": { "objectID": "42", "stock": 0 } },
      { "action": "deleteObject", "body": { "objectID": "17" } }
    ]
  }
  ```

- Actions are a closed set — `addObject`, `updateObject`,
  `partialUpdateObject`, `partialUpdateObjectNoCreate`, `deleteObject`,
  `delete`, `clear` — and "run in the order they're specified."
- Name the create-or-not behaviour in the action, not in a flag the reader has
  to find: `partialUpdateObject` versus `partialUpdateObjectNoCreate`.

### Take this: server-side operators on partial updates

- Let a partial update express *how* to change an attribute, so concurrent
  writers do not need read-modify-write:

  ```json
  { "stock": { "_operation": "Decrement", "value": 1 } }
  ```

- Operations: `Increment`, `Decrement`, `Add`, `Remove`, `AddUnique` (array
  set-add), and two conditional ones — `IncrementFrom` (only if the current
  value equals the one given) and `IncrementSet` (only if the given value is
  greater). Those two are compare-and-set without a lock.
- `POST /1/indexes/{indexName}/{objectID}/partial`, with `createIfNotExists`
  defaulting to `true`.
- Document the difference from a full update: `saveObjects` replaces the record
  and "attributes you omit are removed"; `partialUpdateObjects` "preserve[s]
  the rest."
- For full reindexing, build a temporary index and swap it in, so readers "never
  search a partly filled index."

### Search responses

- `POST /1/indexes/{indexName}/query` with `query`, `hitsPerPage`, `page` and
  other parameters — or one `params` string, "URL-encoded query string," for
  clients that already build one.
- Return `hits` (each with `objectID` and `_highlightResult`), `nbHits`,
  `page`, `nbPages`, `hitsPerPage`, `processingTimeMS`, `query`, `params`.
- Say whether counts are exact: an `exhaustive` object reports which properties
  were "calculated exhaustive (exact) or approximated."
- Report `processingTimeMS` so callers can separate your latency from the
  network's.

### Errors and tracing

- Use status classes (`2xx`, `4xx`, `5xx`); error bodies carry a `message`.
- Return a `Correlation-ID` header on every response. Let the caller send a
  `Request-ID` of exactly 11 alphanumeric characters.
- Bodies are JSON objects or arrays; parameters are in the query string for `GET`
  and `DELETE`, in the body for `POST` and `PUT`. Warn that JSON key order is
  not guaranteed.

---

## Recognisable markers

1. `{APPLICATION_ID}-dsn.algolia.net` with `-1/-2/-3.algolianet.com` fallbacks.
2. `x-algolia-application-id` and `x-algolia-api-key` headers.
3. A `taskID` on every write, and `published` / `notPublished`.
4. Batches of `{ "action": "addObject", "body": ... }`.
5. `"_operation": "IncrementFrom"` in partial updates.

---

## Do not copy

- **`POST` for search.** The query endpoint is a read sent as `POST`, so no
  HTTP cache can store it. If you need long parameters, accept both, and
  document `GET` as the cacheable form.
- **A `params` string inside JSON.** A URL-encoded query string as a JSON field
  means two encodings and two validators for one request. Accept structured
  fields only.
- **Failover as the client's job.** Retrying across randomised hosts is good
  engineering, but every hand-rolled client must reimplement it. Put
  failover behind one name where you can (anycast, DNS health checks).
- **`page`/`nbPages` pagination on search.** Deep pages are expensive and
  unstable on a changing index. Cap the depth and say so.
- **Deprecated fields kept beside their replacements.** `exhaustiveNbHits`
  remains next to `exhaustive.nbHits`. Remove deprecated fields behind a
  version.
- **`createIfNotExists=true` by default.** A typo in an `objectID` silently
  creates a new record. Default to failing.

---

## Sources

Algolia documentation, read 2026-12-29:
[Search REST API overview](https://www.algolia.com/doc/rest-api/search/) ·
[Search an index](https://www.algolia.com/doc/rest-api/search/search-single-index) ·
[Batch indexing operations](https://www.algolia.com/doc/rest-api/search/batch) ·
[Partial update](https://www.algolia.com/doc/rest-api/search/partial-update-object) ·
[Check task status](https://www.algolia.com/doc/rest-api/search/get-task) ·
[generateSecuredApiKey](https://www.algolia.com/doc/libraries/sdk/methods/search/generate-secured-api-key) ·
[user-restricted access to data](https://www.algolia.com/doc/guides/security/api-keys/how-to/user-restricted-access-to-data/) ·
[synchronisation strategies](https://www.algolia.com/doc/guides/sending-and-managing-data/send-and-update-your-data/in-depth/the-different-synchronization-strategies/)

Not verified: how a secured key is computed (the pages read do not describe
the HMAC construction); whether deleting a parent key deletes derived keys;
rate-limit headers and values; the maximum batch size; and whether `GET` is
supported for search. The second and third batch actions in the example are
illustrative bodies built from the documented action names.
