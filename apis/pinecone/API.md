# API.md — Pinecone style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Pinecone's vector
> database API.
>
> **Pick this style when** you run a multi-tenant data service where writes
> are eventually consistent, each customer's data lives on its own host, and
> integrators need a dated, quarterly version they can pin and plan around.
>
> **Do not pick it when** you need read-your-writes consistency or strict
> REST resource modelling. Pinecone's data plane is RPC-shaped and says so.

## Identity in one line

A required `X-Pinecone-Api-Version: YYYY-MM` released quarterly and supported
for a year; a global control plane plus a host per index; namespaces created
on first write; verb-suffixed `POST` routes that answer `202`; and errors with
a gRPC-style `code`, a stable `reason` and structured `details`.

---

## Rules

### Take this: dated quarterly versions with a published window

- Pin with a header on every request: `X-Pinecone-Api-Version: 2026-10`. Name
  versions by release month, `YYYY-MM`.
- Release a new stable version **quarterly**, and publish a release candidate
  of the next one about three months before it ships.
- Support each stable version "for a minimum of 12 months", which leaves at
  least nine months to migrate after its successor arrives.
- Write down what counts as breaking: removing or renaming a parameter,
  removing enum values, changing a field's type, adding a required parameter,
  making an optional one required, changing authentication requirements.
- Publish the reference per version, with the version in the docs URL, so an
  integrator reads the contract they are pinned to.

### Control plane and data plane are different hosts

- Manage indexes on one global host: `https://api.pinecone.io/indexes`.
- Serve each index's data from its own host, returned as `host` by
  `GET /indexes/{index_name}`:

  ```json
  { "name": "article-search", "host": "article-search-d12e6e6.svc.aped-4627-b74a.pinecone.io",
    "deletion_protection": "disabled", "status": { "ready": true, "state": "Ready" } }
  ```

- Tell clients to poll the index until `status.ready: true` before sending
  data, and to target the data host directly in production. Looking the host
  up by name on every call adds "an extra call … and another possible point of
  failure".
- Guard destructive control-plane calls with a flag on the resource
  (`deletion_protection`) rather than a confirmation parameter.

### Authentication

- Send the key in a dedicated header: `Api-Key: $PINECONE_API_KEY`, with
  `Content-Type: application/json`.
- Scope keys to a project. A key is valid only for "the target project".

### Data: documents, namespaces, eventual consistency

- Partition every index into **namespaces**, one per tenant if needed. Create a
  namespace on first write; give the unnamed one an explicit name
  (`__default__`).
- Use verb-suffixed `POST` routes under the namespace:

  ```text
  POST /namespaces/{namespace}/documents/upsert
  POST /namespaces/{namespace}/documents/search
  POST /namespaces/{namespace}/documents/fetch
  POST /namespaces/{namespace}/documents/list
  ```

- Identify each document by a client-chosen `_id`. Prefix the reserved fields
  (`_id`, `_score`) so they can never collide with a customer's field names.
- Store any field not declared in the index schema as filterable metadata.
- Make upsert a full replace: "fields you omit are removed". Offer a separate
  update for partial changes.
- Validate a batch all-or-nothing: "If any document fails schema validation,
  the whole request fails and nothing is written."
- Answer an accepted write with `202` and say how stale reads may be:
  documents "become searchable within about a minute".
- Return what the write cost: `{"upserted_count": 2, "usage":
  {"embed_total_tokens": 24}}`. Retries of a metered write are billed again;
  say so.

### Search and listing

- Search with a list of scoring clauses (`score_by`) and an optional `filter`,
  and require an explicit `fusion` block (`{"type": "rrf"}`) when mixing
  clause types:

  ```json
  {
    "top_k": 10,
    "score_by": [{ "type": "text", "fields": ["body"], "query": "machine learning" }],
    "filter": { "$and": [{ "category": { "$eq": "accessories" } }] },
    "include_fields": ["title", "body"]
  }
  ```

- Return `matches[]` carrying `_id` and `_score`. Only send the fields the
  caller named in `include_fields`.
- List IDs with `prefix`, `limit` (maximum 100) and a `pagination_token` taken
  from the previous response's `pagination.next`, which is present only when
  more pages follow. Report `usage.read_units` on reads.
- Recommend structured IDs (`report-2026#chunk-3`) so a prefix list can fetch
  every chunk of one source document.

### Limits are documented by scope

- Publish per-second limits per operation **and** per scope: upsert 100
  requests and 50 MB per namespace; query 100 requests per namespace and 2,000
  read units per namespace and per index; fetch 100 and list 200 requests per
  index.
- Publish hard batch limits: 1,000 records and 2 MB per vector upsert, 96 per
  request that embeds text, `top_k` at most 10,000, 1,000 IDs per fetch or
  delete, 10,000 values per `$in` or `$nin`.
- Publish identifier limits: index names up to 45 characters of `a-z`, `0-9`
  and `-`; namespaces and record IDs up to 512 ASCII characters.
- Say what metadata cannot hold: no `null` values ("remove the key") and no
  nested objects.

### Async jobs

