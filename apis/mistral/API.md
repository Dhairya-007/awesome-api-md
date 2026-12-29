# API.md — Mistral AI style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Mistral AI's La
> Plateforme API.
>
> **Pick this style when** you serve a family of models (or any versioned
> engine) that you replace on a schedule, your clients already speak the
> OpenAI chat shape, and you want to be explicit about what happens to a
> request whose target is going away.
>
> **Do not pick it when** you want a single, consistent error format or
> cursor pagination; Mistral has neither. The `openai` file covers the shared
> chat shape; this one covers what Mistral does differently.

## Identity in one line

OpenAI-compatible chat with a few renamed knobs (`random_seed`,
`safe_prompt`, `tool_choice: "any"`), model IDs in `name-major-minor` form
behind `-latest` and `-major` aliases, a published retire-or-reroute policy,
and rate limits that degrade priority before they refuse.

---

## Rules

### Take this: versioned engine IDs with explicit alias semantics

The single best idea in this API.

- Name every servable engine `model-name-major-minor` — `mistral-medium-3-5` —
  and offer exactly three ways to address it:

  | Form | Points to |
  |---|---|
  | `name-latest` | The newest version across generations |
  | `name-major` | The newest minor within one major generation |
  | `name-major-minor` | One fixed version |

- Put the trade-off in the docs, in one sentence: "Using an alias may expose you
  to silent updates in model behavior and pricing." Pin in production, alias in
  prototypes.
- Move aliases only when the target reaches General Availability. Preview
  versions are addressable by fixed ID but never behind `-latest` or `-major`.
- Prefix experiments visibly: `labs-` models are not for production.

### Take this: a written lifecycle with notice periods

