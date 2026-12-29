# API.md — Google Gemini API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Gemini API
> (`generativelanguage.googleapis.com`).
>
> **Pick this style when** you serve a model or another expensive generator
> behind a Google-flavoured resource API: named resources, colon custom
> methods, a stable and a beta track living side by side in the URL, and
> safety outcomes that are part of a successful response rather than errors.
>
> **Do not pick it when** you want the general Google conventions on their own.
> Those are in [google-aip](../google-aip/API.md); this file is about what
> Gemini adds on top, and about where it departs from them.

## Identity in one line

`models/{model}:generateContent` on a `v1` or `v1beta` path, an
`x-goog-api-key` header, generation outcomes (`finishReason`, `blockReason`)
reported inside a `200`, and everything slow pushed into named resources:
`files/…` that expire, `batches/…` that run as long-running operations.

---

## Rules

### Take this: the stability track is in the path

- Serve two tracks under one host: `/v1/…` is stable, `/v1beta/…` carries early
  features. Same resources, same shapes, different promises.
- Say what each promises. `v1`: "Features in the stable version are fully
  supported over the lifetime of the major version"; breaking changes create a
  new major version and the old one is deprecated "after a reasonable period";
  non-breaking changes can arrive without a bump. `v1beta`: features "may
  change based on feedback".
- List what exists only on the beta track (for Gemini: the Live API, explicit
  context caching, the Agents API, audio output) and say that "models that
  depend on `v1beta`-only features may not be available on `v1`".
- Let SDKs choose a default track explicitly and let the caller override it in
  code or with an environment variable (`GOOGLE_GENAI_API_VERSION`); code wins
  over the environment.

### Resource names and custom methods

- Name every resource by a collection-prefixed path that the client passes back
  verbatim: `models/gemini-1.5-flash-001`, `files/123-456`, `batches/123456789`.
- Put the model **version in the model name**: `models/{base_model_id}-{version}`.
  Expose `baseModelId` and `version` as separate fields too.
- Express non-CRUD verbs as colon custom methods on the resource:

  ```text
  POST /v1beta/models/{model}:generateContent
  POST /v1beta/models/{model}:streamGenerateContent
  POST /v1beta/models/{model}:countTokens
  POST /v1beta/models/{model}:embedContent
  POST /v1beta/models/{model}:batchGenerateContent
  POST /v1beta/batches/{batch}:cancel
  ```

- Describe each model as data a client can plan against: `inputTokenLimit`,
  `outputTokenLimit`, `supportedGenerationMethods`, default `temperature`,
  `topP`, `topK`, `maxTemperature`, and `thinking`.
- Report lifecycle in every generation response: `modelVersion`, `responseId`,
  and `modelStatus` with `modelStage` and `retirementTime`.

### Requests and responses

- A request is a list of turns: `contents[]`, each with a `role` (`user` or
  `model`) and `parts[]` (`{"text": …}`, inline data, file data, a function
  call). Keep `systemInstruction`, `tools`, `toolConfig`, `safetySettings` and
  `generationConfig` as siblings, not mixed into `contents`.
- Return `candidates[]`, each with `content`, `finishReason`, `safetyRatings`,
  `citationMetadata` and `index`; plus `promptFeedback` and `usageMetadata`:

  ```json
  "usageMetadata": {
    "promptTokenCount": 8,
    "candidatesTokenCount": 96,
    "thoughtsTokenCount": 412,
    "totalTokenCount": 516
  }
  ```

- Count reasoning separately (`thoughtsTokenCount`), and cached and tool-prompt
  tokens separately (`cachedContentTokenCount`, `toolUsePromptTokenCount`),
  with per-modality breakdowns. A bill should be reconstructible from usage.
- Stream by returning the **same response type** in chunks: each chunk of
  `streamGenerateContent` is a `GenerateContentResponse`, sent as one SSE
  `data:` event when the caller asks for `alt=sse`.
- When output hits a per-request ceiling, say so and make it resumable:
  `finishReason: "CONTINUATION"` plus a `continuationToken` the client sends
  back with identical `contents`.

### Take this: a block is an outcome, not an error

