# API.md — JSON Schema 2020-12

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will write the schemas for your API's payloads as
> standalone, published JSON Schema documents in the current release,
> **draft 2020-12**, and validate against them the way the specification
> intends.
>
> **Pick this when** your payload shapes are a contract in their own right:
> request bodies you validate at the edge, event or config formats other teams
> consume, tool or form definitions a client renders — anything where you want
> one schema file, at a stable URI, that every language can validate against.
>
> **Pair it with** `apis/openapi` if you also describe HTTP operations. OpenAPI
> 3.1 and later embed 2020-12 schemas; this file covers how to write those
> schemas well, and how to publish them on their own.

## Identity in one line

Self-identifying schema resources — `$schema` for the dialect, an absolute
`$id`, reuse through `$defs` and `$ref` — where `format` and the metadata
keywords annotate and only the assertion keywords reject.

---

## Rules

### Identify every schema

- Put `$schema` in the root of every schema document. If it is absent, the
  behaviour is implementation-defined.

  ```json
  {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://schemas.example.com/order",
    "type": "object"
  }
  ```

- Give the root an `$id` that is an **absolute URI with no fragment**. It is an
  identifier, not necessarily a download location, and it becomes the base URI
  for every relative `$ref` inside.
- Never put a fragment in `$id`. An empty `#` is tolerated only for old
  meta-schemas and is NOT RECOMMENDED.
- An `$id` on a subschema makes it a separate, embedded schema resource with
  its own base URI. Use that deliberately, not as decoration.

### Reuse

- Put reusable pieces under `$defs` (an object of schemas) and point at them
  with `$ref`: `{ "$ref": "#/$defs/positiveInteger" }`.
- Siblings next to `$ref` are allowed and applied as usual in 2020-12. You can
  write `{ "$ref": "#/$defs/address", "description": "Billing address" }`.
- Prefer a named fragment over a JSON Pointer when a subschema may move:
  `"$anchor": "address"` makes it reachable as `#address`. Anchors start with a
  letter or `_`, then letters, digits, `-`, `_` or `.`.
- Use `$dynamicAnchor` / `$dynamicRef` only to build extensible recursive
  schemas (a tree that a stricter schema can close). The spec itself recommends
  `$anchor` unless there is a clear need.
- To ship several files as one, **bundle** by copying each referenced resource
  into `$defs`, keyed by its `$id`, with its `$id` kept. Do not rewrite any
  `$ref`; an embedded resource may even keep a different `$schema`.

### Objects

- List fields in `properties`, mandatory ones in `required`.
- To reject unknown fields, pick the right keyword:
  - `"additionalProperties": false` sees only the `properties` and
    `patternProperties` **in the same schema object**. It breaks composition:
    under `allOf`, it rejects properties defined in the other branches.
  - `"unevaluatedProperties": false` sees everything evaluated by adjacent
    applicators, including `allOf`, `$ref` and `if`/`then`. Use it to close a
    schema that is built from parts.
- For "if this field is present, these must be too" use `dependentRequired`;
  for "if present, this subschema applies" use `dependentSchemas`.

### Arrays

- `items` is the schema for every element. A tuple's positional members go in
  `prefixItems`, and `items` then governs the rest:

  ```json
  { "prefixItems": [{ "type": "number" }, { "type": "number" }], "items": false }
  ```

- `contains` with `minContains` / `maxContains` constrains how many elements
  match. Elements that pass `contains` count as evaluated for
  `unevaluatedItems`.

### Types and values

- `type` is one of `null`, `boolean`, `object`, `array`, `number`, `string`, or
  `integer` (any number with a zero fractional part). Nullable is a list:
  `"type": ["string", "null"]`.
- Do not encode integers with a fractional part. JSON Schema puts no bound on
  number size or precision; if your platform has one, say so with `minimum` and
  `maximum`.
- Use `const` for one allowed value and `enum` for several.
- Write `pattern`s in the ECMA-262 dialect, with Unicode support, using only the
  portable subset (classes, quantifiers, `^` `$`, groups, `|`). Patterns are
  **not** implicitly anchored: `"es"` matches `"expression"`. Anchor with `^…$`.

### `format` is an annotation

- With the default 2020-12 meta-schema, `format` is collected as an annotation
  and validators **must not** assert it unless explicitly configured to. Never
  rely on `"format": "email"` to reject bad input; validate semantics in your
  application, which the spec calls the recommended practice.
