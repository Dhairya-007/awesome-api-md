# API.md — Agent2Agent (A2A) protocol style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will expose an agent as an A2A server — a published Agent
> Card, tasks with a fixed lifecycle, and the same operations over JSON-RPC,
> gRPC and HTTP+JSON — to A2A specification **1.0.0**.
>
> **Pick this style when** the thing on the other end of your API is another
> agent: work that may take minutes or days, may stop to ask for input or
> credentials, and must be discoverable by a client that has never seen your
> service before.
>
> **Do not pick it when** you are giving a model tools to call (that is MCP's
> job — see `apis/mcp`), or when the operation is a quick, synchronous CRUD
> call. A2A's task machinery is overhead for work that finishes in one response.

## Identity in one line

An Agent Card at a well-known URL, one abstract operation set bound three ways,
and every unit of work a `Task` that moves through `TASK_STATE_*` values until
it reaches a terminal one.

---

## Rules

### One model, three bindings

- Define the data model once, in Protocol Buffers. The spec makes
  `spec/a2a.proto` the single normative source and requires SDKs and schemas to
  be generated from it, not hand-edited.
- Expose the same operations on any of the three standard bindings, and keep the
  names aligned:

  | Operation | JSON-RPC / gRPC method | HTTP+JSON |
  |---|---|---|
  | Send message | `SendMessage` | `POST /message:send` |
  | Stream a message | `SendStreamingMessage` | `POST /message:stream` |
  | Get task | `GetTask` | `GET /tasks/{id}` |
  | List tasks | `ListTasks` | `GET /tasks` |
  | Cancel task | `CancelTask` | `POST /tasks/{id}:cancel` |
  | Resubscribe | `SubscribeToTask` | `POST /tasks/{id}:subscribe` |
  | Webhook config | `CreateTaskPushNotificationConfig` … | `/tasks/{id}/pushNotificationConfigs` |
  | Extended card | `GetExtendedAgentCard` | `GET /extendedAgentCard` |

- On HTTP, actions that are not CRUD are a `POST` to the resource with a colon
  suffix: `:send`, `:stream`, `:cancel`, `:subscribe`.
- JSON field names and query parameters are the camelCase ProtoJSON forms:
  `contextId`, `pageSize`, `historyLength`. Enums are their full string names:
  `?status=TASK_STATE_WORKING`.
- On HTTP, send `Content-Type: application/a2a+json`.

### Discovery: the Agent Card

- Serve an Agent Card at `/.well-known/agent-card.json`. It is mandatory.
- Required fields: `name`, `description`, `version`, `supportedInterfaces`,
  `capabilities`, `defaultInputModes`, `defaultOutputModes`, `skills`.
- `supportedInterfaces` is an **ordered** list of `{ url, protocolBinding,
  protocolVersion, tenant? }`, preferred first. `protocolBinding` is `JSONRPC`,
  `GRPC` or `HTTP+JSON`. Clients pick the first entry they support.
- Each skill has `id`, `name`, `description` and `tags`, and may override the
  card's input and output media types with `inputModes` and `outputModes`.
- Declare optional features in `capabilities` — `streaming`,
  `pushNotifications`, `extendedAgentCard`, `extensions` — and refuse what you
  did not declare: `UnsupportedOperationError` for streaming,
  `PushNotificationNotSupportedError` for webhooks.
- Cache the card: `Cache-Control` with a `max-age`, and an `ETag` derived from
  `version` or a hash of the card. Clients revalidate with `If-None-Match`.
- Sign the card with JWS (`signatures`) if clients need to know it was not
  tampered with.

### Messages and parts

- A `Message` has a creator-generated `messageId`, a `role` of `ROLE_USER` or
  `ROLE_AGENT`, and `parts`.
- A `Part` holds **exactly one** of `text`, `raw` (base64 bytes), `url` or
  `data` (any JSON value), plus optional `mediaType`, `filename` and
  `metadata`. The member present *is* the type — there is no `kind` field:

  ```jsonc
  { "text": "Find restaurants near me" }
  { "url": "https://files.example.com/menu.pdf", "mediaType": "application/pdf" }
  ```

- A reply to `SendMessage` is **either** a `Task` (for tracked work) or a
  direct `Message` (for a simple answer). Return immediately either way; work on
  a task continues in the background.

### Tasks

- Tasks are always server-created. Generate a unique `id`; reject a client
  `taskId` that does not exist with `TaskNotFoundError`.
- Group related tasks and messages with `contextId`. If you mint one, return
  it. If you cannot accept a client's `contextId`, reject the request — do not
  quietly mint a different one.
- States: `TASK_STATE_SUBMITTED`, `TASK_STATE_WORKING`, the two **interrupted**
  states `TASK_STATE_INPUT_REQUIRED` and `TASK_STATE_AUTH_REQUIRED`, and the
  four **terminal** states `TASK_STATE_COMPLETED`, `TASK_STATE_FAILED`,
  `TASK_STATE_CANCELED`, `TASK_STATE_REJECTED`.
- A terminal task accepts nothing more: a new message or a subscription to it is
  `UnsupportedOperationError`; cancelling it is `TaskNotCancelableError`.
- `CancelTask` is idempotent. `SendMessage` may be: dedupe on `messageId`.
- `historyLength` bounds how many recent messages come back; `0` means none.

### Listing

- `ListTasks` takes `pageSize` (default 50, range 1–100) and `pageToken`, and
  returns `tasks`, `nextPageToken`, `pageSize` and `totalSize`.
- `nextPageToken` is **always present**; on the last page it is `""`.
- Sort by status timestamp, newest first. Return only tasks the caller is
  allowed to see.