- Return `200` when the request was valid and the model declined or stopped.
  Put the reason in data: `promptFeedback.blockReason` for the prompt
  (`SAFETY`, `OTHER`, `BLOCKLIST`, `PROHIBITED_CONTENT`, `IMAGE_SAFETY`) and
  `candidates[].finishReason` for the output (`STOP`, `MAX_TOKENS`, `SAFETY`,
  `RECITATION`, `MALFORMED_FUNCTION_CALL`, `TOO_MANY_TOOL_CALLS`, …).
- Tell clients what to do with each: for `RECITATION`, "make the prompt or
  context as unique as possible".
- Mark enums as open. The `finishReason` list has grown to more than twenty
  values; a client that switches exhaustively will break.

### Errors

- One envelope with a `snake_case` code for programs and a message for people:

  ```json
  {
    "error": {
      "code": "invalid_request",
      "message": "The value 'invalid_tool_type_xyz' is not supported for 'type' at 'tools[0]'. Supported values: ..."
    }
  }
  ```

- Several codes may share a status; the code is what a client branches on:

  | Status | `error.code` | Retry? |
  |---|---|---|
  | `400` | `invalid_request`, `failed_precondition`, `parameter_unknown` | No — fix the input |
  | `401` | `authentication` | No |
  | `402` | `payment_required` | No, "until credits are added" |
  | `403` | `permission_denied` | No |
  | `404` | `not_found`, `model_not_found` | No |
  | `409` | `already_exists`, `aborted` | `aborted`: at a higher level |
  | `429` | `rate_limit_exceeded`, `too_many_requests` | Yes, exponential backoff |
  | `429` | `quota_exceeded` | After the daily reset |
  | `500` | `api_error` | Yes |
  | `501` | `unimplemented` | No |
  | `503` | `service_unavailable` | Yes, backoff |
  | `504` | `deadline_exceeded` | Raise the client deadline |

- **Reject unknown parameters** (`parameter_unknown`) instead of ignoring them.
- For a status with no specific code, fall back to "the `snake_case` version of
  the HTTP status", so the field is never empty.
- Split a per-minute limit from a daily quota (`rate_limit_exceeded` versus
  `quota_exceeded`): one is fixed by waiting seconds, the other by waiting for
  the reset or asking for more.

### Authentication

