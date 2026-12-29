# API.md — Anthropic (Claude API) style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Anthropic's Claude
> API.
>
> **Pick this style when** you ship a fast-moving API where new capabilities
> land monthly, some of them experimental, and clients need to opt in to each
> one by name while staying pinned to a stable base contract — and when
> responses are long, streamed and made of typed parts.
>
> **Do not pick it when** your API is resource CRUD with no streaming. The
> header-pinned versioning travels well; the content-block machinery is for
> generated output.

## Identity in one line

A required, date-valued `anthropic-version` header; opt-in features named
`feature-YYYY-MM-DD` in `anthropic-beta`; responses built from typed content
blocks streamed as named SSE events; and errors with `type`, a code, and a
`request_id`.

---

## Rules

### Take this: two axes of versioning, both explicit

The single best idea in this API.

- **Require** a version header on every request: `anthropic-version:
  2026-10-21`. The value is a date. There is no default to drift on.
- Within a version, preserve existing inputs and outputs. Reserve the right to
  "add additional optional inputs," "add additional values to the output,"
  "change conditions for specific error types," and "add new variants to
  enum-like output values (for example, streaming event types)." Write that
  list down; it is the contract clients code against.
- Put each new version's breaking changes in a migration guide. `2026-10-21`,
  for example, removed `temperature`, `top_p` and `top_k` (sending them is a
  `400`) and renamed several admin fields (`roles` to `role_ids`,
  `workspace_id` to `scope.workspace_id`).
- Ship experiments on a **second axis**: `anthropic-beta: <feature-name>`.
  Names follow `feature-name-YYYY-MM-DD`, the date the beta was released:
  `context-management-2025-06-27`.
- Accept several betas comma-separated (`anthropic-beta: feature1,feature2`) or
  as repeated headers.
- **Reject unknown beta names** with a `400` that names the value: "Unexpected
  value(s) `invalid-beta-name` for the `anthropic-beta` header." A typo should
  fail loudly, not silently run without the feature.
- Say what a beta may do: change with notice, be removed, have different
  limits or prices, not be available everywhere.
- Why it is worth copying: one date pins the stable surface; one dated name
  per experiment lets a client adopt exactly the features it has tested. Two
  experiments never ride on one version bump.

### Take this: date-suffixed names for versioned *things*

- Apply the same trick to identifiers inside the payload: tool and strategy
  types carry their release date — `wait_20261101`, `clear_thinking_20251015`,
  `compact_20260112`. A new behaviour gets a new name, and the old one keeps
  working.

### Take this: responses as typed content blocks

- Return generated output as an array of blocks, each with a `type`, so one
  response can mix text, tool calls and reasoning without overloading a
  string field.
- Give every object a `type`: a message is `"type": "message"`, a model is
  `"type": "model"`, an error is `"type": "error"`.

### Take this: streaming as named, structured events

- Set `"stream": true` to receive server-sent events. Each event has an SSE
  name **and** a matching `type` in its data:

  ```text
  event: message_start
  data: {"type": "message_start", "message": {"id": "msg_...", "type": "message", "role": "assistant", "content": [], ...}}

  event: content_block_delta
  data: {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hello"}}
  ```

- Fix the flow: `message_start`; for each block a `content_block_start`, any
  number of `content_block_delta`, and a `content_block_stop`, each with the
  block's `index` in the final `content` array; one or more `message_delta`;
  a final `message_stop`.
- Type the deltas by what they carry: `text_delta` with `text`,
  `input_json_delta` with `partial_json` for tool arguments, and others.
- Send `ping` events to keep the connection alive.
- Report `usage` in `message_delta` **cumulatively**, so a client can stop
  reading at any point and know the total so far.
- Deliver mid-stream failures as an `error` event with the normal error body —
  `{"type": "error", "error": {"type": "overloaded_error", "message":
  "Overloaded"}}` — because the `200` has already been sent.
- Tell clients to "handle unknown event types gracefully." New event types are
  a non-breaking change under the versioning policy.

### Errors

- One envelope:

  ```json
  {
    "type": "error",
    "error": {
      "type": "rate_limit_error",
      "message": "You have reached your API usage limits: ...",
      "details": { "error_code": "enforced_spend_limit_reached" }
    },
    "request_id": "req_018EeWyXxfu5pfWkrYcMdjWG"
  }
  ```

