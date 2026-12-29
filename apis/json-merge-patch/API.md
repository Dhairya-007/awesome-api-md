# API.md — RFC 7396 JSON Merge Patch

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will implement partial updates as "send the fields you want
> to change, `null` the ones you want gone," in the IETF standard format.
>
> **Pick this style when** your resources are mostly objects, your clients
> mostly set or clear named fields, and you want the `PATCH` body to look like
> the resource itself. It is the least ceremony a standard partial update can
> have.
>
> **Do not pick it when** a field can legitimately hold `null`, or when clients
> need to edit arrays element by element. Merge patch cannot express either.
> Use JSON Patch (RFC 6902, `apis/json-patch`) for those resources.
>
> **Pair it with** any naming and pagination style in this repo. It replaces
> only the body of `PATCH`.

## Identity in one line

`application/merge-patch+json`: a partial copy of the resource where present
means set, `null` means delete, and everything absent is left alone.

---

## Rules

### The media type and the method

- Accept the body on `PATCH` with
  `Content-Type: application/merge-patch+json`. The media type is what tells
  the server to merge rather than replace.
- Advertise it with `Accept-Patch: application/merge-patch+json` on `OPTIONS`
  (RFC 5789 §3.1). If you also support JSON Patch, list both; the client picks
  by `Content-Type`.
- A request in an unsupported patch format gets `415` with `Accept-Patch`
  (RFC 5789 §2.2).

```http
PATCH /my/resource HTTP/1.1
Content-Type: application/merge-patch+json

{
  "title": "Hello!",
  "phoneNumber": "+01-123-456-7890",
  "author": { "familyName": null },
  "tags": [ "example" ]
}
```

Applied to `{"title":"Goodbye!","author":{"givenName":"John","familyName":"Doe"},"tags":["example","sample"],"content":"This will be unchanged"}`,
that changes `title`, adds `phoneNumber`, removes `author.familyName`, replaces
`tags` wholesale and leaves `content` alone (RFC 7396 §3).

### The algorithm — implement exactly this

RFC 7396 §2 defines the semantics as a function. Implement it, not an
approximation of it:

```text
define MergePatch(Target, Patch):
  if Patch is an Object:
    if Target is not an Object:
      Target = {}            # ignore the contents, start from an empty object
    for each Name/Value pair in Patch:
      if Value is null:
        if Name exists in Target:
          remove the Name/Value pair from Target
      else:
        Target[Name] = MergePatch(Target[Name], Value)
    return Target
  else:
    return Patch
```

What falls out of it, and what your server must therefore do:

- **Absent member: untouched.** Only the members a client sends are considered.
- **Member with a value: set**, recursively if both sides are objects.
- **Member with `null`: removed.** Removing a member that is not there is not
  an error; it is a no-op.
- **Arrays are replaced whole.** There is no way to change one element; the
  client sends the complete new array.
- **A non-object patch replaces the entire target.** `PATCH` with body `[1,2]`
  or `"x"` or `null` replaces the document with that value.
- **An object patch onto a non-object target** discards the target and starts
  from `{}`.

The worked cases from Appendix A, to test your implementation against:

| Original | Patch | Result |
|---|---|---|
| `{"a":"b"}` | `{"a":"c"}` | `{"a":"c"}` |
| `{"a":"b"}` | `{"b":"c"}` | `{"a":"b","b":"c"}` |
| `{"a":"b"}` | `{"a":null}` | `{}` |
| `{"a":["b"]}` | `{"a":"c"}` | `{"a":"c"}` |
| `{"a":"c"}` | `{"a":["b"]}` | `{"a":["b"]}` |
| `{"a":{"b":"c"}}` | `{"a":{"b":"d","c":null}}` | `{"a":{"b":"d"}}` |
| `{"a":[{"b":"c"}]}` | `{"a":[1]}` | `{"a":[1]}` |
| `["a","b"]` | `["c","d"]` | `["c","d"]` |
| `{"a":"b"}` | `["c"]` | `["c"]` |
| `{"a":"foo"}` | `null` | `null` |
| `{"a":"foo"}` | `"bar"` | `"bar"` |
| `{"e":null}` | `{"a":1}` | `{"e":null,"a":1}` |
| `[1,2]` | `{"a":"b","c":null}` | `{"a":"b"}` |
| `{}` | `{"a":{"bb":{"ccc":null}}}` | `{"a":{"bb":{}}}` |