- Send the API key in a header: `x-goog-api-key: $GEMINI_API_KEY`.
- Let keys be restricted by origin and to one API ("Restrict to Gemini API
  only"), and reject unrestricted standard keys.
- Tell integrators in plain words: "Never expose keys client-side in
  production"; run calls through a backend proxy.

### Rate limits

- Limit on requests per minute, input tokens per minute and requests per day,
  **per project, not per key**, so minting keys does not multiply capacity.
- Tie limits to a billing tier that upgrades automatically.
- State when daily quotas reset: "midnight Pacific time".
- Evaluate spend-based limits on a rolling window (Gemini's is ten minutes) and
  answer `429` when it is exceeded.

### Files: upload once, reference by name, expire

- Upload large inputs separately and reference them, instead of inlining.
  Gemini's threshold is a total request size over 100 MB (50 MB for PDFs).
- Use a two-step resumable upload. Start at `/upload/v1beta/files` with
  `X-Goog-Upload-Protocol: resumable`, `X-Goog-Upload-Command: start`,
  `X-Goog-Upload-Header-Content-Length` and
  `X-Goog-Upload-Header-Content-Type`; read the session URL from
  `x-goog-upload-url`; send bytes with `X-Goog-Upload-Offset: 0` and
  `X-Goog-Upload-Command: upload, finalize`.
- Give a file a processing `state` (`PROCESSING`, `ACTIVE`, `FAILED`) and do not
  accept it for inference until it is `ACTIVE`.
- Expire uploads on a stated clock ("Files are stored for 48 hours") and expose
  `expirationTime`. Publish quotas: 2 GB per file, 20 GB per project.

### Batch as a long-running operation

- Offer an asynchronous twin of the synchronous call at a discount: Gemini's
  batch costs "50% of the standard cost" with a "target turnaround time" of
  24 hours.
- Accept small jobs inline (under 20 MB) and large ones as a JSONL file of
  `{"key": "request-1", "request": {…}}` lines. The caller's `key` ties each
  result back to its request; never rely on line order.
- Return a resource name (`batches/123456789`) and model it as an operation:
  `done` is `false` until it finishes, then exactly one of `error`
  (`code`, `message`, `details`) or `response` is set.
- Give the job an explicit terminal state for "took too long": a job "running
  or pending for more than 48 hours" becomes `JOB_STATE_EXPIRED`.
- Page every list with `pageSize`, `pageToken` and `nextPageToken`.

---

## Recognisable markers

1. Colon custom methods on named resources: `models/{model}:generateContent`.
2. `v1` and `v1beta` as parallel tracks in the URL.
3. `x-goog-api-key` header.
4. Safety and stop reasons (`blockReason`, `finishReason`) inside a `200`.
5. Expiring `files/…` and `batches/…` operations with `done`, `error`, `response`.

---

## Do not copy

- **Two error vocabularies.** The errors page returns `snake_case` codes
  (`rate_limit_exceeded`); the rate-limit and troubleshooting pages still speak
  of `429 RESOURCE_EXHAUSTED` and `403 PERMISSION_DENIED`, and operations carry
  an integer `code`. Pick one vocabulary and use it on every surface.
- **Mixed casing in one request.** The `generateContent` reference is camelCase
  (`systemInstruction`, `generationConfig`); its own curl examples send
  `system_instruction` and `inline_data`; the newer Interactions API is
  `snake_case` throughout. One API, one case.
- **Silently ignoring parameters.** On newer models, in-range `temperature`,
  `top_p` and `top_k` are "silently ignored" with a `200`, while the
  Interactions API returns `400` for `top_k`. A dropped parameter should fail
  loudly, as `parameter_unknown` already does.
- **API keys in the query string.** The streaming examples append
  `?alt=sse&key=...`. URLs end up in logs and browser history; use the header.
- **Status codes borrowed for other meanings.** `416` (Range Not Satisfiable in
  HTTP) for `out_of_range`, and the non-standard `499` for `cancelled`. Use
  `400` with a code.
- **A list whose items are not what the path says.** `GET /v1beta/batches`
  returns an `operations` array, the states are `JOB_STATE_*`, and the batch
  guide reads the state from `.metadata.state` in one example and `.state` in
  another. Name the collection after the resource and keep one path to state.

---

## Sources

Gemini API documentation (now served from aistudio.google.com), read
2026-12-29:
[API reference overview](https://aistudio.google.com/api-reference) ·
[API versions](https://aistudio.google.com/api-reference/api-versions) ·
[API errors](https://aistudio.google.com/docs/api-errors) ·
[troubleshooting](https://aistudio.google.com/docs/troubleshooting) ·
[generateContent](https://aistudio.google.com/api-reference/generate-content/generate-content) ·
[streamGenerateContent](https://aistudio.google.com/api-reference/generate-content/stream-generate-content) ·
[Interactions API](https://aistudio.google.com/api-reference/interactions-api) ·
[Models](https://aistudio.google.com/api-reference/models) ·
[Batch API reference](https://aistudio.google.com/api-reference/batch-api) ·
[list batches](https://aistudio.google.com/api-reference/batch-api/list-batches) ·
[Batch API guide](https://aistudio.google.com/docs/batch-api) ·
[Files reference](https://aistudio.google.com/api-reference/files) ·
[Files guide](https://aistudio.google.com/docs/files) ·
[rate limits](https://aistudio.google.com/docs/rate-limits) ·
[API keys](https://aistudio.google.com/docs/api-key)

Not verified: whether the error body carries `status` or `details` beyond
`code` and `message`; whether any response sends `Retry-After` or rate-limit
headers (none of the pages documents one); default and maximum `pageSize` on
list methods; what `streamGenerateContent` returns without `alt=sse`; whether
`snake_case` request fields are formally accepted on `generateContent`;
`v1alpha`, which one endpoint (`/v1alpha/auth_tokens`) uses but the versions
page does not list; and model alias naming (`-latest`, preview, experimental),
which the versions page does not define. Nothing here was tested against the
live API.
