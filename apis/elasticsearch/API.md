# API.md — Elasticsearch style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a search or data-platform API the way
> Elasticsearch's REST API works: underscore-prefixed system endpoints and
> fields, a JSON query language in the request body, universal response
> shaping parameters, and per-request compatibility with the previous major.
>
> **Pick this style when** your API is a query engine — search, analytics,
> logs, metrics — where the query itself is a structured document too rich for
> a query string, and where operators and tools address many targets at once
> (`logs-*,-logs-debug`).
>
> **Do not pick it when** you serve business resources to application
> developers. The underscore namespace, `GET` with a body, and NDJSON bulk are
> optimised for a database, not for a product API.

## Identity in one line

`POST /my-index/_search` with `{"query": {...}}`, `_`-prefixed metadata
(`_id`, `_source`, `_seq_no`), `?filter_path=` on everything, and
`{"error": {"type": ..., "reason": ..., "root_cause": [...]}, "status": 400}`.

---

## Rules

### URLs: user names and system names never collide

- User-named things are bare path segments: `/{index}`, `/{index}/_doc/{id}`.
- System endpoints and verbs start with `_`: `/_search`, `/_bulk`, `/_count`,
  `/_cluster/state`, `/{index}/_settings`, `/{index}/_pit`.
- Because users cannot create names starting with `_` there, the two
  namespaces cannot clash, and an endpoint is recognisable at a glance.
- Metadata fields in documents use the same rule: `_index`, `_id`,
  `_version`, `_seq_no`, `_primary_term`, `_source`, `_score`, `_shards`.

### Multi-target paths

- Accept comma-separated lists, wildcards and exclusions in the target
  segment: `GET /test*,-test3/_search`.
- Control the edge cases with standard parameters on every multi-target API:
  `ignore_unavailable` (skip missing concrete targets), `allow_no_indices`
  (whether a wildcard matching nothing is an error), `expand_wildcards`
  (open, closed, hidden).
- Allow date math in names, in angle brackets and URI-encoded:
  `<logstash-{now/d}>` → `%3Clogstash-%7Bnow%2Fd%7D%3E`.

### Queries are bodies

- Search takes a JSON body: `POST /my-index-000001/_search?from=40&size=20`
  with `{"query": {"term": {"user.id": "kimchy"}}}`.
- Every `GET` that takes a body also accepts `POST`. For HTTP clients that
  cannot send a `GET` body, accept the body in a `source` query parameter.
- Declare `Content-Type`; accept UTF-8 JSON only.
- Response:

  ```jsonc
  {
    "took": 5,
    "timed_out": false,
    "_shards": { "total": 1, "successful": 1, "failed": 0 },
    "hits": {
      "total": { "value": 20, "relation": "eq" },
      "max_score": 1.3,
      "hits": [ { "_index": "my-index-000001", "_id": "0", "_score": 1.3, "_source": { } } ]
    }
  }
  ```

- **Counts carry their precision.** `hits.total.relation` is `eq` when exact,
  `gte` when it is a lower bound. Count accurately only up to
  `track_total_hits` (default 10,000) unless the caller asks for `true`.
- Report partial failure honestly: `timed_out` and `_shards.failed` tell the
  caller the answer may be incomplete, instead of failing the whole request.

### Pagination

- `from` + `size` for shallow pages, capped at 10,000 hits
  (`index.max_result_window`).
- For deep paging, `search_after` with the previous page's sort values, the
  same query and sort on every request, and a **unique tiebreaker**, or hits
  will be missed or duplicated.
- For a consistent view, open a point in time —
  `POST /my-index-000001/_pit?keep_alive=1m` — and pass its `pit.id`; PIT
  searches add the `_shard_doc` tiebreaker automatically.
- Do not offer stateful scroll cursors for new deep-paging use; Elasticsearch
  "no longer recommends" its scroll API for it.

### Response shaping on every endpoint

- `filter_path` trims any response: `?filter_path=took,hits.hits._id`, with
  `*` and `**` wildcards and `-` exclusions (`?filter_path=-_shards`).
  Exclusions apply first.
- `pretty=true` for debugging, `format=yaml` for YAML, `human=true` to add
  `"1h"`/`"1kb"` alongside raw numbers, `flat_settings=true` for dotted keys.
- Units are explicit in values: durations `2d`, `500ms`; sizes `10kb`
  (powers of 1024).

### Writes and concurrency

