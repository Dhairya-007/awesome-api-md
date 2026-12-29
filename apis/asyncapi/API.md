# API.md — AsyncAPI 3

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will describe your event-driven interfaces — topics,
> queues, WebSocket channels, webhooks — as an AsyncAPI 3 document, the way
> OpenAPI describes request/response endpoints.
>
> **Pick this when** your API is messages rather than requests: something
> publishes to Kafka, MQTT, AMQP or a WebSocket and something else consumes
> it, and you want one machine-readable contract for channels, payloads,
> correlation and security that tools can validate and generate from.
>
> **Pair it with** the `standard-webhooks` or `cloudevents` file for the shape
> of the messages themselves. AsyncAPI describes where messages go and what
> they contain; it does not prescribe an envelope.

## Identity in one line

An `asyncapi: 3.1.0` document in which **channels** (addresses and the
messages they carry) are declared separately from **operations** (what *this*
application does with them: `send` or `receive`), with protocol details
pushed into per-protocol `bindings`.

---

## Rules

### Describe one application, from its own point of view

The single most important idea in the specification.

- An AsyncAPI document describes **one application**: "The AsyncAPI document
  SHOULD describe the operations an application performs."
- Every operation states its direction from that application's side:
  `action: send` or `action: receive`.

  ```yaml
  asyncapi: 3.1.0
  info:
    title: Account service
    version: 1.4.0
  channels:
    userSignedUp:
      address: user.signedup
      messages:
        userSignedUp:
          $ref: '#/components/messages/userSignedUp'
  operations:
    sendUserSignedUp:
      action: send
      channel:
        $ref: '#/channels/userSignedUp'
  ```

- **Do not derive the other side by flipping the verb.** The spec calls it "NOT
  RECOMMENDED to derive a receiver AsyncAPI document from a sender one or vice
  versa": the receiver may use a different channel, and names and
  descriptions stop making sense. Each application publishes its own document.
- Name operations for what the application does: `sendUserSignedUp`, not
  `onUserSignedUp`, in a sender's document.

### Channels: an ID, an address, and a closed set of messages

- The key under `channels` is an identifier, **not** the address. The address
  — "typically the 'topic name', 'routing key', 'event type', or 'path'" —
  goes in `address`. Renaming a topic then changes one value, not every
  `$ref`.
- `address` may be `null` or absent when it is only known at runtime; it MUST
  then be read as "unknown."
- Put variables in braces and declare each one: `address: users.{userId}` with
  a matching entry in `parameters`. `parameters` "MUST be present only when the
  address contains" expressions.
- Never put query strings or fragments in an address; "use bindings to define
  them."
- **Every message on a channel MUST match exactly one** of the channel's
  `messages`. Design the set so it is a discriminated union, not overlapping
  shapes.
- List the servers a channel is on with `servers: [{ $ref: '#/servers/...' }]`.

### Operations

- `action` and `channel` are required; `channel` MUST be a `$ref`, and a root
  operation MUST point into the root `channels`.
- `messages` narrows which of the channel's messages this operation handles; it
  MUST be a subset of them, and each processed message must match exactly one.
- Use `security` on the operation for per-operation requirements; server-level
  security "MUST also be satisfied."

### Request and reply

- Model request/reply on the requesting operation with `reply`: a `channel`
  and `messages` for the response, or an `address` computed at runtime:

  ```yaml
  reply:
    address:
      description: Consumer inbox
      location: $message.header#/replyTo
    channel:
      $ref: '#/channels/userSignUpReply'
  ```

- When `reply.address` is given, the reply channel's own `address` MUST be
  `null` or absent.

### Messages

- Separate application headers from payload: `headers` is a schema of key-value
  pairs and "MUST NOT define the protocol headers"; `payload` is the body.
- Declare a correlation ID for tracing with a **runtime expression**:

  ```yaml
  correlationId:
    description: Default Correlation ID
    location: $message.header#/correlationId
  ```

  Expressions are `$message.header#<JSON Pointer>` or
  `$message.payload#<JSON Pointer>`.
