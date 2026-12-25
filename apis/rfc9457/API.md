# API.md — RFC 9457 problem details

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will return errors in the IETF standard format instead of a
> shape invented for your API.
>
> **Pick this when** you would rather adopt an error format than design one —
> which is most of the time. It is the only entry here that is a standard
> rather than one company's house style, so a client library, a gateway or a
> test tool can understand your errors without reading your documentation.
>
> **Pair it with** any other file in this repo. The other five cover naming,
> pagination, versioning and rate limits and each invents its own error body.
> This replaces that one part.

## Identity in one line

`application/problem+json`, five optional members, a URI as the stable
identifier of the problem type, and extensions for everything specific to you.

---

## Rules

### The media type

- Serialize problems as `application/problem+json`. Set that as the
  `Content-Type` on the error response, not `application/json`.
- There is an XML equivalent, `application/problem+xml`, defined in Appendix B.
  Use it only if your API is already XML.
- You may send `application/problem+json` even when the client did not list it
  in `Accept`. HTTP permits it and the RFC calls it out explicitly.

### The five members

None of them is required. The RFC labels no member REQUIRED and its own JSON
Schema in Appendix A has no `required` list. Send what you can say honestly.

| Member | Type | Meaning |
|---|---|---|
| `type` | string, URI reference | **The identifier of the problem type.** Defaults to `about:blank` when absent. |
| `status` | number | The HTTP status code for this occurrence. Advisory. |
| `title` | string | A short human-readable summary **of the type**, not of this occurrence. |
| `detail` | string | A human-readable explanation **of this occurrence**. |
| `instance` | string, URI reference | Identifies this specific occurrence. |

```jsonc
// 403, Content-Type: application/problem+json
{
  "type": "https://example.com/probs/out-of-credit",
  "title": "You do not have enough credit.",
  "detail": "Your current balance is 30, but that costs 50.",
  "instance": "/account/12345/msgs/abc",
  "balance": 30,
  "accounts": ["/account/12345", "/account/67890"]
}
```

`balance` and `accounts` are extensions. Note the example omits `status`.

### `type` is the contract

This is the member that matters, and the one people get wrong.

- It is a **URI reference**. Relative is allowed; absolute is RECOMMENDED.
- **It does not have to resolve.** A `tag:` URI or any other non-resolvable URI
  is explicitly allowed. Resolvable ones are encouraged, and a problem type URI
  SHOULD resolve to HTML documentation if it is a locator.
- Consumers **MUST** use `type` as the problem type's primary identifier. So:
  branch on `type`, never on `title` or `detail`.
- Consumers **SHOULD NOT** automatically dereference it. It is an identifier
  that happens to be a URL, not a lookup. Developer tooling is the exception.
- Absent means `about:blank`, which means "see the HTTP status code." Use that
  deliberately for errors that the status already fully explains — a plain
  `404` needs no bespoke type — rather than inventing a type per status.

### `title` and `detail` are for humans

- `title` describes **the type** and SHOULD NOT change between occurrences,
  except for localization. It exists so someone reading a log offline, who
  cannot resolve the type URI, still knows what happened.
- `detail` describes **this occurrence**, and should "focus on helping the
  client correct the problem, rather than giving debugging information."
- Consumers **SHOULD NOT** parse `detail`. If a client needs a value out of it,
  that value belongs in an extension member. This is the rule that keeps your
  prose editable: the moment a client regexes `detail`, your error message is
  API surface.

### `status`, and the trap in it

- If you send it, **you MUST use the same code in the actual HTTP response.**
- It is advisory, and duplicated, and the RFC's own security section notes the
  risk: the two can disagree because an intermediary changed the status, and
  "precedence is not clear."
- Its one real use is recovering the original code after a proxy rewrote it.
- If you are not solving that problem, consider omitting it. The RFC's primary
  example does.

### `instance`

- A URI reference identifying this one occurrence — a log entry, a request ID
  path, a support URL.