- `error.type` is a short enum mapped to status:

  | Status | `error.type` |
  |---|---|
  | `400` | `invalid_request_error` |
  | `401` | `authentication_error` |
  | `402` | `billing_error` |
  | `403` | `permission_error` |
  | `404` | `not_found_error` |
  | `409` | `conflict_error` |
  | `413` | `request_too_large` |
  | `429` | `rate_limit_error` |
  | `500` | `api_error` |
  | `504` | `timeout_error` |
  | `529` | `overloaded_error` |

- **Add a code when one type covers several causes.** A rate limit, a spend cap
  and a ramp limit are all `429 rate_limit_error`; `error.details.error_code`
  (`enforced_spend_limit_reached`, `ramp_limit_exceeded`) tells them apart.
  Tell clients the set of codes can grow and to fall back to `type`.
- Return `request-id` on **every** response, and the same value as
  `request_id` in error bodies, with a type prefix: `req_...`.
- Tell clients whether to retry, in a header: `x-should-retry: true|false`.
  Absent that, retry connection errors, timeouts, `408`, `409`, `429` and
  `>=500`, honouring `retry-after`.
- Publish request size limits per endpoint (Messages 128 MB, Batches 256 MB,
  Files 500 MB) and fail with `413 request_too_large`.

### Rate limits

- Limit on the dimensions that cost you: requests per minute, input tokens per
  minute and output tokens per minute, per model class, enforced by token
  bucket so capacity refills continuously.
- **Do not count what is cheap.** Cached input tokens (`cache_read_input_tokens`)
  do not count toward the input-token limit, which rewards clients for the
  behaviour you want.
- Report each bucket in headers: `anthropic-ratelimit-requests-limit`,
  `-remaining`, `-reset`, and the same for `tokens`, `input-tokens`,
  `output-tokens`. Resets are **RFC 3339 timestamps**.
- Distinguish a monthly spend cap from a rate limit: the spend-cap `429` has
  **no** `retry-after`, because waiting a few seconds will not help.

### Lists and lifecycle

- Paginate with object IDs: `after_id`, `before_id`, `limit` (default 20).
  Return `data`, `first_id`, `last_id` and `has_more`.
- Give retiring things a lifecycle in the data, not just in a blog post: a model
  has `lifecycle` (`active`, `deprecated`, `retired`), `deprecated_at` and
  `retires_at`.

---

## Recognisable markers

1. A required `anthropic-version: YYYY-MM-DD` header.
2. `anthropic-beta: feature-name-YYYY-MM-DD`, comma-separated.
3. Named SSE events `message_start` … `content_block_delta` … `message_stop`.
4. `{"type": "error", "error": {"type": ...}, "request_id": "req_..."}`.
5. `529 overloaded_error`.

---

## Do not copy

- **A non-standard status code.** `529` is not registered in HTTP. Generic
  clients, proxies and dashboards treat it as an unknown 5xx at best. Use `503`
  with `Retry-After`, and keep `overloaded_error` as the type.
- **`400` for a spend limit you set yourself, `429` for one Anthropic set.** The
  same condition — "you are out of budget" — gets two statuses depending on
  who set the budget. Choose one, and tell them apart with the error code.
- **An error code that only some products send.** Managed Agents returns the
  spend-cap `429` without `error_code`, leaving `message` as the only signal,
  which clients are told not to match. Send codes from every surface or none.
- **`timeout_error` under several statuses.** It appears as `504` and as `500`.
  Bind each type to one status.
- **Two auth headers.** Examples use `x-api-key` in one place and
  `Authorization: Bearer` in another. Pick `Authorization`.
- **Placeholder values in reference examples.** The List Models example returns
  `"deprecated_at": "2019-12-27T18:11:19.117Z"` on an active model with
  `"max_tokens": 0`. Generated examples that contradict the schema teach
  clients the wrong thing; validate examples against the rules they document.

---

## Sources

Claude API documentation (platform.claude.com), read 2026-12-29:
[errors](https://platform.claude.com/docs/en/api/errors) ·
[versioning](https://platform.claude.com/docs/en/api/versioning) ·
[beta headers](https://platform.claude.com/docs/en/api/beta-headers) ·
[rate limits](https://platform.claude.com/docs/en/api/rate-limits) ·
[streaming](https://platform.claude.com/docs/en/build-with-claude/streaming) ·
[List Models](https://platform.claude.com/docs/en/api/models/list)

Not verified: the full list of content block and delta types (only `text_delta`
and `input_json_delta` are quoted here); idempotency support for create
endpoints (none of the pages read mentions an idempotency header); the
maximum `limit` on list endpoints other than Models (Models allows 1–1000);
and the authentication page itself, so whether `Authorization: Bearer` and
`x-api-key` are equivalent for every credential type.
