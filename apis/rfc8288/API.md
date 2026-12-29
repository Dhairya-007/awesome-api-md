# API.md — RFC 8288 Web Linking (the `Link` header)

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will put navigation — next page, previous page, the schema,
> the docs, the deprecation notice — in a standard `Link` header instead of
> inventing body fields for each.
>
> **Pick this when** you want paging and related-resource links that any HTTP
> client can follow without knowing your body format, or when the response
> body is not yours to extend: a file download, an image, a CSV export, a
> `204`.
>
> **Do not pick it when** links are the main content of your representation
> and clients need many per item. Headers are per response, not per object;
> for links on every element of a list, use a body format such as JSON:API
> (`apis/jsonapi`).
>
> **Pair it with** any naming style in this repo. It replaces the `links` or
> `next_url` part of your list envelope.

## Identity in one line

`Link: <uri>; rel="next"` — typed links from this response to other resources,
with relation types from an IANA registry or your own absolute URIs.

---

## Rules

### What a link is

- A link is four things: a **context** (by default, the URL of this
  representation), a **relation type**, a **target** URI, and optional
  **target attributes** (§2). Read every link as "context has a *rel*
  resource at target."
- Relation types say how two resources relate. They are **not** media types
  and say nothing about the format you get when you follow the link (§2.1).

### Syntax of the header

```text
Link       = #link-value
link-value = "<" URI-Reference ">" *( OWS ";" OWS link-param )
link-param = token BWS [ "=" BWS ( token / quoted-string ) ]
```

- Put the target in angle brackets. Relative references are allowed and are
  resolved against the request URL — **not** against any base URI in the body
  (§3.1).
- Every link-value **MUST** have exactly one `rel`. Parsers ignore any `rel`
  after the first (§3.3).
- One `rel` can hold several space-separated types, which creates several
  links with the same target: `rel="start http://example.net/relation/other"`.
- Several links can share one header, comma-separated, or be split across
  repeated `Link` headers; the two are equivalent (§3.5).
- Recipients MUST accept both `rel=next` and `rel="next"`. Send quoted values
  for `rel` and `title` and bare tokens for `hreflang`, which is what older
  parsers expect (§3).
- Ordering of links is not significant unless your application says so (§2).

### Pagination with registered relations

Use the registered names; do not invent `next_page`.

```http
HTTP/1.1 200 OK
Content-Type: application/json
Link: <https://api.example.com/items?cursor=c2>; rel="next",
      <https://api.example.com/items?cursor=c0>; rel="prev",
      <https://api.example.com/items>; rel="first"
```

| `rel` | Registry description (IANA, 2026-12-29) |
|---|---|
| `next` | The context is part of a series; the next in the series is the target |
| `prev` | The previous in the series is the target |
| `previous` | Synonym for `prev` |
| `first` | The furthest preceding resource in a series |
| `last` | The furthest following resource in a series |
| `self` | An identifier for the link's context |

- Emit `next` only when there is a next page. Its absence is the signal to
  stop; do not send an empty target.
- Omit `last` when computing it would mean counting the whole collection.
- Put the complete URL — cursor, filters, page size — in the target, so a
  client follows it without rebuilding a query string.

### Other registered relations worth using

| `rel` | Use it for |
|---|---|
| `describedby` | A resource describing this one, such as its JSON Schema |
| `service-desc` | Machine-readable description of the API, e.g. an OpenAPI document (RFC 8631) |
| `service-doc` | Human-readable documentation for the API (RFC 8631) |
| `deprecation` | Human documentation about the deprecation of this resource (RFC 9745) |
| `sunset` | Information about this resource's retirement policy (RFC 8594) |

