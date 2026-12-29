# API.md — OpenAPI 3.2

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will write your HTTP API's contract as an OpenAPI
> Description to the current release, **OpenAPI Specification 3.2.1**
> (published 10 September 2026), and keep it the source that docs, clients,
> mocks and tests are generated from.
>
> **Pick this when** you have a request/response HTTP API and want one
> machine-readable contract that every tool in the ecosystem can read. It says
> nothing about how to name or paginate, so **pair it with** another file in
> this repo for that — Stripe, Google AIP, Zalando — and use this one for how to
> write the description down.
>
> **Do not pick it when** the API is message-driven (use `apis/asyncapi`), a
> single GraphQL endpoint (use `apis/graphql`), or gRPC, whose `.proto` files
> already are the contract.

## Identity in one line

An `openapi: 3.2.1` document whose `paths` map templated URLs to operations,
each with a unique `operationId`, and whose schemas are full JSON Schema 2020-12
plus a small OpenAPI vocabulary.

---

## Rules

### The document

- Start with `openapi: 3.2.1`. That is the specification version; the version
  of *your* API goes in `info.version`. Do not confuse the two.
- `openapi` and `info` are required, and at least one of `paths`, `webhooks` or
  `components` must be present.
- Name the entry document `openapi.yaml` or `openapi.json`.
- Give a multi-document description a `$self` URI. It becomes the document's
  base URI, and other documents **MUST** reference it by that URI rather than by
  wherever it happens to be stored.
- List `servers`. If you omit them the default is a single server at `/`.
- Put reusable schemas, parameters, responses and security schemes under
  `components` and `$ref` them. A schema defined twice will drift.
- Vendor fields start with `x-`. Never use `x-oai-` or `x-oas-`; those are
  reserved.

### Paths and operations

- Paths are templates: `/items/{itemId}`. Every `{name}` **MUST** have a
  matching `in: path` parameter with `required: true`, may appear only once, and
  can never match a value containing `/`, `?` or `#`.
- Give **every** operation an `operationId`. It **MUST** be unique across the
  whole API and is case-sensitive. Tools may use it to identify the operation,
  so the spec recommends programming naming conventions: `listItems`, `getItem`.
- Path Items take `get`, `put`, `post`, `delete`, `options`, `head`, `patch`,
  `trace`, and new in 3.2, `query` — the HTTP QUERY method of RFC 10008, which
  processes the request content "in a safe and idempotent manner". Use it
  instead of `POST /search` for reads too complex for a query string; unlike
  POST, a client can repeat it without fear of partial state changes.
- Any other method goes in `additionalOperations`, keyed by the exact method
  name to send. It must not duplicate a method that has its own field.
- Do not give `GET` or `DELETE` a `requestBody`. The spec permits it but says
  the semantics are not well defined and it SHOULD be avoided.
- Mark retiring operations, parameters, headers and security schemes
  `deprecated: true`, which tells consumers to stop using them.

### Parameters

- `in` is one of `path`, `query`, `querystring`, `header`, `cookie`.
- A parameter has **either** `schema` **or** `content`, never both.
- `querystring` (new in 3.2) describes the whole query string as one value, with
  `content` — typically `application/x-www-form-urlencoded`. It may appear once,
  and never alongside `in: query` parameters on the same operation.
- Do not describe `Accept`, `Content-Type` or `Authorization` as header
  parameters. They are ignored; use `content` and `security` instead.
- A parameter is identified by `name` plus `in`. An operation can override a
  Path Item parameter but never remove it.

### Responses

- Key responses by status code **as a string**: `'200'`, not `200`.
- Use `2XX` … `5XX` (uppercase `X`) for ranges; an explicit code wins over its
  range. Use `default` for everything undeclared — typically the error shape.
- Choose codes from the IANA registry.
- Describe errors once, as a reusable response under `components.responses`.
  The `rfc9457` file in this repo gives you a standard body for it.

### Schemas

- Schema Objects are JSON Schema **2020-12**. Write nullability as a type list,
  `type: [string, "null"]`.
- With no `$schema` and no `jsonSchemaDialect`, schemas use the OAS dialect,
  currently:

  ```yaml
  jsonSchemaDialect: https://spec.openapis.org/oas/3.2/dialect/2026-02-26
  ```

  For a standalone schema file, set `$schema` explicitly — the spec recommends
  it for interoperability.
- `format` is an annotation, not validation, unless a tool says otherwise. The
  OAS adds `int32`, `int64` and a few more on top of JSON Schema's own.
- Model polymorphism with `oneOf` or `anyOf`. `discriminator.propertyName` is a
  *hint* that **MUST NOT** change the validation result; if the property is
  optional, add `discriminator.defaultMapping`.
