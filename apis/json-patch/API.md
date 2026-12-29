# API.md — RFC 6902 JSON Patch

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will implement partial updates as an ordered list of
> operations in the IETF standard format, instead of a bespoke "update" body.
>
> **Pick this style when** a partial update has to do something a plain object
> cannot say: insert into the middle of an array, remove one element, move a
> value, or refuse to apply unless the current value is what the client last
> saw. It is a standard, so client libraries for it exist in most languages.
>
> **Do not pick it when** your updates are "set these few fields" on flat
> objects. JSON Merge Patch (RFC 7396, `apis/json-merge-patch`) says that in a
> body that looks like the resource; this format makes the caller spell out
> every path.
>
> **Pair it with** any naming and pagination style in this repo. It replaces
> only the body of `PATCH`.

## Identity in one line

`application/json-patch+json`: a JSON array of `op`/`path` objects, applied in
order, against JSON Pointer locations, atomically or not at all.

---

## Rules

### The media type and the method

- Accept the body on `PATCH` with `Content-Type: application/json-patch+json`.
  That media type is the whole contract; `application/json` on a `PATCH` is
  ambiguous and should not be read as a patch document.
- Advertise it. Send `Accept-Patch: application/json-patch+json` in the
  `OPTIONS` response for every resource that supports `PATCH` (RFC 5789 §3.1
  says it SHOULD appear there). Any response carrying `Accept-Patch` implicitly
  says `PATCH` is allowed on that resource.
- Pair it with a precondition. The RFC's own example sends
  `If-Match: "abc123"` with the patch, so a patch computed against an old
  version is refused instead of applied to the new one.

```http
PATCH /my/data HTTP/1.1
Content-Type: application/json-patch+json
If-Match: "abc123"

[
  { "op": "test",    "path": "/a/b/c", "value": "foo" },
  { "op": "remove",  "path": "/a/b/c" },
  { "op": "add",     "path": "/a/b/c", "value": [ "foo", "bar" ] },
  { "op": "replace", "path": "/a/b/c", "value": 42 },
  { "op": "move",    "from": "/a/b/c", "path": "/a/b/d" },
  { "op": "copy",    "from": "/a/b/d", "path": "/a/b/e" }
]
```

### The document

- The body is a JSON **array** of operation objects. Not an object with an
  `operations` key — a bare array.
- Apply operations **sequentially, in array order**. Each operation runs
  against the result of the previous one.
- Every operation object MUST have exactly one `op` and exactly one `path`.
  `op` is one of six strings: `add`, `remove`, `replace`, `move`, `copy`,
  `test`. Any other value is an error.
- Member order inside an operation object is not significant.
- Members not defined for that operation MUST be ignored, as if absent. Do not
  reject `{ "op": "remove", "path": "/x", "value": 1 }`; drop `value`.

### Paths are JSON Pointers

- `path` and `from` are RFC 6901 JSON Pointers: `/`-separated reference tokens
  from the document root. `""` is the whole document.
- Escape `~` as `~0` and `/` as `~1` inside a token. A member named `a/b` is
  `/a~1b`; a member named `m~n` is `/m~0n`.
- Decode in this order: `~1` to `/` first, then `~0` to `~`. Doing it the other
  way round turns `~01` into `/` when it should become `~1` (RFC 6902 A.14).
- Array elements are addressed by zero-based index: `/foo/1`.
- `-` means "past the end of the array" and is how a client appends:
  `{ "op": "add", "path": "/foo/-", "value": "x" }`.

### The six operations

| `op` | Required members | Must already exist | Effect |
|---|---|---|---|
| `add` | `path`, `value` | the parent | Insert into an array at the index (shifting right), add a new member, or replace an existing member |
| `remove` | `path` | `path` | Delete; array elements above it shift left |
| `replace` | `path`, `value` | `path` | Same as `remove` then `add` at the same place |
| `move` | `from`, `path` | `from` | `remove` at `from`, then `add` at `path` |
| `copy` | `from`, `path` | `from` | `add` at `path` with the value at `from` |
| `test` | `path`, `value` | `path` | Fail the whole patch unless the value equals `value` |

Details an implementation must get right:

- `add` with an array index MUST NOT use an index greater than the array's
  length.
- `add` creates the last token only. `{ "op": "add", "path": "/baz/bat" }`
  against `{ "foo": "bar" }` is an **error**, because `/baz` does not exist
  (A.12). There is no implicit `mkdir -p`.