- Set `contentType` per message, or `defaultContentType` once at the root. Both
  MUST be a specific media type such as `application/json`.
- Give each message a machine-friendly `name` and a human `title`; add
  `examples`.

### Schemas in any format, labelled

- A payload or header schema is either an AsyncAPI Schema Object or a Multi
  Format Schema Object with `schemaFormat` and `schema`.
- Every implementation MUST support the AsyncAPI schema
  (`application/vnd.aai.asyncapi+json;version=3.1.0`) and JSON Schema draft-07
  (`application/schema+json;version=draft-07`). Avro, OpenAPI 3.0 schemas,
  RAML and Protocol Buffers are RECOMMENDED.
- Inline JSON-based schemas (Avro included) as objects; inline non-JSON schemas
  (Protobuf, XSD) as strings.

### Servers and bindings

- A server has a required `host` (port allowed) and `protocol`, plus
  `protocolVersion` and `pathname`. Variables in `{braces}` are declared under
  `variables`.
- Push anything protocol-specific into `bindings`, keyed by protocol name —
  `amqp: { is: queue, queue: { exclusive: true } }` on a channel — and keep the
  rest of the document protocol-neutral. A binding "MUST define
  protocol-specific information only."

### Reuse and versioning

- Put shared definitions in `components`; it is the only place where
  definitions MAY go unused. Everything else in the document "MUST be used by
  the implemented Application."
- Reuse with `$ref`. Compose with `traits`, which are merged with JSON Merge
  Patch in order, and "a property on a trait MUST NOT override the same
  property on the target object."
- `asyncapi` is `major.minor.patch`; tooling ignores the patch. Version your own
  API in `info.version`.
- Give the application a stable `id`, a URI — the spec recommends a URN that
  outlives the service.
- Extend with `x-` fields only.
- Name the file `asyncapi.yaml` or `asyncapi.json`.

---

## Recognisable markers

1. `asyncapi: 3.1.0` at the root.
2. `operations` with `action: send` / `action: receive` and a `$ref` channel.
3. `channels` keyed by ID, each with an `address`.
4. `$message.header#/...` runtime expressions in `correlationId` and `reply`.
5. Per-protocol `bindings` such as `kafka:` or `amqp:`.

---

## Do not copy

- **The v2 `publish` / `subscribe` model.** It described the operation from the
  *other* party's side and confused a generation of authors. v3 replaced it
  with `action: send` and `receive`; do not write new v2 documents.
- **Channel keys as addresses.** In v2 the key was the path. In v3 the key is an
  ID and the path is `address`. Mixing the two makes `$ref`s break on rename.
- **A server `url`.** v2's `url` is split into `host`, `pathname` and
  `protocol`. A URL with a scheme invites tools to guess the protocol.
- **Traits as overrides.** Merge Patch semantics suggest the trait wins; the
  spec says the target wins. Read the rule, and do not rely on traits to
  change a value you already set.
- **One document for producer and consumer.** Tempting, and explicitly not
  recommended. Generate code for each side from its own document.
- **Unbounded message sets.** A channel whose `messages` overlap breaks the
  "one, and only one" rule silently. Add a discriminating field and test
  examples against it.

---

## Sources

[AsyncAPI Specification 3.1.0](https://github.com/asyncapi/spec/blob/master/spec/asyncapi.md)
(source of the published reference at
[asyncapi.com](https://www.asyncapi.com/docs/reference/specification/v3.1.0)),
read in full 2026-12-29. Quotations above are from that document.

[Release v3.1.0](https://github.com/asyncapi/spec/releases/tag/v3.1.0),
2026-01-31, read 2026-12-29 (its listed feature is ROS 2 bindings).

[Migrating to v3](https://www.asyncapi.com/docs/migration/migrating-to-v3),
read 2026-12-29, for the v2-to-v3 changes in *Do not copy*.

Not verified: the contents of the separate bindings specifications (Kafka,
MQTT, AMQP and others live in their own repository and were not read); the
asyncapi.com rendering of 3.1.0 (the GitHub source was read instead); and
which tools fully implement Multi Format Schema Objects.