- `allOf` composes; it does not imply a class hierarchy.
- `readOnly` and `writeOnly` are annotations. A server may ignore an unchanged
  read-only field on `PUT`, so one schema can serve both read and write.

### Streaming

- For `application/jsonl`, `application/x-ndjson`, `application/json-seq`,
  `text/event-stream` and `multipart/mixed`, describe each item with
  `itemSchema` instead of describing the whole stream with `schema`:

  ```yaml
  responses:
    '200':
      description: One event per line
      content:
        application/jsonl:
          itemSchema:
            $ref: '#/components/schemas/Event'
  ```

- `itemSchema` is applied to each item independently, so a client can validate
  as it reads.

### Webhooks and callbacks

- Describe requests *you* send to subscribers under top-level `webhooks`, keyed
  by name, each a Path Item. Use `callbacks` on an operation when the target URL
  comes from that operation's request.

### Security

- Scheme `type` is `apiKey`, `http`, `mutualTLS`, `oauth2` or `openIdConnect`.
- `http` takes a registered `scheme` (`bearer`, `basic`) and, for bearer, an
  optional `bearerFormat` hint.
- For `oauth2`, prefer `authorizationCode`; 3.2 adds a `deviceAuthorization`
  flow and `oauth2MetadataUrl` (RFC 8414 server metadata, TLS required).
- `security` at the top applies to every operation; an operation's own
  `security` replaces it. `[]` removes it; including `{}` makes auth optional.

### Tags

- Declare tags in the top-level `tags` list with unique names. 3.2 adds
  `summary`, `parent` (nest a tag under another; no cycles) and `kind`
  (`nav`, `badge`, `audience` are the common values).

---

## Recognisable markers

1. `openapi: 3.2.1` at the top, with `info.version` set separately.
2. `paths:` keyed by templates like `/items/{itemId}`.
3. A unique, code-friendly `operationId` on every operation.
4. Quoted status keys — `'200'`, `4XX`, `default` — under `responses`.
5. `$ref: '#/components/schemas/...'` everywhere a shape repeats.

---

## Do not copy

- **`example` on a Schema Object.** Deprecated in favour of JSON Schema's
  `examples` array. On Example Objects, use `dataValue` and `serializedValue`
  rather than `value` for anything that is not plain JSON.
- **`allowEmptyValue`.** Deprecated and NOT RECOMMENDED; it is likely to be
  removed.
- **The implicit OAuth flow, and HTTP Basic.** The spec carries them for
  existing APIs and says their inclusion is not an endorsement. Use the
  authorization code flow with PKCE.
- **`$ref` with sibling fields on a Path Item.** Undefined behaviour when both
  sides set a field, and the spec warns the rule will change.
- **XML `attribute: true` and `wrapped: true`.** Deprecated; use `nodeType`.
- **3.0 binary idioms.** `type: string, format: binary` becomes
  `contentMediaType: image/png` (often an empty schema), and `format: byte`
  becomes `contentEncoding: base64`, per the spec's own migration table. Tools
  still emitting the old forms are describing 3.0.

---

## Sources

OpenAPI Initiative, read 2026-12-29:
[OpenAPI Specification v3.2.1](https://spec.openapis.org/oas/v3.2.1.html)
(10 September 2026; also served as `latest.html`) — sections 4.1 OpenAPI Object,
4.8 Paths and path templating, 4.9 Path Item, 4.10 Operation, 4.12 Parameter,
4.14 Media Type and streaming content, 4.16 Responses, 4.22 Tag, 4.24 Schema
Object and dialects, 4.25 Discriminator, 4.27 Security Scheme, and Specification
Extensions ·
[schemas and versions index](https://spec.openapis.org/oas/), which lists
3.2.1 and 3.2.0 as the current minor release and the 3.2 dialect iteration
`2026-02-26` ·
[OpenAPI Specification v3.1.2](https://spec.openapis.org/oas/v3.1.2.html),
searched only to confirm that `query`, `additionalOperations`, `querystring`,
`itemSchema`, `$self`, Tag `parent`, `deviceAuthorization`,
`oauth2MetadataUrl`, `defaultMapping`, `dataValue` and `nodeType` are absent
from it — that is all "new in 3.2" means above ·
[RFC 10008, The HTTP QUERY Method](https://www.rfc-editor.org/rfc/rfc10008.html)
(June 2026), abstract and method-properties table only.

Not verified: the official 3.1-to-3.2 release notes (not read); whether those
fields arrived in 3.2.0 or 3.2.1 (3.2.0 was not compared); and the contents of
the Format Registry and the Tag `kind` registry.