- Use the defined names — `date-time`, `date`, `time`, `duration` (RFC 3339),
  `email`, `hostname`, `ipv4`, `ipv6`, `uri`, `uri-reference`, `uuid`, `regex` —
  so tools agree on what you mean.

### Binary and embedded content

- Describe a string that carries encoded data with `contentEncoding` (`base64`
  per RFC 4648), `contentMediaType`, and optionally `contentSchema`.
- Validators **MUST NOT** decode or parse such content by default. Decode it in
  your code, and validate the decoded document separately.

### Metadata for humans and generators

- `title`, `description`, `examples` (an **array**), `default`, `deprecated`,
  `readOnly`, `writeOnly`. All are annotations: they change no validation
  result.
- Make every `default` and every entry in `examples` valid against its schema.
- `readOnly: true` for server-managed values (a generated ID); `writeOnly: true`
  for values never returned (a password). The owning server may ignore or reject
  an attempt to write a read-only value.
- `deprecated: true` tells consumers to stop using a field; on the root, that the
  whole resource may be removed.

### Publishing and errors

- Serve schemas as `application/schema+json` with long-lived caching headers.
- Point responses at their schema with
  `Link: <https://schemas.example.com/order>; rel="describedby"`.
- When you return validation failures, use the spec's output units:
  `instanceLocation` (JSON Pointer into the payload), `keywordLocation`,
  `absoluteKeywordLocation`, and `error`, in the flat `basic` list under
  `"valid": false` and `"errors"`. The wording of `error` is yours.
- Treat schemas from others as untrusted input: bound recursion and resource
  use, and never let an uploaded schema reuse an existing `$id`.

---

## Recognisable markers

1. `"$schema": "https://json-schema.org/draft/2020-12/schema"` at the root.
2. An absolute, fragment-free `$id` on every published schema.
3. `$defs` and `$ref`, with siblings beside `$ref` where useful.
4. `prefixItems` for tuples and `unevaluatedProperties: false` to close
   composed objects.
5. `"type": ["string", "null"]` instead of a nullable flag.

---

## Do not copy

- **Array-form `items` and `additionalItems`.** The pre-2020-12 tuple syntax.
  2020-12 replaced them with `prefixItems` and `items`; the release notes call
  out the old form as a common source of accidental tuples.
- **`definitions` and `dependencies`.** The older names for `$defs`,
  `dependentRequired` and `dependentSchemas`. The default meta-schema still
  carries `definitions`, and implementations should treat it as `$defs`, purely
  so old schemas keep working. Do not write either.
- **`$recursiveRef` / `$recursiveAnchor`.** 2019-09 keywords, replaced by
  `$dynamicRef` / `$dynamicAnchor`.
- **`additionalProperties: false` on a schema meant to be extended.** It is the
  most common reason a composed schema rejects valid data. Close the final,
  composed schema with `unevaluatedProperties` instead.
- **Treating `format` as validation.** Many schemas in the wild assume it
  rejects bad emails or dates. By default it does not, and some validators
  never will.
- **The `schema` media-type parameter.** Dropped in 2020-12 because almost no
  one used it.

---

## Sources

JSON Schema specification, read 2026-12-29:
[specification index](https://json-schema.org/specification) ("The current
version is 2020-12") ·
[JSON Schema Core 2020-12](https://json-schema.org/draft/2020-12/json-schema-core)
(`draft-bhutton-json-schema-01`, 16 June 2022) — sections 4.3.2, 6.3–6.5, 8.1.1,
8.2.1–8.2.4, 9.3, 9.5.1, 10.3, 11, 12, 13, 14 and the change log ·
[JSON Schema Validation 2020-12](https://json-schema.org/draft/2020-12/json-schema-validation)
(`draft-bhutton-json-schema-validation-01`) — sections 4.2, 6, 7.2–7.3, 8, 9 and
appendices on `definitions` and `dependencies` ·
[2020-12 release notes](https://json-schema.org/draft/2020-12/release-notes).

Not verified: the exact validity rules behind each `format` name (the names
were checked against section 7.3; only the date and time definitions were read
in full); whether a newer, non-draft JSON Schema release has been published since
2020-12 (the index page says not); and the behaviour of any particular
validator. The claim that `additionalProperties: false` under `allOf` rejects
sibling branches' properties is derived from section 10.3.2.3 ("in the same
schema object"), not quoted from an example.