- If it dereferences, the problem details object SHOULD be fetchable from it.
  If not, it is an opaque unique identifier for the occurrence.
- Absolute URIs are RECOMMENDED; relative resolves against the base URI.
- This is the standard's version of Stripe's `request_log_url`, and the same
  advice applies: it turns "it failed" into a conversation that starts with
  evidence.

### Extensions

- Problem type definitions **MAY** add members. That is where everything
  specific to your API goes: which field was invalid, how long to wait, what
  the balance was.
- Names **SHOULD** start with a letter, **SHOULD** use only letters, digits and
  `_`, and **SHOULD** be three characters or longer.
- Clients **MUST ignore extensions they do not recognize.** So adding one is
  not a breaking change — which is what makes this format safe to evolve.
- A member whose value is the wrong type **MUST be ignored**, as if absent.

### Multiple problems

Read this before reaching for an `errors` array.

- The RFC does **not** define `errors` as a standard member. It appears only as
  an illustrative extension of a "fictional problem type": an array of objects
  each carrying `detail` and a JSON Pointer in `pointer`.

  ```jsonc
  // 422 — an example of the pattern, not a standard member
  {
    "type": "https://example.net/validation-error",
    "title": "Your request is not valid.",
    "errors": [
      { "detail": "must be a positive integer", "pointer": "#/age" },
      { "detail": "must be 'ui' or 'ux'", "pointer": "#/profile/type" }
    ]
  }
  ```

- When problems do not share a type, the RFC **RECOMMENDS representing the most
  relevant or urgent one** rather than all of them. Batch problem types that mix
  disparate problems "do not map well into HTTP semantics."
- So: one problem per response unless your problem type is specifically designed
  for several of the *same* kind, as validation is.

### Defining a problem type

The RFC says a new problem type definition **MUST** document three things:

1. The type URI.
2. A title.
3. The HTTP status code to use with it.

A `Retry-After` may also be specified. Write these down somewhere a person can
read, and have the type URI point there.

### The registry

- RFC 9457 created an IANA **HTTP Problem Types** registry for widely used
  types, under a Specification Required policy.
- Vendor-, application- and deployment-specific types **cannot** be registered.
  Yours almost certainly belongs under your own domain.
- Only `about:blank` is registered by the RFC itself.

---

## Recognisable markers

1. `Content-Type: application/problem+json` on error responses.
2. A `type` URI as the thing clients branch on.
3. `title` constant per type, `detail` varying per occurrence.
4. Domain-specific data in extension members rather than inside the message.
5. One problem per response, not a bag of them.

---

## Do not copy

The standard is sound. These are the ways people misapply it.

- **Parsing `detail`.** The RFC says not to, and the moment a client does, your
  error wording is frozen. Put the value in an extension.
- **Sending `status` and then disagreeing with it.** If you cannot guarantee
  the body matches the status line through every proxy, omit the member.
- **A type URI that must be fetched.** Consumers SHOULD NOT dereference
  automatically. If your client needs documentation at runtime, your error is
  underspecified.
- **Inventing a type per HTTP status.** `about:blank` already means "the status
  says it." A type is for a problem the status cannot express.
- **Putting a stack trace in `detail` or behind `instance`.** The RFC's security
  section is explicit: problem details "are not a debugging tool for the
  underlying implementation," and generators are encouraged to avoid exposing
  implementation details. Everything in an error body is readable by whoever
  provoked the error, including someone probing you.
- **Treating `errors` as standard.** It is an example in the RFC, not a defined
  member. Use the shape if it suits you, and document it as your extension.

---

## Sources

[RFC 9457, Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457.html),
July 2023, Standards Track, obsoletes RFC 7807. Read in full 2026-12-25.
Section references above are to that document.

Changes from RFC 7807, per its own Appendix D, are exactly three: the problem
type registry (§4.2), clarified handling of multiple problems (§3), and
guidance for non-dereferenceable type URIs (§3.1.1).

Not verified: the current contents of the IANA registry (not fetched), and the
verbatim text of RFC 7807.