Check the [IANA Link Relations registry](https://www.iana.org/assignments/link-relations/)
before defining a new name.

### Your own relation types

- If no registered type fits, use an **extension relation type**: an absolute
  URI under a domain you control, quoted, all lowercase (§2.1.2):
  `Link: </orders/42/invoice>; rel="https://api.example.com/rels/invoice"`.
- Compare relation types case-insensitively, character by character. That is
  why the RFC says extension URIs SHOULD be lowercase.
- Clients **SHOULD NOT** automatically dereference an extension relation URI.
  It is an identifier that may also document itself.
- Do **not** prefix registered names with your own base URI
  (`https://api.example.com/rels/next`). The RFC calls that NOT RECOMMENDED
  because other applications will not treat it as `next` (§2.1.1).
- Registering a name is Specification Required, via the IANA registry; it
  needs a freely available, stable specification (§2.1.1.1).

### Target attributes

- Defined for the header: `hreflang`, `media`, `title`, `title*`, `type`
  (§3.4.1). `type` and `hreflang` are hints only; the real `Content-Type` of
  the followed link wins.
- `title`, `title*`, `type` and `media` MUST NOT appear more than once in a
  link; parsers ignore repeats.
- For non-ASCII titles use `title*` with RFC 8187 encoding:
  `title*=UTF-8'de'n%c3%a4chstes%20Kapitel`. If both are present, clients
  SHOULD prefer `title*`.
- Any other parameter is an extension target attribute. Names SHOULD be
  tokens without `%`, `'` or `*`.

### `anchor`

- `anchor` changes the link's context from "this representation" to another
  URI: `Link: </terms>; rel="copyright"; anchor="#foo"` (§3.2).
- A client that does not support `anchor` MUST ignore the whole link rather
  than process it without the anchor.
- Treat `anchor` pointing at a different origin as an untrusted third-party
  assertion (§5). Avoid emitting it unless you need it.

---

## Recognisable markers

1. `Link:` response headers with `<...>` targets.
2. `rel="next"` / `rel="prev"` instead of `next_url` fields in the body.
3. Registered relation names (`describedby`, `service-desc`, `sunset`) used for
   API metadata.
4. Extension relations as lowercase absolute URIs under the API's domain.
5. Paging that works the same on JSON, CSV and binary responses.

---

## Do not copy

- **`rev`.** RFC 8288 deprecates it "because it often confuses authors and
  readers." Define a relation type for the reverse direction instead.
- **Invented names for registered concepts.** `rel="next_page"` or
  `rel="nextPage"` will not be understood by generic clients. Use the
  registry.
- **Base-URI-prefixed registered relations.** A habit from RFC 5988-era
  vocabularies; NOT RECOMMENDED now.
- **Relative targets resolved against a body `<base>`.** The header ignores
  body base URIs. Send absolute URLs, or relative ones you have tested against
  the request URL.
- **Header-only links for data the client must have.** Some proxies, browser
  CORS rules and client libraries hide or drop response headers. Expose `Link`
  in `Access-Control-Expose-Headers` if browsers call you, and keep the
  essential data in the body as well if you can.
- **Citing RFC 5988.** It is obsoleted by RFC 8288.

---

## Sources

Read 2026-12-29:

- [RFC 8288, Web Linking](https://www.rfc-editor.org/rfc/rfc8288.html),
  October 2017, Standards Track, obsoletes RFC 5988 — §2 (links), §2.1
  (relation types, registration, extension types), §2.2 (target attributes),
  §3 (the `Link` header ABNF), §3.1–§3.5 (target, context, `anchor`, `rel`,
  `rev`, attributes, examples), §5 (security), Appendix B (parsing
  algorithm), Appendix C (changes from RFC 5988).
- [IANA Link Relations registry](https://www.iana.org/assignments/link-relations/),
  CSV export, for the descriptions and references of `next`, `prev`,
  `previous`, `first`, `last`, `self`, `describedby`, `service-desc`,
  `service-doc`, `deprecation` and `sunset`.

Not verified:

- RFC 8631 (`service-desc`, `service-doc`), RFC 8594 (`sunset`) and RFC 9745
  (`deprecation`) were not read; the descriptions above are the IANA
  registry's one-liners only.
- The note about `Access-Control-Expose-Headers` comes from the Fetch/CORS
  model, not from RFC 8288, and was not re-read for this file.
- The advice to omit `last` when it requires a count is a design opinion, not
  a statement in the RFC.
