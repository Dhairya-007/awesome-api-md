# API.md — HAL (JSON Hypertext Application Language)

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will shape JSON responses as HAL documents: resource state
> plus `_links` and `_embedded`.
>
> **Pick this when** you want clients to navigate your API by following named
> links instead of building URLs, and you want the smallest possible format
> for that — two reserved properties and a link object — so that a generic
> HAL library works against your API on day one.
>
> **Do not pick it when** you need to describe *actions* (forms, methods,
> request bodies) in the response; HAL deliberately has none. Pair it with
> RFC 9457 for errors, which HAL does not cover either. For relationship
> graphs with typed resources and sparse fieldsets, the `jsonapi` file is the
> heavier alternative.

## Identity in one line

`application/hal+json`; resource state as ordinary properties; `_links`
keyed by link relation type; `_embedded` for resources included inline; a
`self` link on everything; and `curies` that turn short relation names into
documentation URLs.

---

## Rules

### The document

- Serve `Content-Type: application/hal+json`. The root object "MUST be a
  Resource Object."
- A Resource Object has two reserved properties, `_links` and `_embedded`, both
  OPTIONAL. Every other property is the resource's state:

  ```http
  GET /orders/523
  Accept: application/hal+json

  HTTP/1.1 200 OK
  Content-Type: application/hal+json

  {
    "_links": {
      "self": { "href": "/orders/523" },
      "warehouse": { "href": "/warehouse/56" },
      "invoice": { "href": "/invoices/873" }
    },
    "currency": "USD",
    "status": "shipped",
    "total": 10.20
  }
  ```

- Only `_links` and `_embedded` are reserved. Other underscore-prefixed names
  are not; avoid them anyway so readers do not mistake them for HAL.

### `_links`

- Keys are **link relation types** — registered ones (`self`, `next`,
  `invoice`) or extension relations. Values are a Link Object or an array of
  Link Objects.
- **Never switch a relation between object and array.** "For a given link
  relation, servers SHOULD NOT change the property between a Link Object and
  array of Link Objects. Such changes SHOULD introduce a new link relation."
  Decide at design time whether a relation can ever be plural; if it can, make
  it an array from the first release.
- Give every Resource Object a `self` link whose target is the resource's URI —
  embedded resources included.

### Link Objects

| Property | Required | Meaning |
|---|---|---|
| `href` | **yes** | A URI, or a URI Template (RFC 6570) |
| `templated` | no | `true` when `href` is a template; anything else means false |
| `type` | no | Media type hint for the target |
| `deprecation` | no | A URL explaining that the link will be removed |
| `name` | no | Secondary key among links sharing one relation |
| `profile` | no | URI hinting at the target's profile (RFC 6906) |
| `title` | no | Human-readable label |
| `hreflang` | no | Language of the target |

- Use templates for search and lookup, and say so with `templated`:

  ```json
  "find": { "href": "/orders{?id}", "templated": true }
  ```

- **Deprecate links in band.** Add `deprecation` with a URL, and the spec asks
  clients to log a warning containing it "whenever it traverses over a link
  that has this property." This is the cheapest deprecation channel any
  format offers: the warning appears in the logs of exactly the clients that
  still use the link.

### `_embedded`

- Keys are link relation types; values are Resource Objects or arrays of them.
- Use it for collections and for related resources the client would otherwise
  fetch next:

  ```json
  {
    "_links": {
      "self": { "href": "/orders" },
      "next": { "href": "/orders?page=2" },
      "find": { "href": "/orders{?id}", "templated": true }
    },
    "_embedded": {
      "orders": [
        { "_links": { "self": { "href": "/orders/123" },
                      "customer": { "href": "/customers/7809" } },
          "total": 30.00, "currency": "USD", "status": "shipped" }
      ]
    },
    "currentlyProcessing": 14
  }
  ```

- An embedded resource "MAY be a full, partial, or inconsistent version" of the
  target's own representation. Document which of yours are partial.

### The hypertext cache pattern