- Omit `artifacts` entirely unless `includeArtifacts=true` — not an empty array,
  not `null`.

### Streaming and push

- A stream either carries exactly one `Message` and closes, or starts with the
  `Task` and then carries status and artifact update events until the task is
  terminal, then closes. HTTP+JSON streams are Server-Sent Events.
- `SubscribeToTask` **MUST** send the current `Task` first, so nothing is lost
  between a `GetTask` and the subscription.
- Push notifications `POST` one `StreamResponse` — exactly one of `task`,
  `message`, `statusUpdate`, `artifactUpdate` — to the client's configured
  `url`, with an `Authorization` header built from `authentication.scheme` and
  `credentials`.
- Deliver at least once; time out webhook calls (10–30 s recommended). The
  receiver acknowledges with any `2xx`, checks the task ID, and processes
  idempotently, because duplicates happen.

### Versioning

- Clients send `A2A-Version: 1.0` (`Major.Minor`, never a patch) on every
  request, or as an `A2A-Version` query parameter.
- Process each request under the version it asked for. An unsupported one is
  `VersionNotSupportedError`. An empty header means `0.3`.
- Opt into extensions per request with `A2A-Extensions`, a comma-separated list
  of extension URIs.

### Errors

- One error model mapped three ways, always carrying a code, a message and an
  optional `details`/`data` array of `@type`d objects:

  | Error | JSON-RPC | gRPC | HTTP |
  |---|---|---|---|
  | `TaskNotFoundError` | `-32001` | `NOT_FOUND` | `404` |
  | `TaskNotCancelableError` | `-32002` | `FAILED_PRECONDITION` | `400` |
  | `PushNotificationNotSupportedError` | `-32003` | `FAILED_PRECONDITION` | `400` |
  | `UnsupportedOperationError` | `-32004` | `FAILED_PRECONDITION` | `400` |
  | `ContentTypeNotSupportedError` | `-32005` | `INVALID_ARGUMENT` | `400` |
  | `InvalidAgentResponseError` | `-32006` | `INTERNAL` | `500` |
  | `ExtendedAgentCardNotConfiguredError` | `-32007` | `FAILED_PRECONDITION` | `400` |
  | `ExtensionSupportRequiredError` | `-32008` | `FAILED_PRECONDITION` | `400` |
  | `VersionNotSupportedError` | `-32009` | `FAILED_PRECONDITION` | `400` |

- Because several errors share `400`, the HTTP binding **MUST** add a
  `google.rpc.ErrorInfo` detail whose `reason` names the error and whose
  `domain` is `a2a-protocol.org`:

  ```jsonc
  // 404, Content-Type: application/a2a+json
  { "error": { "code": 404, "status": "NOT_FOUND",
      "message": "The specified task ID does not exist or is not accessible",
      "details": [{ "@type": "type.googleapis.com/google.rpc.ErrorInfo",
                    "reason": "TASK_NOT_FOUND", "domain": "a2a-protocol.org",
                    "metadata": { "taskId": "task-123" } }] } }
  ```

- Attach `google.rpc.BadRequest` with `fieldViolations` to validation errors.
- Do not distinguish "does not exist" from "not yours": both are not found.

---

## Recognisable markers

1. `/.well-known/agent-card.json` with `skills` and an ordered
   `supportedInterfaces`.
2. `TASK_STATE_*` enums, including `INPUT_REQUIRED` and `AUTH_REQUIRED` as
   interrupted, non-terminal states.
3. `POST /message:send` and `POST /tasks/{id}:cancel` alongside `SendMessage`
   and `CancelTask`.
4. Parts discriminated by which member is present: `text`, `raw`, `url`, `data`.
5. `A2A-Version: 1.0` on every request, and `ErrorInfo` with domain
   `a2a-protocol.org` in every error.

---

## Do not copy

- **The `kind` discriminator.** Version 0.3 wrote `{ "kind": "text", "text":
  "..." }` and nested files under `file.fileWithBytes`. 1.0 removed it; you will
  still meet it in older samples and SDKs.
- **"Empty header means 0.3."** A compatibility rule for clients that predate
  the header. Always send the version; do not make absence meaningful in a
  protocol of your own.
- **`totalSize` on every page.** `ListTasks` requires a total count, which means
  counting the filtered set on every request. If you design your own list
  operation, make the count optional.
- **A2A codes in the server-error range.** `-32001`…`-32009` sit in JSON-RPC's
  implementation-defined range, where another protocol (MCP among them) assigns
  different meanings to the same numbers. Do not let a gateway route on the
  bare code; read `ErrorInfo.reason`.
- **`ROLE_UNSPECIFIED`, `TASK_STATE_UNSPECIFIED`.** Proto3 zero values that
  exist because protobuf enums need one. Never send them.

---

## Sources

[A2A Protocol Specification](https://a2a-protocol.org/latest/specification/),
"Latest Released Version 1.0.0", read 2026-12-29 — sections 1.4 (normative
content), 3.1–3.6 (operations, service parameters, errors, multi-turn,
versioning), 4.1–4.4 (data model, push notifications, Agent Card), 5.3–5.4
(method and error mappings), 8 (discovery and caching), 9.5 (JSON-RPC errors),
11 (HTTP+JSON binding), and the v0.3 to v1.0 migration appendix on the same
page.

Not verified: the gRPC binding (section 10) beyond the mapping table; the
Agent Card signing canonicalization rules (8.4); the exact SSE event framing in
11.7; the security considerations (13); and `spec/a2a.proto` itself, which was
not fetched. The spec's own service-parameter examples show `A2A-Version: 0.3`
while declaring 1.0.0 current; `1.0` above follows section 3.6. Nothing was
tested against a live agent.