The last row matters: a `null` nested inside a member that did not exist still
creates the empty parent objects.

### Design the resource for it

- **Do not use `null` as a meaningful stored value** in any resource you let
  clients merge-patch. The RFC says the format suits documents that "do not
  make use of explicit null values." A client cannot set a field to `null`;
  it can only delete it.
- **Model collections a client edits piecemeal as objects keyed by ID**, not
  as arrays. `{"labels": {"env": "prod"}}` can be merged one key at a time;
  `{"labels": ["env=prod"]}` cannot.
- **Keep arrays for values that are always replaced together** — a list of
  tags, an ordered list of steps.

### Authorization and validation

- The server decides what the merge means. RFC 7396 §5: it is "the server's
  responsibility to determine the appropriateness of any given change as well
  as the user agent's authorization to request such changes."
- So: compute the merged document, then validate the **result** against the
  resource's schema, and check permission for every member that actually
  changed. A client that sends `{"role": "admin"}` is asking for a change, not
  making one.
- Return `422` when the merged result would be invalid, `409` when it cannot
  be applied to the current state, `412` when an `If-Match` fails, and `400`
  when the body is not JSON (RFC 5789 §2.2).
- Merge patch has no `test` operation. For optimistic concurrency, require
  `If-Match` with the `ETag` the client last read.

---

## Recognisable markers

1. `Content-Type: application/merge-patch+json` on `PATCH`.
2. A body that is a fragment of the resource itself.
3. `"field": null` as the way to delete a field.
4. Arrays always sent in full.
5. `If-Match` for concurrency, since the format has no guard of its own.

---

## Do not copy

- **Calling it merge patch and using `application/json`.** Many APIs accept a
  partial object on `PATCH` with `application/json` and their own rules for
  `null`. That is not RFC 7396 and clients cannot rely on it. Use the media
  type, and the algorithm exactly.
- **Treating `null` as "no change."** Some frameworks drop `null` members when
  deserialising, which silently turns "delete this" into "leave it." Keep the
  difference between absent and `null` all the way to the merge.
- **Deep-merging arrays.** Index-wise or concatenating array merges are what
  people expect and what the RFC explicitly does not do. If clients need them,
  that resource wants JSON Patch.
- **Strategic or annotated merge variants.** Per-field merge keys that change
  how arrays combine are useful inside one ecosystem and unreadable outside
  it. If you need them, you need JSON Patch.
- **Citing RFC 7386.** It is obsoleted by RFC 7396; cite the latter.

---

## Sources

Read 2026-12-29:

- [RFC 7396, JSON Merge Patch](https://www.rfc-editor.org/rfc/rfc7396.html),
  October 2014, Standards Track, obsoletes RFC 7386 — §1 (introduction and
  first example), §2 (the `MergePatch` pseudocode and its consequences), §3
  (worked example), §4 (media type), §5 (security), Appendix A (test cases).
- [RFC 5789, PATCH Method for HTTP](https://www.rfc-editor.org/rfc/rfc5789.html),
  §2.2 (error handling) and §3.1 (`Accept-Patch`).

Not verified:

- The Appendix A table above was checked row by row against the fetched RFC
  text; it was not run against an implementation.
- The status-code mapping is RFC 5789's general guidance for `PATCH`; RFC 7396
  itself defines no error codes or error body.
- The modelling advice (keyed objects instead of arrays) is a consequence of
  the algorithm, not a sentence in the RFC.
