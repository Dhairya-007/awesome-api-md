# API.md — OpenAI style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an API whose results arrive incrementally and
> whose cost is measured in something other than requests.
>
> **Pick this style when** a single call does expensive, variable work whose
> partial output is useful before it finishes — generation, transcription,
> long analysis.
>
> **Pair it with** [the SSE file](../sse/API.md), which specifies the wire
> format this relies on. This file is about what to *put* in the stream.

## Identity in one line

`stream: true` turns one response into typed events, usage is reported in
tokens rather than calls, and models are pinned snapshots rather than a moving
target.

---

## Rules

### Make streaming an option on the same endpoint

- One parameter, `stream: true`, on the ordinary request. Not a separate
  `/stream` endpoint, not a different method.
- A client that does not want incremental delivery changes nothing. A client
  that does changes one field.
- The response becomes `text/event-stream` and the body arrives as SSE events.

### Two generations of event design, and the lesson between them

**The older chat-completions stream** sends a series of untyped `data:` chunks.
Each chunk looks like the non-streaming response with `delta` in place of
`message`:

```jsonc
{ "object": "chat.completion.chunk",
  "choices": [{ "delta": { "content": "Hel" }, "finish_reason": null }] }
```

The client reassembles by concatenating `choices[0].delta.content`, skipping
nulls. The first chunk carries `delta.role` with empty content; the last carries
`finish_reason: "stop"`.

**The newer Responses API** gives every event a `type`:

```
response.created
response.output_text.delta
response.output_text.done
response.completed
error
```

plus `response.incomplete` and `response.failed`.

**The lesson: name your events.** With untyped chunks every client re-derives
what a chunk means by inspecting which fields are populated — and gets it wrong
for chunks it has not seen. With typed events a client switches on `type` and
ignores what it does not know, which is also how you add an event later without
breaking anyone.

The guidance that comes with it: keep accumulated output **provisional until
the terminal event**. `response.output_text.done` finalises one text part;
`response.completed` finalises the response. A client that renders on the last
delta it happened to receive renders truncated output.

### Report cost in the unit you charge

- Usage is tokens, not calls: `prompt_tokens`, `completion_tokens`,
  `total_tokens`.
- In a stream it is **opt-in**, via `stream_options: {"include_usage": true}`,
  and arrives as **an extra final chunk** whose `choices` is empty and whose
  `usage` covers the whole request. Earlier chunks carry `usage: null`.
- Rate limits are published in both dimensions:

  ```http
  x-ratelimit-limit-requests
  x-ratelimit-limit-tokens
  x-ratelimit-remaining-requests
  x-ratelimit-remaining-tokens
  x-ratelimit-reset-requests
  x-ratelimit-reset-tokens
  ```

If one request can consume a thousand times more work than another, a request
count is not a budget. Same conclusion as
[Shopify's query cost](../shopify/API.md#rate-limits-count-requests-or-price-them),
reached from a different direction.

### Errors, including the hard case

The body:

```jsonc
{ "error": { "message": "…", "type": "rate_limit_error",
             "code": "rate_limit_exceeded", "param": null } }
```

`type` and `code` "can be missing or `null`", which is a weaker contract than
[Stripe's closed `type` enum](../stripe/API.md#errors).

Statuses: `401` invalid authentication, `403` region not supported, `429`
(`rate_limit_exceeded`, `slow_down`, `credit_balance_exhausted`), `500`, and
`503` (`server_is_overloaded`).

**Two retry signals worth copying:**

- **`x-should-retry: false`** — an explicit instruction not to retry. A client
  should not have to infer retryability from a status code, and some `5xx`
  genuinely are not worth retrying.
- **`Retry-After-Ms` before `Retry-After`** — millisecond precision where it
  matters, falling back to the second-granularity standard header.

**And the structural problem streaming creates:** once you have sent `200` and
the first event, the status line is spent. An error after that point can only be
delivered **in-band**, as an `error` event in the stream. Any API that streams
must design this; it cannot be discovered later. A client must therefore treat a
`200` as "the request started", not "the request succeeded".

### Pin the model, not the behaviour

- "Use pinned model versions", because "model prompting behavior between
  snapshots is subject to change."
- A floating alias means your output changes under you with no deploy on your
  side. The same argument as API versioning, applied to the thing actually
  producing the output.
- Generalise it: **if your service's behaviour depends on a component you
  upgrade, let callers pin that component and publish when you move the
  default.**

### Shape

- `Authorization: Bearer <key>`.
- `OpenAI-Organization` and `OpenAI-Project` headers select which account a key
  acts under — useful when one credential spans several billing scopes.
- `x-request-id` on responses, `openai-processing-ms` for server-side latency,
  `openai-version` for the API's own date.
- Bodies are `snake_case`; headers lowercase and hyphenated.
- `X-Client-Request-Id` is a tracing id, **not** an idempotency key.

---

## Recognisable markers

1. `stream: true` on the same endpoint rather than a separate one.
2. Typed events (`response.output_text.delta`) over untyped chunks.
3. Token-denominated rate-limit headers in two dimensions.
4. `x-should-retry` and `Retry-After-Ms`.
5. Dated model snapshots you are told to pin.

---

## Do not copy

- **Untyped `delta` chunks.** The older chat-completions stream makes every
  client infer meaning from which fields are set. The Responses API is the
  correction; start where it ended up.
- **`type` and `code` that may both be null.** An error whose machine-readable
  fields are optional forces clients back to string-matching `message`.
- **Two retry headers.** `Retry-After-Ms` and `Retry-After` carrying the same
  instruction at different precision is the
  [same duplication Discord has](../discord/API.md#do-not-copy). Pick one.
- **Idempotency by omission.** A long, expensive, non-idempotent generation
  call is exactly where a client retry after a timeout costs real money, and a
  tracing id is not an idempotency key.
- **Leaving usage opt-in.** `include_usage` defaults off, so the default
  streaming client cannot account for what it spent.

---

## Sources

OpenAI documentation, read 2026-12-25. The `platform.openai.com/docs/*` URLs
now redirect to `developers.openai.com`:
[streaming responses](https://developers.openai.com/api/docs/guides/streaming-responses) ·
[error codes](https://developers.openai.com/api/docs/guides/error-codes) ·
[API reference overview](https://developers.openai.com/api/reference/overview) ·
[openai-python README](https://github.com/openai/openai-python/blob/main/README.md)

Quoted above: the Responses API event names, the provisional-until-completed
guidance, the error body fields and the statement that `type` and `code` may be
missing or null, the status codes and error codes, `x-should-retry`,
`Retry-After-Ms`, the full rate-limit header list, the authentication and
organisation headers, and the instruction to pin model versions.

**Weaker provenance, flagged rather than dropped:** the chat-completions `delta`
format and `stream_options.include_usage` behaviour come from an **archived
2022 cookbook page** that carries its own warning that it "may use outdated
models or APIs". The chunk shape and the final usage chunk are described as that
page describes them.

**Explicitly not verified.** The widely known `data: [DONE]` terminator does not
appear on any page read, so it is not asserted here. Neither
`Content-Type: text/event-stream` nor the SSE `event:` line is quoted in
OpenAI's own documentation — for the wire format, [the SSE
file](../sse/API.md) cites the standard instead. Dated model snapshots
(`gpt-4o-2024-08-06`) are not defined on any page read; the docs say to pin
versions without showing the format. No `Idempotency-Key` header was found,
which is absence of evidence rather than evidence of absence.
