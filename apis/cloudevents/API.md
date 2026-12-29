# API.md — CloudEvents

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will describe every event your system emits — webhook,
> queue message, stream record — with the CNCF's vendor-neutral envelope
> instead of a payload shape invented per event.
>
> **Pick this style when** events cross a boundary you do not own: they go
> through brokers, routers or serverless platforms, or several teams consume
> them. Middleware can route and filter on CloudEvents attributes without
> understanding your payload.
>
> **Do not pick it when** the only consumer is one webhook endpoint you also
> write, and signature verification matters more than routing. Standard
> Webhooks (`apis/standard-webhooks`) covers signing; CloudEvents does not.
>
> **Pair it with** any request/response style in this repo. This replaces the
> envelope of your events, not your API.

## Identity in one line

Four required attributes — `specversion`, `id`, `source`, `type` — around an
opaque `data`, carried either as `ce-*` headers or as one
`application/cloudevents+json` document.

---

## Rules

### The context attributes

Every event MUST carry the four required attributes, MAY carry the optional
ones, and MAY carry extensions. Each attribute appears at most once.

| Attribute | Required | Type | Rule |
|---|---|---|---|
| `specversion` | yes | String | `"1.0"` for this version. Major.minor only; patch releases do not change it |
| `id` | yes | String | Non-empty. `source` + `id` MUST be unique per distinct event |
| `source` | yes | URI-reference | Non-empty; absolute URI RECOMMENDED. The context in which it happened |
| `type` | yes | String | SHOULD be prefixed with a reverse-DNS name: `com.example.object.deleted.v2` |
| `datacontenttype` | no | String (RFC 2046) | Media type of `data`. Absent in JSON means `application/json` |
| `dataschema` | no | URI | Schema `data` adheres to; a new URI for each incompatible change |
| `subject` | no | String | What the event is about, within `source` — so middleware can filter without parsing `data` |
| `time` | no | Timestamp | RFC 3339, uppercase `T` and `Z` |

- **Deduplicate on `source` + `id`.** A producer MAY resend a duplicate with
  the same `id`; consumers MAY treat identical `source` + `id` as duplicates.
  So retries keep the `id`, and new events never reuse one.
- **Version event types in `type` or `dataschema`, not in `specversion`.**
  `specversion` is the envelope's version, never yours.
- **Put routing facts in `subject`.** For a blob store, `source` is the
  container and `subject` is `mynewfile.jpg`. A subscriber can then filter on a
  string suffix without decoding the payload.
- **`time` is when the occurrence happened.** If you cannot know that and use
  the current time instead, every producer for that `source` MUST do the same.

### Naming attributes (including your extensions)

- Lowercase ASCII letters and digits only: `[a-z0-9]`. No underscores, no
  hyphens, no camelCase. SHOULD start with a letter.
- SHOULD NOT exceed 20 characters.
- MUST NOT be `data`.
- Extensions follow the same naming and type rules and have no meaning in the
  core spec. Check the project's documented-extensions list before inventing
  one.

The reason is portability: attributes become HTTP headers, AMQP properties,
Kafka headers and language identifiers, and some of those are case-insensitive.

### Types

Attribute values are one of: `Boolean` (`true`/`false`), `Integer` (signed
32-bit range only), `String` (no control characters, no unpaired surrogates),
`Binary` (Base64 in string form), `URI`, `URI-reference`, `Timestamp`
(RFC 3339). Every implementation must round-trip each type to its canonical
string form, because that is what goes into headers.

### Over HTTP: binary mode

The event's attributes become headers prefixed `ce-`; `data` is the body as is;
`datacontenttype` becomes `Content-Type` (and `ce-datacontenttype` MUST NOT
also be sent):

```http
POST /someresource HTTP/1.1
Host: webhook.example.com
ce-specversion: 1.0
ce-type: com.example.someevent
ce-time: 2018-04-05T03:56:24Z
ce-id: 1234-1234-1234
ce-source: /mycontext/subcontext
Content-Type: application/json; charset=utf-8

{ "...": "application data" }
```

- Percent-encode header values: space, `"`, `%` and anything outside printable
  ASCII `U+0021–U+007E`, as UTF-8 bytes in uppercase hex. Receivers MUST reject
  invalid UTF-8 sequences such as `%C0%A0`.
- Binary mode lets a receiver that has never heard of CloudEvents read the
  body unchanged. Use it when retrofitting an existing payload.

### Over HTTP: structured mode

The whole event, attributes and data, is the body:

