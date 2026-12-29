# API.md — Model Context Protocol (MCP) style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will build MCP servers — tools, resources and prompts that a
> language-model client can discover and call — to the current revision of the
> specification, **2026-07-28**.
>
> **Pick this style when** the caller of your API is an AI agent rather than a
> programmer: you want a model to discover what you offer, read a schema for
> each operation, call it, and recover from its own mistakes without a human
> reading your docs.
>
> **Do not pick it when** your consumers are ordinary programs that will be
> written once against a fixed contract. A resource-oriented HTTP API, gRPC or
> GraphQL serves them better; MCP's descriptions, annotations and model-readable
> errors are overhead a compiler does not need.

## Identity in one line

JSON-RPC 2.0 with no session: every request carries its own protocol version
and capabilities in `_meta`, every result says its `resultType`, and a server
that needs input asks for it by returning `input_required` instead of calling
back.

---

## Rules

### Messages

- Every message is JSON-RPC 2.0, UTF-8. Methods are `area/verb` strings:
  `tools/list`, `tools/call`, `resources/read`, `prompts/get`,
  `server/discover`, `subscriptions/listen`.
- A request `id` is a string or an integer and **MUST NOT** be `null` — a
  tightening of base JSON-RPC. Never reuse an `id` that is still awaiting a
  response.
- Notifications carry no `id` and get no response.
- Every result **MUST** include `resultType`. Use `"complete"` for an ordinary
  result. Treat an absent `resultType` from an older server as `"complete"`,
  and treat any value you do not recognise as invalid.

### Statelessness

The defining decision of this revision. Earlier revisions had an `initialize`
handshake and an `Mcp-Session-Id`; 2026-07-28 removed both.

- Put the protocol metadata on **every** request, in `params._meta`:

  ```jsonc
  "_meta": {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",   // required
    "io.modelcontextprotocol/clientCapabilities": {},          // required
    "io.modelcontextprotocol/clientInfo": { "name": "ExampleClient", "version": "1.0.0" }
  }
  ```

- Reject a request missing a required field with `-32602` (Invalid params);
  over HTTP the status **MUST** be `400`.
- Never infer anything from earlier requests on the same connection or
  process. A stdio pipe is not a conversation.
- State that spans calls gets an **explicit handle** the client passes back as
  an ordinary argument: `create_basket` returns `{ "basket_id": "bsk_a1b2c3" }`
  and `add_item` takes `basket_id`. Keep handles opaque, re-check authorization
  against the handle on every call, state the expiry in the creating tool's
  `description`, and return a tool execution error naming an expired handle so
  the model can create a new one.
- Identify the server in each result's `_meta` under
  `io.modelcontextprotocol/serverInfo`. `clientInfo` and `serverInfo` are
  self-reported: use them for display and logs, never for security decisions.

### Versioning

- Versions are dates: `2026-07-28`, `2025-11-25`.
- There is no negotiation round trip. If you do not support the requested
  version, answer `UnsupportedProtocolVersion`, `-32022`, listing what you do:

  ```jsonc
  { "code": -32022, "message": "Unsupported protocol version",
    "data": { "supported": ["2026-07-28", "2025-11-25"], "requested": "1900-01-01" } }
  ```

- Implement `server/discover`. It is mandatory, and it is how a client learns
  your versions, capabilities and identity up front if it wants to.
- Advertise optional extensions in `capabilities.extensions`, keyed by a
  prefixed identifier such as `io.modelcontextprotocol/tasks`. If the other side
  lacks an extension, fall back to core behaviour or reject the request.

### Tools

- A tool has `name`, optional `title` and `description`, an `inputSchema`, and
  optionally `outputSchema`, `annotations` and `icons`.
- Names: 1–128 characters, case-sensitive, only `A-Z a-z 0-9 _ - .`, unique
  within the server (`getUser`, `DATA_EXPORT_v2`, `admin.tools.list`).
- `inputSchema` **MUST** be a JSON Schema object, never `null`. With no `$schema`
  it is JSON Schema 2020-12. For a tool with no parameters use
  `{ "type": "object", "additionalProperties": false }`.
- If you publish an `outputSchema`, every `structuredContent` you return **MUST**
  conform to it. Also return the same JSON serialized in a `text` content block
  for older clients.
- Return `tools/list` in a **deterministic order**, so clients and model prompt
  caches can reuse it.
- Do not dereference network `$ref`s in schemas by default. An opt-in fetch mode
  must allowlist hosts and refuse loopback and private addresses.

### Two kinds of error

- **Protocol errors** are JSON-RPC errors, for things the model cannot fix: an
  unknown tool, a request that fails the schema. An unknown tool is `-32602`.
- **Tool execution errors** are *successful* results with `isError: true` and a
  sentence the model can act on:

  ```jsonc
  { "resultType": "complete", "isError": true,
    "content": [{ "type": "text",
      "text": "Invalid departure date: must be in the future. Current date is 08/08/2025." }] }
  ```

- Put validation failures, API failures and business-rule refusals in the second
  kind. The spec's reason is the whole point of the style: the model can read
  the text, correct its arguments and retry.
- New error codes of your own go **outside** `-32768`…`-32000`. Do not emit
  anything in `-32020`…`-32099` the spec has not defined; `-32000`…`-32019` is
  legacy and closed to new codes.