- `add` at the root (`""`) replaces the entire document.
- `move` MUST NOT move a location into one of its own children: `from` cannot
  be a proper prefix of `path`.

### `test` is the concurrency primitive

- Equality is type-strict. The string `"10"` does not equal the number `10`
  (A.15).
- Numbers compare numerically; strings compare code point by code point;
  objects compare member by member regardless of order; arrays compare
  element by element in order; `true`, `false` and `null` compare as literals.
- Put `test` first when a client means "only if nobody changed this field."
  It is finer-grained than `If-Match`, which guards the whole resource.

### Atomicity and errors

- If any operation fails, or any normative rule is broken, stop and apply
  **nothing**. RFC 6902 §5 says application "SHALL NOT be deemed successful,"
  and HTTP `PATCH` is atomic per RFC 5789. A `replace` followed by a failing
  `test` leaves the document untouched.
- Choose the status from RFC 5789 §2.2:

| Status | When |
|---|---|
| `400` | The body is not a well-formed patch document (not an array, missing `op`, unknown `op`) |
| `415` | The client sent a patch format you do not support; include `Accept-Patch` |
| `422` | The patch is valid but applying it would make the resource invalid |
| `409` | The patch cannot be applied to the resource's current state — e.g. a path that does not exist, or a failed `test` |
| `412` | An `If-Match` or `If-Unmodified-Since` precondition failed |
| `404` | The resource does not exist and this format cannot create it |

- Say which operation failed. RFC 5789 asks that the error body "contain
  enough information to communicate the nature of the error." The array index
  of the failing operation and its `path` are the two facts a client needs.
  `apis/rfc9457` gives you a standard envelope to put them in.

---

## Recognisable markers

1. `Content-Type: application/json-patch+json` on `PATCH`.
2. A top-level JSON array of `{ "op": ..., "path": ... }` objects.
3. `/`-delimited JSON Pointer paths, with `~0` / `~1` escapes and `-` for
   append.
4. A `test` operation guarding the rest of the patch.
5. All-or-nothing application, advertised with `Accept-Patch`.

---

## Do not copy

The format is small and sound. These are the ways APIs misuse it.

- **Accepting it as `application/json`.** Then a client cannot tell whether
  your `PATCH` takes a patch document or a partial resource, and neither can a
  proxy. Require the registered media type; answer anything else with `415`
  and `Accept-Patch`.
- **Applying operations one by one and committing as you go.** A half-applied
  patch is the failure the RFC exists to prevent. Apply to a copy, then swap.
- **Inventing a seventh `op`.** The list is closed: "other values are errors."
  If you need a domain action, make it a separate endpoint.
- **Index-based edits without a guard.** `/items/3` means a different item the
  moment someone else inserts at `/items/0`. Precede index paths with a `test`
  on the element, or require `If-Match`.
- **Serving patch documents from `GET`.** §7 notes that some old browsers can
  be made to load a JSON document whose root is an array cross-site; a patch
  containing sensitive data is such a document. If you store patches as a
  history, do not expose them on plain `GET` without thinking about that.
- **Treating duplicate `op` members as meaningful.** A.13 shows
  `{ "op": "add", ..., "op": "remove" }`; JSON does not define which wins.
  Reject the operation rather than picking one.

---

## Sources

Read 2026-12-29:

- [RFC 6902, JavaScript Object Notation (JSON) Patch](https://www.rfc-editor.org/rfc/rfc6902.html),
  April 2013, Standards Track — §3 (document structure), §4.1–4.6 (operations),
  §5 (error handling), §6 (media type), §7 (security), Appendix A (examples
  A.12 nonexistent target, A.13 invalid document, A.14 escape ordering, A.15
  strings vs numbers).
- [RFC 6901, JSON Pointer](https://www.rfc-editor.org/rfc/rfc6901.html), §3–§5
  (escaping and evaluation order).
- [RFC 5789, PATCH Method for HTTP](https://www.rfc-editor.org/rfc/rfc5789.html),
  §2.2 (error handling and status codes) and §3.1 (`Accept-Patch`).

Not verified:

- RFC 5789 lists `409` for "conflicting state" in general terms; mapping a
  failed `test` operation specifically to `409` is a reasonable reading, not a
  sentence in either RFC. Some servers use `422` for it instead.
- Telling the client which operation index failed is advice, not a requirement
  of either RFC; neither defines an error body format.
- RFC 5789 references RFC 2616 and RFC 4918 for status codes; the current HTTP
  semantics document (RFC 9110) was not re-read for this file.