- Two states after release: **deprecated** ("Retirement announced. Still
  accessible until the retirement date.") and **retired** ("No longer served
  as itself").
- Publish notice periods by tier: 6 months for General Availability, 1 month
  for Labs, Public Preview and third-party models.
- Say exactly what a call to a retired ID does. Mistral either rejects it with
  `400 invalid_model` or routes it to the listed replacement, which answers
  and bills at its own price — and returns `403` if the caller's plan does not
  include the replacement.
- Why it is worth copying: "we will deprecate with notice" is common; stating
  the *behaviour after* the date, including the billing consequence, is rare
  and is what lets a client plan.

### Take this: rate limits that bend before they break

- Express limits per model as tokens per minute and requests per second, set by
  spend group (Mistral's groups are under $100, $100–$1,000, and $1,000+ over 30
  days).
- Above the advertised limit, **serve at lower priority** rather than refuse:
  "Requests above your limit are still served, but at a lower priority."
  Under load, shed the low-priority traffic first with `429`.
- Keep some limits hard and say which: "The platform always rejects requests
  over a fixed limit with a 429 error."
- Distinguish capacity from quota in the message — "Not enough capacity
  available for this request" can arrive as `429` or `503`.
- Return `x-ratelimit-*` headers on every response.

### Chat: keep the familiar shape, name the knobs plainly

- `POST /v1/chat/completions` with `model` and `messages`; responses carry `id`,
  `object: "chat.completion"`, `model`, `created` (Unix seconds), `choices` and
  `usage` (`prompt_tokens`, `completion_tokens`, `total_tokens`).
- Name parameters for what they do:
  - `random_seed` — "if set, different calls will generate deterministic
    results";
  - `safe_prompt` — "whether to inject a safety prompt before all
    conversations," default `false`;
  - `min_tokens` beside `max_tokens`;
  - `prediction` — an expected completion the server can use to answer faster;
  - `parallel_tool_calls`, default `true`.
- Let `tool_choice` be `auto`, `none`, `any`, `required` or a named function.
- Split the length stop reasons: `finish_reason` is `stop`, `length`,
  `model_length`, `tool_calls` or `error`. `model_length` (the model's context
  ran out) and `length` (your `max_tokens` ran out) need different fixes.
- `response_format` is `{"type": "text"}` by default, or `json_object`, or
  `json_schema`.

### Take this: a dedicated fill-in-the-middle endpoint

- Code completion is its own call, not a prompt convention:
  `POST /v1/fim/completions` with `prompt` (the code before the cursor) and
  `suffix` (the code after it), plus `min_tokens`, `max_tokens`, `stop`,
  `random_seed`, `temperature`, `top_p`, `stream`.
- A distinct endpoint with two named fields is easier to document, validate and
  bill than a magic token sequence inside `messages`.

### Batch jobs

- `POST /v1/batch/jobs` with a required `endpoint` (the route each item
  targets), and either `input_files` (`.jsonl`) or inline `requests`, each with
  a `body` and an optional `custom_id` for correlation.
- Bound the job: `timeout_hours`, 1 to 168, default 24.
- The job reports `status` — `QUEUED`, `RUNNING`, `SUCCESS`, `FAILED`,
  `TIMEOUT_EXCEEDED`, `CANCELLATION_REQUESTED`, `CANCELLED` — and counters:
  `total_requests`, `completed_requests`, `succeeded_requests`,
  `failed_requests`, plus `output_file`, `error_file` and an `errors` list of
  `{ message, count }`.
- `CANCELLATION_REQUESTED` is the state worth copying: cancellation is
  asynchronous, and the API admits it.

### Lists and errors

- Lists take `page` and `page_size` and return `{ "object": "list", "data":
  [...], "total": N }`. Sort with `order_by=created` or `order_by=-created`.
- Most errors:

  ```json
  {
    "object": "error",
    "message": "...",
    "type": "invalid_request_error",
    "param": null,
    "code": null
  }
  ```

- Validation failures are `422` with a `detail` list of `{ loc, msg, type }`, one
  entry per bad field.

---

## Recognisable markers

1. Model IDs like `mistral-medium-3-5` behind `-latest` and `-major` aliases.
2. `random_seed` and `safe_prompt` on chat requests.
3. `tool_choice: "any"` and `finish_reason: "model_length"`.
4. `POST /v1/fim/completions` with `prompt` and `suffix`.
5. Batch `status` in `SCREAMING_CASE`, including `CANCELLATION_REQUESTED`.

---

## Do not copy

- **Three error shapes.** `{ "object": "error", ... }` on most endpoints, a
  `detail` string on audio management, and a `detail` array on `422`. Pick one
  (RFC 9457 is in this repo) and put field errors in an extension member.
- **Silent rerouting of retired IDs.** Answering a pinned `name-major-minor`
  request with a different model at a different price breaks the point of
  pinning. Reject with a clear code; let the caller choose the replacement.
- **Advisory rate limits.** Mistral "doesn't make a promise to limit traffic at
  the advertised rate." A limit a client cannot plan against is a
  probability. Publish which limits are hard.
- **Page-number pagination with `total`.** It skips and duplicates on a changing
  list and costs a count. Use cursors.
- **Fields for deprecated APIs on new objects.** Batch jobs still accept and
  return `agent_id` "for the deprecated agents API." Remove a deprecated
  feature's fields behind a version instead of carrying them on every object.
- **Mixed timestamp formats.** `created` is Unix seconds on completions while
  batch jobs carry `created_at`. Pick one name and one format.

---

## Sources

Mistral AI documentation, read 2026-12-29:
[API reference index](https://docs.mistral.ai/api/) ·
[Chat completion](https://docs.mistral.ai/api/endpoint/chat) ·
[FIM completion](https://docs.mistral.ai/api/endpoint/fim) ·
[Batch](https://docs.mistral.ai/api/endpoint/batch) ·
[model lifecycle](https://docs.mistral.ai/inference/model-lifecycle) ·
[rate limits](https://docs.mistral.ai/inference/rate-limits) ·
[plans and limits](https://docs.mistral.ai/deployment/ai-studio/tier)

Not verified: the exact `x-ratelimit-*` header names (the rate-limits page
refers to them only by prefix); the authentication header and base URL (not
on the pages read); the format of `created_at` on batch jobs; idempotency
support; and the streaming event format. The `-major` alias form is described
on the lifecycle page but no concrete example ID was given there.