- Index with a chosen ID: `PUT /{index}/_doc/{id}`; with a generated one:
  `POST /{index}/_doc`. `op_type=create` (or `_create`) means put-if-absent.
- Response: `_index`, `_id`, `_version`, `_seq_no`, `_primary_term`,
  `result` (`created` or `updated`), `_shards`.
- Optimistic concurrency with the values you read:
  `PUT products/_doc/1567?if_seq_no=362&if_primary_term=2`. A mismatch is a
  `409`.
- Visibility is explicit: `refresh=true`, `false` or `wait_for`, so callers
  choose between throughput and read-your-writes.

### Bulk

- `POST /_bulk` or `/{index}/_bulk` with newline-delimited JSON
  (`application/x-ndjson`): an action line, then a source line (none for
  `delete`). The body must end with `\n`.

  ```text
  { "index" : { "_index" : "test", "_id" : "1" } }
  { "field1" : "value1" }
  { "delete" : { "_index" : "test", "_id" : "2" } }
  ```

- Actions: `index`, `create`, `update`, `delete`.
- The response has `took`, `errors` (true if any item failed) and `items` in
  submission order, each with its own `status` and `error`. Clients must check
  `errors` and every item, not just the HTTP status.

### Errors

```json
{
  "error": {
    "root_cause": [ { "type": "document_missing_exception", "reason": "..." } ],
    "type": "document_missing_exception",
    "reason": "...",
    "caused_by": { "type": "...", "reason": "..." }
  },
  "status": 404
}
```

- `error.type` is the machine-readable kind; `reason` is English text.
- Nest `caused_by` and list `root_cause` so the real cause survives layers of
  wrapping.
- No stack traces unless the caller sends `error_trace=true`.

### Compatibility and tracing

- Clients may pin the previous major's request/response format per request
  with `Accept` and `Content-Type: application/vnd.elasticsearch+json;
  compatible-with=7` (on 8.x). Sending the current major is harmless and keeps
  working after an upgrade.
- `X-Opaque-Id` identifies the caller in logs and task lists; use a small
  fixed set of values (one per client), not one per request.
- `traceparent` carries a per-request trace ID into server, slow and
  deprecation logs.

---

## Recognisable markers

1. `_`-prefixed endpoints and metadata: `/_search`, `_id`, `_source`.
2. `{"query": {...}}` bodies on `GET`/`POST` search.
3. `hits.total.{value, relation}` with `eq`/`gte`.
4. `?filter_path=` and `?pretty` on every API.
5. NDJSON `_bulk` with per-item status.

---

## Do not copy

- **`GET` with a body.** Many HTTP stacks drop or reject it; that is why
  `POST` and `?source=` exist. Use `POST` for query endpoints from the start.
- **Exception class names as error types** (`document_missing_exception`).
  They leak implementation and change when code is refactored. Define stable
  codes.
- **One success status for a batch whose items failed.** Bulk reports failures
  per item inside the body, so clients that check only the HTTP status miss
  them. If you keep partial success, make it impossible to overlook, or use
  `207 Multi-Status`.
- **`from`/`size` as the main paging contract.** The 10,000 cap exists because
  deep offsets are expensive. Lead with `search_after`.
- **Wildcard targets in destructive calls.** `DELETE /logs-*` is one typo from
  disaster. Require explicit names for deletes by default.
- **`?pretty` as an API feature.** Formatting is the client's job.

---

## Sources

Elasticsearch documentation, read 2026-12-29:
[API conventions](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/api-conventions) ·
[Common options](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/common-options) ·
[Optimistic concurrency control](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/optimistic-concurrency-control) ·
[Paginate search results](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/paginate-search-results) ·
[Search API](https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-search) ·
[Index API](https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-index) ·
[Bulk API](https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk)

Error shape from the
[elasticsearch-specification](https://github.com/elastic/elasticsearch-specification)
repository: `ErrorResponseBase` (`error`, `status`) in
`specification/_types/Base.ts` and `ErrorCause` (`type`, `reason`,
`stack_trace`, `caused_by`, `root_cause`, `suppressed`) in
`specification/_types/Errors.ts`.

Not verified:

- The live API. The search response numbers and the error example values are
  illustrative; field names are from the docs and specification.
- The HTTP status of a bulk response with failed items: the bulk page shows
  per-item failures but does not state it.
- Whether wildcard deletes are allowed by default was not checked.
