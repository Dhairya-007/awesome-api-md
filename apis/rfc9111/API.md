# API.md — RFC 9111 HTTP caching

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will make deliberate caching decisions instead of pasting
> `Cache-Control: no-cache` and hoping.
>
> **Pick this when** anything sits between you and your clients — a CDN, a
> reverse proxy, a browser, an SDK cache. Which is always. This is the one file
> here that applies to every API regardless of style.
>
> **Pair it with** any other file. Caching is orthogonal to naming, pagination
> and versioning, and none of the other styles specify it.

## Identity in one line

Freshness, validation and invalidation as defined by the standard, so that
every cache between you and your client does what you intended rather than what
it guessed.

---

## Rules

### `no-cache` is not `no-store`

The most confused pair in HTTP, and the one to get right first.

| Directive | Meaning |
|---|---|
| `no-cache` | **May be stored.** Must not be reused to satisfy any request without forwarding it for validation and getting a successful response. |
| `no-store` | **Must not be stored at all**, in any cache, private or shared — neither the request nor the response. |

So `no-cache` means "cache it, but check with me every time", which is what
people usually want. `no-store` means "do not keep this anywhere", which is
what you want for a response containing someone's bank balance.

The RFC is also blunt that `no-store` "is not a reliable or sufficient
mechanism for ensuring privacy." It is a request, not an enforcement.

### What gets stored at all

A cache must not store a response unless, among other conditions:

- `no-store` is absent.
- For a shared cache, `private` is absent.
- For a shared cache, either the request has no `Authorization` header, or a
  directive explicitly permits shared storage (see below).
- The response carries **at least one** of: `public`, `private` (private caches
  only), an `Expires` header, `max-age`, `s-maxage` (shared), a permitting
  extension, or a status code defined as heuristically cacheable.

That last clause is why a response with no cache headers at all can still be
cached. **If you do not want something cached, say so.** Silence is not a
refusal.

### The response directives, precisely

- **`max-age=N`** — stale once its age exceeds N seconds.
- **`s-maxage=N`** — for shared caches only, and it **overrides both `max-age`
  and `Expires`**. It also forbids a shared cache reusing the response once
  stale without successful validation, and permits shared caching of an
  `Authorization`-bearing response.
- **`private`** — a shared cache must not store it; a private cache may. The RFC
  warns this "only controls where the response can be stored; it cannot ensure
  the privacy of the message content."
- **`public`** — may be stored even where otherwise prohibited, and lets a
  shared cache reuse a response to an authenticated request. With no explicit
  freshness, a `public` response is heuristically cacheable.
- **`must-revalidate`** — once stale, must not be reused without successful
  origin validation, and **"a cache MUST NOT ignore"** it. If the cache is
  disconnected it must generate an error, and "SHOULD be 504 (Gateway
  Timeout)". Use it "if and only if failure to validate a request could cause
  incorrect operation, such as a silently unexecuted financial transaction."
- **`proxy-revalidate`** — the same, but not for private caches. On its own it
  does not make a response cacheable.
- **`must-understand`** — only caches that understand the status code may store
  it. Should be sent with `no-store`, which such a cache then ignores.
- **`no-transform`** — intermediaries must not alter the content.

Generate the token form, not the quoted-string form: `max-age=600`, never
`max-age="600"`.

### Freshness, in precedence order

```
response_is_fresh = (freshness_lifetime > current_age)
```

The lifetime is the **first match** of:

1. `s-maxage`, if the cache is shared.
2. `max-age`.
3. `Expires` minus `Date`.
4. No explicit expiration — heuristics may apply.

So **`max-age` beats `Expires`**: a recipient must ignore `Expires` when
`max-age` is present. Send one. If you send `Expires` at all, note that "a
cache recipient MUST interpret invalid date formats, especially the value `0`,
as representing a time in the past."

Set `Age` on anything served from storage. On conflicting or duplicated
directives, the most restrictive should win.

### Heuristics, and why you should pre-empt them

- A cache **must not** use heuristics when explicit expiration is present.
- Absent it, a cache **may** invent a lifetime. The typical heuristic: a
  fraction of the time since `Last-Modified`, and "a typical setting of this
  fraction might be 10%."
- The old rule that query-string URLs are uncacheable is "not widely
  implemented". Origins "are encouraged to send explicit directives".

In other words: ship no cache headers and something downstream will pick a
lifetime for you, possibly measured in days. Always be explicit.

### Validation

- Send **`ETag`** and, in most cases, `Last-Modified` too — the RFC notes "in
  most cases, both validators are generated" for older intermediaries.
- A cache **must** send entity tags it holds (`If-None-Match`) and **should**
  send `Last-Modified` (`If-Modified-Since`).