```http
POST /someresource HTTP/1.1
Content-Type: application/cloudevents+json; charset=utf-8

{
  "specversion": "1.0",
  "type": "com.example.someevent",
  "source": "/mycontext",
  "id": "A234-1234-1234",
  "time": "2018-04-05T17:31:00Z",
  "datacontenttype": "application/json",
  "data": { "appinfoA": "abc" }
}
```

- Receivers tell the modes apart by `Content-Type`: a prefix of
  `application/cloudevents` means structured; `application/cloudevents-batch`
  means batched; anything else is binary.
- In JSON, `data` holds a JSON value directly when `datacontenttype` is
  `*/json` or `*/*+json`, never a JSON document escaped inside a string.
- Binary data goes in `data_base64` instead. `data` and `data_base64` are
  mutually exclusive.
- `"data": null` is an explicit null payload, distinct from no `data` member.

### Batches

- `Content-Type: application/cloudevents-batch+json`, a JSON array of events.
- MUST NOT be sent unless the receiver asked for it. The batch MAY be empty;
  every event in it MUST share a `specversion`.

### Size

- Intermediaries MUST forward events up to 64 KB; consumers SHOULD accept at
  least 64 KB. Keep events under that, and put a link to large content in
  `data` instead of the content.

### Webhook delivery (the CloudEvents HTTP Webhook spec)

- `POST` over HTTPS. The receiver MUST NOT redirect (no `3xx`), and the sender
  MUST NOT follow one.
- Success is `200`/`201` with a body, `201`/`204` without, or `202` when
  processing is not finished. `410` means stop sending; `429` MUST carry
  `Retry-After`, which the sender MUST obey; `415` for an unsupported format.
- Abuse protection (§4): before delivering, the sender sends `OPTIONS` with
  `WebHook-Request-Origin` (and optionally `WebHook-Request-Rate` or
  `WebHook-Request-Callback`). The target grants it by replying with
  `WebHook-Allowed-Origin` — the origin echoed, or `*` — and
  `WebHook-Allowed-Rate` in requests per minute, or `*`. A plain `200` to
  `OPTIONS` is not consent. Deliveries then repeat `WebHook-Request-Origin`.
- Authenticate with `Authorization: Bearer` or an access token; challenge
  schemes MUST NOT be used.

---

## Recognisable markers

1. `ce-specversion: 1.0`, `ce-id`, `ce-source`, `ce-type` headers.
2. `Content-Type: application/cloudevents+json` for structured events.
3. Reverse-DNS event types: `com.example.object.deleted.v2`.
4. `source` + `id` as the deduplication key.
5. All-lowercase, no-separator attribute names: `datacontenttype`,
   `dataschema`.

---

## Do not copy

- **Squashed attribute names in your payload.** `datacontenttype` is
  lowercase-only for header portability. Inside `data`, use your normal field
  style.
- **Escaped JSON in `data`.** `"data": "{\"a\":1}"` is wrong when the content
  type is JSON. Embed the value.
- **Timestamps in `id`, or `id` regenerated on retry.** Both break
  deduplication.
- **Sending `ce-datacontenttype` in binary mode.** The spec forbids it; that is
  what `Content-Type` is for.
- **Assuming CloudEvents signs anything.** It defines no signature. Add one —
  `apis/standard-webhooks` shows a scheme — or rely on transport
  authentication.
- **Building on the `main` branch.** It is `1.0.3-wip`. Implement the tagged
  1.0.2 release.

---

## Sources

Read 2026-12-29, all from the [cloudevents/spec](https://github.com/cloudevents/spec)
repository at tag `v1.0.2`:

- [CloudEvents 1.0.2 core specification](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md)
  — context attributes, naming, type system, extensions, event data, size
  limits.
- [HTTP Protocol Binding](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/bindings/http-protocol-binding.md)
  — §3 (mode detection), §3.1 (binary mode, `ce-` headers, percent-encoding),
  §3.2 (structured), §3.3 (batched).
- [JSON Event Format](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/formats/json-format.md)
  — §3.1 (`data` vs `data_base64`), media types.
- [HTTP 1.1 Web Hooks for Event Delivery](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/http-webhook.md)
  — delivery, status codes, abuse protection.

Also read: the `main` branch spec, which identifies itself as `1.0.3-wip`.

Not verified:

- The documented-extensions list (`documented-extensions.md`) and the Primer
  were not read.
- How widely brokers and platforms implement the webhook `OPTIONS` handshake
  was not checked.
- Bindings other than HTTP (Kafka, AMQP, MQTT) were not read.