- Run bulk loads as a job: `POST /bulk/imports` with a storage `uri`
  (`s3://…`, `gs://…`, or an Azure Blob URL) returns an `id`.
- Poll `GET /bulk/imports/{id}` for `status` (`Pending`, `InProgress`,
  `Failed`, `Completed`, `Cancelled`), `percentComplete` and `recordsImported`.
- Let the caller choose what an error does to the job: `onError` is `abort` or
  `continue`.
- Make cancel safe to repeat: it "has no effect if the operation is already
  finished".

### Errors

- One envelope, with the status repeated in the body:

  ```json
  {
    "status": 400,
    "error": {
      "code": "INVALID_ARGUMENT",
      "reason": "TOO_MANY_DOCUMENTS",
      "message": "Number of documents (1001) exceeds the maximum limit of 1000 documents per upsert request. Split the documents across smaller requests.",
      "details": { "actual_documents": 1001, "limit_documents": 1000 }
    }
  }
  ```

- `code` is the broad category; `reason` is the specific, stable cause;
  `details` carries the numbers a client needs to fix the request. Tell clients
  `message` wording "can change, so don't parse it".
- Separate a per-minute limit from a monthly one in `reason`
  (`RATE_LIMIT_EXCEEDED`, `MONTHLY_LIMIT_EXCEEDED`).
- Say when to retry: `429`, `500`, `502`, `503`, `504` with exponential
  backoff; `409` `ABORTED` once the index is no longer scaling or migrating;
  every other `4xx` only after fixing the cause.

---

## Recognisable markers

1. `X-Pinecone-Api-Version: YYYY-MM`, quarterly, with a 12-month window.
2. `api.pinecone.io` for indexes; a per-index `*.svc.*.pinecone.io` host for data.
3. `Api-Key` header.
4. `POST /namespaces/{namespace}/documents/upsert` answering `202`.
5. Errors with `status`, `code`, `reason` and numeric `details`.

---

## Do not copy

- **Defaulting to the oldest version.** A request without the version header
  gets the oldest supported version, and when that one retires, requests "move
  to the next oldest stable version, which may include breaking changes".
  Require the header and reject requests without it.
- **Plain-text errors from the edge.** `401`, and the `400`, `403` and `429`
  produced by the authentication and rate-limiting layer, return a plain-text
  body (`Unauthorized`) instead of the error object. Every response with a
  body should share one envelope.
- **Two error schemas.** The document endpoints use the envelope above; the
  vector and bulk-import operations return `rpcStatus`, where `code` is an
  integer. And `reason` and `details` exist only from `2026-10`.
- **Two casings.** Document routes are `snake_case` (`upserted_count`,
  `pagination_token`); bulk import is camelCase (`integrationId`, `errorMode`,
  `percentComplete`).
- **`403` for an exhausted quota.** It is listed for both "quota exceeded" and
  "deletion protection is on". Quota is `429` or `402`; reserve `403` for
  permission.
- **Three data APIs at once.** The Vectors API, the Records API and the
  Documents API all live in the current version, each tied to the kind of index
  it was created with. Migrate data, not clients.

---

## Sources

Pinecone documentation, read 2026-12-29:
[versioning](https://docs.pinecone.io/reference/api/versioning) ·
[errors](https://docs.pinecone.io/reference/api/errors) ·
[authentication](https://docs.pinecone.io/reference/api/authentication) ·
[rate limits](https://docs.pinecone.io/reference/api/database-limits/rate-limits) ·
[operation limits](https://docs.pinecone.io/reference/api/database-limits/operation-limits) ·
[identifier limits](https://docs.pinecone.io/reference/api/database-limits/identifier-limits) ·
[known limitations](https://docs.pinecone.io/reference/api/known-limitations) ·
[target an index](https://docs.pinecone.io/guides/indexes/target-an-index) ·
[Documents API](https://docs.pinecone.io/guides/get-started/documents-api) ·
[list IDs](https://docs.pinecone.io/guides/data/list-record-ids) ·
[upsert documents (2026-10)](https://docs.pinecone.io/reference/api/2026-10/data-plane/upsert_documents) ·
[search documents (2026-10)](https://docs.pinecone.io/reference/api/2026-10/data-plane/search_documents) ·
[start import (2026-10)](https://docs.pinecone.io/reference/api/2026-10/data-plane/start_import) ·
[describe import (2026-10)](https://docs.pinecone.io/reference/api/2026-10/data-plane/describe_import) ·
[fetch documents (2026-10)](https://docs.pinecone.io/reference/api/2026-10/data-plane/fetch_documents) ·
[list documents (2026-10)](https://docs.pinecone.io/reference/api/2026-10/data-plane/list_documents) ·
[describe index (2026-10)](https://docs.pinecone.io/reference/api/2026-10/control-plane/describe_index)

Not verified: any rate-limit response headers (the rate-limits page documents none); key
roles beyond the default "ReadWrite access to all indexes"; the
`deletion_protection` value that turns it on (only `disabled` appears in the
examples read); and the current release candidate's name. Nothing here was
tested against the live API.