### Asking for input: multi round-trip requests

- A server never sends its own JSON-RPC request. To ask for user input
  (`elicitation/create`), a model completion (`sampling/createMessage`) or roots
  (`roots/list`), return a result with `"resultType": "input_required"` and an
  `inputRequests` map of server-chosen keys to request objects.
- The client gathers the answers and **retries the original request** with a new
  `id`, adding `inputResponses` under the same keys.
- Carry anything you need across the retry in `requestState`, an opaque string.
  Treat it as attacker-controlled: if it affects authorization or business
  logic, protect it with an HMAC or AEAD, and bind it to the principal, a short
  expiry and the originating method.
- Only `tools/call`, `resources/read` and `prompts/get` may return
  `input_required`, and only for input kinds the client declared in its
  capabilities.

### Lists, caching and change notifications

- Paginate `tools/list`, `resources/list`, `resources/templates/list` and
  `prompts/list` with an opaque `cursor` in and `nextCursor` out. You choose the
  page size. A missing `nextCursor` ends the list; an **empty string is a valid
  cursor**. An invalid cursor is `-32602`.
- Put `ttlMs` (a freshness hint in milliseconds) and `cacheScope` (`"public"` or
  `"private"`) on list, read and discover results.
- Change notifications are opt-in through one long-lived `subscriptions/listen`
  request with a filter such as `{ "toolsListChanged": true,
  "resourceSubscriptions": ["file:///project/config.json"] }`. Send
  `notifications/subscriptions/acknowledged` first, then tag every notification
  on that stream with `io.modelcontextprotocol/subscriptionId`.

### Streamable HTTP

- One endpoint, one method: every client message is its own `POST` to it
  (for example `/mcp`).
- Clients send `Accept: application/json, text/event-stream`. Answer a request
  with either `application/json` or an SSE stream scoped to that request; answer
  an accepted notification with `202` and no body.
- Require these headers, mirrored from the body so gateways can route without
  parsing it: `MCP-Protocol-Version`, `Mcp-Method`, and `Mcp-Name` (the tool
  name or resource URI) on `tools/call`, `resources/read` and `prompts/get`. A
  header that disagrees with the body is `400` with `HeaderMismatch`, `-32020`.
- Status codes: `400` for missing `_meta`, an undeclared capability
  (`-32021`) or an unsupported version; `404` with `-32601` for a method you do
  not implement; `403` for a bad `Origin`.
- Validate `Origin` on every request against DNS rebinding, and bind local
  servers to `127.0.0.1`, not `0.0.0.0`.
- Closing the response stream **is** cancellation. Stop the work and send
  nothing more for that request. There is no `Last-Event-ID` resumption: a
  broken stream loses the request, and the client retries with a new `id`.
- Send `X-Accel-Buffering: no` on SSE responses so proxies do not buffer them.

---

## Recognisable markers

1. `io.modelcontextprotocol/protocolVersion` and `clientCapabilities` in the
   `_meta` of every request, and no `initialize`.
2. `"resultType": "input_required"` with `inputRequests`, answered by a retry
   carrying `inputResponses` and `requestState`.
3. `isError: true` inside a successful result, written for a model to read.
4. `tools/call` with `name` and `arguments`, against an `inputSchema` in JSON
   Schema 2020-12.
5. A single `POST /mcp` endpoint with `Mcp-Method` and `Mcp-Name` headers.

---

## Do not copy

- **Sessions and the `initialize` handshake.** They are how MCP worked through
  2025-11-25 and you will still find them in tutorials and SDKs. A new server
  should be stateless and use explicit handles.
- **Server-initiated requests on the SSE stream.** Allowed in 2025-03-26
  through 2025-11-25, removed now. Use `input_required`.
- **Roots, Sampling and Logging.** Still in the spec but Deprecated in this
  revision. Take directories as tool arguments, call your model provider
  directly, and log to `stderr` or OpenTelemetry.
- **The HTTP+SSE transport and Dynamic Client Registration.** Both Deprecated;
  use Streamable HTTP and Client ID Metadata Documents.
- **`-32002` for a missing resource.** That was the old code; it is `-32602` now.
  Accept `-32002` from old servers, never emit it.
- **Trusting `annotations`.** `readOnlyHint` and `idempotentHint` can help a
  client decide whether retrying a lost `tools/call` is safe, but clients
  **MUST** treat annotations as untrusted unless the server is trusted. Do not
  let a hint stand in for a confirmation prompt.

---

## Sources

Model Context Protocol specification, revision 2026-07-28 (the target of
`/specification/latest` on 2026-12-29), read 2026-12-29:
[changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) ·
[base protocol](https://modelcontextprotocol.io/specification/2026-07-28/basic) ·
[versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning) ·
[multi round-trip requests](https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/mrtr) ·
[subscriptions](https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/subscriptions) ·
[Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http) ·
[tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) ·
[pagination](https://modelcontextprotocol.io/specification/2026-07-28/server/utilities/pagination)

Not verified: the `server/discover` result shape beyond its `capabilities`
example (its own page was not read); the full `ToolAnnotations` field list and
`CacheableResult` definitions in the schema (not fetched — only `readOnlyHint`
and `idempotentHint` are named above, because the tools page names them); the
stdio binding and the authorization pages; and the behaviour of any shipping
SDK against this revision. Nothing here was tested against a live server.
