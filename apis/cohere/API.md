# API.md — Cohere style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Cohere's v2 API.
>
> **Pick this style when** your API is a set of single-purpose retrieval
> primitives — embed, rerank, classify, generate with citations — that
> clients compose into a search or RAG pipeline, and where the cost unit
> differs from endpoint to endpoint.
>
> **Do not pick it when** you need resource CRUD, pagination or webhooks.
> Cohere's surface is stateless calls; its conventions are about what goes in
> and what comes back from one of them.

## Identity in one line

One verb per endpoint (`/v2/embed`, `/v2/rerank`, `/v2/chat`), a required
`input_type` that says what an embedding is *for*, results that point back
to inputs by `index`, a `meta.billed_units` receipt on every response, and
citations as first-class output.

---

## Rules

### Take this: say what an input is for

The single best idea in this API.

- Make the caller declare the **purpose** of what it sends. Embed requires
  `input_type`, one of `search_document`, `search_query`, `classification`,
  `clustering` or `image`:

  ```jsonc
  // POST https://api.cohere.com/v2/embed
  {
    "model": "<embedding model>",
    "input_type": "search_query",
    "texts": ["how do I rotate an API key?"],
    "embedding_types": ["float", "int8"]
  }
  ```

- A document and a query about it are not symmetric, and a server that knows
  which is which can treat them differently. Requiring the field means no
  client gets the wrong behaviour by default.
- Let the caller choose the **output encodings** in one call:
  `embedding_types` takes `float`, `int8`, `uint8`, `binary`, `ubinary` or
  `base64`, and the response groups `embeddings` by type. A client that stores
  `int8` and re-ranks with `float` makes one request, not two.
- Make truncation an explicit choice: `truncate` is `NONE`, `START` or `END`.
  `NONE` means "fail rather than silently drop my text."
- State batch limits as numbers: "Maximum number of texts per call is `96`."

### Take this: results that point back to inputs

- Rerank takes `query`, `documents` (strings) and an optional `top_n`, and
  returns `results` ordered by score, each with the `index` of the document in
  the request and a `relevance_score` normalised to `[0, 1]`:

  ```jsonc
  {
    "id": "<response id>",
    "results": [
      { "index": 3, "relevance_score": 0.97 },
      { "index": 0, "relevance_score": 0.41 }
    ],
    "meta": { "api_version": { /* ... */ }, "billed_units": { "search_units": 1 } }
  }
  ```

- Return positions, not copies. The client already has the documents; echoing
  them back wastes bandwidth and invites mismatches.
- Normalise scores to a documented range so a threshold means the same thing
  across queries.
- Distinguish a limit from advice. Cohere says it recommends "against sending
  more than 1,000 documents in a single request" and truncates each to
  `max_tokens_per_doc` (default 4096). Say which numbers are enforced.

### Take this: a receipt on every response

- Put a `meta` object on each response with `api_version` and `billed_units`.
  Bill in the unit that matches the work: `search_units` for rerank, tokens
  for chat. A client can reconcile its invoice from responses alone.
- Report cached input separately (`cached_tokens`) so callers can see what
  caching saved.

### Take this: citations as structured output

- Accept grounding material as `documents` — plain strings, or objects with a
  `data` field and an optional `id` for citation.
- Return citations on the message: `message.citations`, each pointing at its
  `sources`. Control them with `citation_options` (keyed by `mode`), not a
  free-form quality knob.
- Stream them as their own events — `citation-start` and `citation-end` — so a
  UI can underline text as it appears.

### Chat

- `POST /v2/chat` with a required `model` and `messages`; a `system` role
  replaces the old `preamble`.
- Read output from `message.content[0].text`; tool calls from
  `message.tool_calls`, each with an ID that the `tool` role message echoes as
  `tool_call_id`.
- Expose the model's plan separately: `tool_plan` is returned beside
  `tool_calls` and is appended to `messages` on the next turn.
- `finish_reason` is an upper-case enum: `COMPLETE`, `STOP_SEQUENCE`,
  `MAX_TOKENS`, `TOOL_CALL`, `ERROR`, `TIMEOUT`.
- `tool_choice: "REQUIRED"` forces at least one tool call.
- Stream with `"stream": true`. Events are kebab-case, each with a `type`, and
  follow a fixed order: `message-start`, `content-start`, `content-delta`…,
  `content-end`, `message-end`; tool turns use `tool-plan-delta`,
  `tool-call-start`, `tool-call-delta`, `tool-call-end`.

### Errors and limits

| Status | Meaning |
|---|---|
| `400` | The request body is not valid |
| `401` | API key missing, invalid or expired |
| `402` | Billing limit reached |
| `404` | Resource (a model, a connector) not found |
| `429` | Rate limit exceeded |
| `499` | The client cancelled the request |
| `500` | Unexpected server error |

- Write messages that name the limit that was hit: "trial token rate limit
  exceeded, limit is 100000 tokens per minute."
- Split keys into **trial** and **production** and publish both sets of
  limits per endpoint. Cohere's trial chat is 20 requests per minute against
  500 in production; rerank is 10 against 1,000; trial keys are also capped
  at 1,000 calls a month.
- Accept an optional `X-Client-Name` header — "the name of the project that is
  making the request" — so usage can be attributed without a key per project.

---

## Recognisable markers

1. A required `input_type` on embed (`search_document`, `search_query`, …).
2. `embedding_types` returning several encodings in one response.
3. Rerank `results` of `{ index, relevance_score }`.
4. `meta.billed_units` on every response.
5. Kebab-case stream events like `content-delta` and `citation-start`.

---

## Do not copy

- **Version in the path *and* a dated header.** v2 lives at `/v2/...`, while the
  versioning page still describes a `Cohere-Version` header with dates such as
  `2022-12-06` and a default of "no version, meaning pre-`2021-11-08`." Pick
  one mechanism, and never default to the oldest behaviour.
- **`499`.** It is an nginx convention, not an HTTP status. A cancelled request
  has no response to send; log it as such, and do not document it as
  something a client receives.
- **Upper-case enums in a lower-case API.** `COMPLETE` and `REQUIRED` beside
  `search_query` and `content-delta` gives one API three casing conventions.
- **Kebab-case event names.** `content-delta` cannot be used as an identifier
  in most languages without quoting. Use `snake_case` or dotted names.
- **Removing features in a major version without equivalents.** v2 dropped
  `conversation_id`, `connectors` and `prompt_truncation`, and marked a
  replacement for `force_single_step` as "coming soon." Ship the replacement
  before the removal.
- **No rate-limit headers.** The rate-limit page documents none. Clients then
  learn their quota only by hitting it.

---

## Sources

Cohere documentation, read 2026-12-29:
[errors](https://docs.cohere.com/reference/errors) ·
[Embed](https://docs.cohere.com/reference/embed) ·
[Rerank](https://docs.cohere.com/reference/rerank) ·
[Chat](https://docs.cohere.com/reference/chat) ·
[streaming](https://docs.cohere.com/docs/streaming) ·
[migrating from v1 to v2](https://docs.cohere.com/docs/migrating-v1-to-v2) ·
[rate limits](https://docs.cohere.com/docs/rate-limits) ·
[versioning](https://docs.cohere.com/reference/versioning)

Not verified: the JSON shape of error bodies (the errors page lists statuses
and messages, not a schema); the fields inside `meta.api_version`; whether
`top_n` and the 1,000-document recommendation interact with billing; the full
event payload schemas (the streaming page shows SDK reprs, not raw SSE); and
how `X-Client-Name` is used. The example responses are assembled from the
documented fields.