- To save a round trip, embed a resource **under the same relation as an
  existing link**, and keep the link:

  ```json
  {
    "_links": { "author": { "href": "/people/alan-watts" } },
    "_embedded": {
      "author": { "_links": { "self": { "href": "/people/alan-watts" } },
                  "name": "Alan Watts" }
    }
  }
  ```

- Clients that understand the pattern read the embedded copy; clients that do
  not follow the link. Servers "SHOULD NOT entirely 'swap out' a link for an
  embedded resource," because client support is optional.

### Custom relations and curies

- Make extension relation types **URIs that resolve to an HTML page**
  documenting the relation. A developer who sees an unknown relation can paste
  it into a browser.
- Shorten them with `curies`: an array of templated Link Objects under the
  reserved `curies` relation, each with a `name`, whose `{rel}` token is
  expanded to the documentation URL:

  ```json
  {
    "_links": {
      "curies": [{ "name": "acme", "href": "https://docs.acme.com/relations/{rel}", "templated": true }],
      "acme:widgets": { "href": "/widgets" }
    }
  }
  ```

- Version relations, not URLs: `v1:orders` and `v2:orders` side by side under
  two curies, with `deprecation` on the old one.
- An embedded resource's curies override its parent's for links inside it.

### Profiles

- Tell clients what a resource *means* by a `profile` link from the resource,
  or by the relation that led to it. The media type may also carry a
  `profile` parameter; if it does, still include a `profile` link.

---

## Recognisable markers

1. `Content-Type: application/hal+json`.
2. `"_links": { "self": { "href": ... } }` on every object.
3. `"_embedded"` holding collections under a relation name.
4. `"templated": true` on URI Template links.
5. `curies` and `prefix:relation` keys.

---

## Do not copy

These are gaps in the specification, not in your API. Fill them deliberately.

- **Treating HAL as a standard.** draft-kelly-json-hal-11 is an expired
  individual Internet-Draft (Datatracker lists no intended RFC status), and
  `application/hal+json` does not appear in the IANA media types registry.
  It is a widely implemented convention. Say that in your docs.
- **No errors.** HAL defines none. Use `application/problem+json` (RFC 9457) for
  error responses rather than inventing a HAL-shaped one.
- **No actions.** "Omitting forms from HAL was an intentional design decision."
  Document methods and bodies per relation, or adopt a format with
  affordances. Do not smuggle `method` into Link Objects without saying it is
  your extension.
- **Object-or-array values.** The spec permits both shapes for one key and then
  warns against changing between them. Pick arrays for every relation that
  can be plural, and for `_embedded` collections always.
- **Copying the spec's examples verbatim.** Its order-list example has a
  trailing comma after `"status": "shipped"` (invalid JSON), and its
  hypertext-cache example changes `self` from `/books/the-way-of-zen` to
  `/blog-post` between "before" and "after." Validate your examples.
- **Obsolete references.** The draft cites RFC 4627 for JSON and RFC 5988 for
  Web Linking, both since obsoleted (by RFC 8259 and RFC 8288). Cite the
  current ones.

---

## Sources

[draft-kelly-json-hal-11, JSON Hypertext Application Language](https://www.ietf.org/archive/id/draft-kelly-json-hal-11.txt),
M. Kelly, 19 October 2023, Internet-Draft, intended status Informational.
Read in full 2026-12-29. Quotations above are from that document.

[Datatracker entry for draft-kelly-json-hal](https://datatracker.ietf.org/doc/draft-kelly-json-hal/),
read 2026-12-29: latest revision -11, "Expired Internet-Draft (individual)."

[IANA media types registry](https://www.iana.org/assignments/media-types/media-types.xhtml),
read 2026-12-29: no `hal+json` entry in the application tree.

Not verified: the obsoleting RFC numbers for RFC 4627 and RFC 5988 were not
re-read for this file; the `vnd.` part of the IANA registry was not checked
for a vendor HAL type; and no HAL library's behaviour (for example, whether
it implements the hypertext cache pattern) was tested.