- **`If-None-Match` takes precedence over `If-Modified-Since`.**
- A `304` lets the cache update and reuse the stored response; a full `200`
  replaces it.
- Freshening a stored response from a `304` requires **strong validators** to
  match. If none of the stored responses shares a strong validator with the
  `304`, "the cache MUST NOT use the new response to update any stored
  responses."

### `Vary`, and its hazard

- A stored response cannot be reused unless **every** request header named in
  `Vary` matches.
- **`Vary: *` always fails to match**, so the response is never reusable without
  revalidation.
- An absent header matches only an absent header.
- The hazard: the RFC notes "some resources mistakenly omit the Vary header
  field from their default response." If your response depends on `Accept`,
  `Accept-Language`, `Accept-Encoding` or an auth header and you do not say so,
  a shared cache will serve one client's variant to another. **If content
  negotiation affects the body, `Vary` is mandatory in practice.**

### Invalidation is local, not global

- A cache **must** invalidate the target URI on a non-error response to an
  unsafe method. Non-error means `2xx` or `3xx`.
- `Location` and `Content-Location` URIs may also be invalidated, but must not
  be if their origin differs from the target's.
- **The scope is the path the request travelled.** "A state-changing request
  would only invalidate responses in the caches it travels through."

So a `POST` through one CDN POP does not clear another POP, and does not clear a
cache the request never passed through. Do not design a flow that depends on
write-invalidates-read unless you control every hop.

### Authenticated responses in shared caches

A shared cache must not reuse a response to a request bearing `Authorization`
unless the response carries a directive permitting it. Per the RFC, those are
**`must-revalidate`**, **`public`** and **`s-maxage`**.

This is the trap behind most accidental data leaks through a CDN: add `public`
to an authenticated endpoint and a shared cache may now serve one user's
response to the next. If you want per-user caching, use `private`.

### What this RFC does *not* define

Be careful what you attribute to it:

- **`immutable`** is not in RFC 9111.
- **`stale-while-revalidate`** and **`stale-if-error`** are not either; 9111
  only mentions "extension directives such as those defined in [RFC5861]".
- The list of heuristically cacheable **status codes** lives in RFC 9110.
- The **`W/` weak-ETag syntax** is RFC 9110 as well; 9111 uses the terms
  "strong validator" and "weak validator" without defining the syntax.
- **`Warning` is obsoleted** by this document, and `Pragma` is deprecated.
  `Pragma: no-cache` does not substitute for `Cache-Control: no-cache` in a
  response.

---

## Recognisable markers

1. Explicit `Cache-Control` on every response, never silence.
2. `private` on anything user-specific, `no-store` on anything secret.
3. `ETag` on every `GET`, and `304` honoured on `If-None-Match`.
4. `Vary` on every negotiated response.
5. `s-maxage` where shared and private caches should differ.

---

## Do not copy

These are the mistakes this file exists to prevent, rather than mistakes in the
RFC.

- **`no-cache` when you meant `no-store`.** The response is still written to
  disk on every machine in the path.
- **`public` on an authenticated endpoint.** It is exactly the directive that
  permits a shared cache to serve one user's response to another.
- **Omitting `Vary` on a negotiated response.** The default behaviour is to
  serve whichever variant arrived first to everyone.
- **Relying on invalidation.** It reaches only the caches the unsafe request
  passed through. Treat it as a bonus, not a mechanism.
- **Sending both `Expires` and `max-age`.** `Expires` is ignored, so it is
  either noise or a lie.
- **Assuming no headers means no caching.** A response with a cacheable status
  and a `Last-Modified` is heuristically cacheable, commonly at 10% of its age.
- **`stale-while-revalidate` on the authority of this RFC.** It is RFC 5861.
  Widely supported, differently.

---

## Sources

[RFC 9111, HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111.html), June
2022, Standards Track, obsoletes RFC 7234. Read 2026-12-25.

Read verbatim and quoted above: the storage conditions (§3), authenticated
responses in shared caches (§3.5), `Vary` matching (§4.1), freshness and its
precedence order (§4.2–4.2.4), validation and `304` freshening (§4.3),
invalidation by unsafe methods (§4.4), the `Age` header (§5.1) and all
`Cache-Control` request and response directives (§5.2.1–5.2.3).

**Weaker provenance, flagged rather than dropped:** the directive registry
(§5.2.4), `Expires` (§5.3), `Pragma` (§5.4), the obsoleting of `Warning` (§5.5)
and the changes from RFC 7234 (Appendix B) came from a summary of sections not
read verbatim.

Not in this RFC, and deliberately not asserted here: the heuristically
cacheable status-code list and the `304` mandatory-header list (RFC 9110), the
`W/` weak-validator syntax (RFC 9110 §8.8), `stale-while-revalidate` and
`stale-if-error` (RFC 5861), and `immutable` (RFC 8246, not checked).
