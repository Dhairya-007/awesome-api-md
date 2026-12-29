# API.md — The `Idempotency-Key` header (IETF draft)

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will make `POST` and `PATCH` safe to retry, using the header
> the IETF HTTPAPI working group is standardizing rather than a vendor's
> variant of it.
>
> **Status: work in progress.** This follows
> `draft-ietf-httpapi-idempotency-key-header-09` (21 November 2026), an active
> working-group Internet-Draft, not an RFC. Status codes and wording may change
> before publication. Re-check the draft before you freeze a contract.
>
> **Pick this when** clients retry non-idempotent requests over unreliable
> networks — payments, orders, provisioning — and you want the convention that
> Stripe, Adyen and others already share, written down neutrally.
>
> **Do not pick it when** every write is already a `PUT` or `DELETE`: those are
> idempotent by definition ([RFC 9110](../rfc9110/API.md)). Pair this file with
> a provider file for everything except retries.

## Identity in one line

One client-chosen String header per non-idempotent request; the server
remembers the key and its outcome, replays on retry, and answers `400`, `422`
or `409` when the client misuses it.

---

## Rules

### The header

- `Idempotency-Key` is an Item Structured Header Field; "its value MUST be a
  String" (§2.1). So the value is **quoted**:

  ```http
  POST /orders HTTP/1.1
  Idempotency-Key: "8e03978e-40d5-43e8-bc93-6894a57f9324"
  Content-Type: application/json
  ```

- It is for non-idempotent methods. The draft's motivation is `POST` and
  `PATCH` (§1); it does not list methods normatively.
- The field is registered as permanent in the HTTP Field Name Registry by the
  draft (§3.1). Use exactly this name, not `X-Idempotency-Key`.

### Keys

- A key "MUST be unique and MUST NOT be reused with another request with a
  different request payload" (§2.2).
- Keys are opaque. "It is RECOMMENDED that a UUID or a similar random
  identifier be used" (§2.2).
- Do not build keys from guessable parts. The draft calls out structured keys
  like `tenant-4821:1007` as predictable (§2.2), and low-entropy keys let an
  attacker fetch someone else's cached response (§5).
- By default two keys match only on exact value. A resource may define its own
  uniqueness scope, for example per account; if it does, document it (§2.2).

### Fingerprints

- A resource MAY compute a fingerprint of the request payload and store it with
  the key, and SHOULD document how (§2.4). A checksum of the body, selected
  fields, or a request signature all qualify.
- Same key, same fingerprint: a retry. Same key, different fingerprint: fail
  it, and do **not** return the original result (§2.4, §2.7).
- Without fingerprints, a reused key is treated as a retry even if the payload
  differs. Fingerprint, unless you have a reason not to.

### Server behaviour

| Situation | Response |
|---|---|
| First request with a key | Process normally (SHOULD, §2.6) |
| Retry after the first completed | The same outcome as the first (SHOULD, §2.6) |
| Retry while the first is still running | `409 Conflict` (SHOULD, §2.6, §2.7) |
| Key required but missing | `400 Bad Request` (SHOULD, §2.7) |
| Key reused with a different payload | `422 Unprocessable Content` (SHOULD, §2.7) |

- Clients must correct the request before retrying a `400` or `422`; a `409`
  needs no correction, only a later retry (§2.7).
- Every other error (`401`, `403`, `429`, `5xx`) follows your own
  documentation (SHOULD, §2.7).

### Errors

The draft's examples use [RFC 9457](../rfc9457/API.md) problem details. The
type URI and titles below are the draft's **examples**, not registered values;
substitute your own.

```http
HTTP/1.1 422 Unprocessable Content
Content-Type: application/problem+json

{
  "type": "https://developer.example.com/idempotency",
  "title": "Idempotency-Key is already used"
}
```

Instead of a body, the draft also shows pointing at documentation with a
`Link` header:

```http
Link: <https://developer.example.com/idempotency>; rel="describedby"; type="text/html"
```

### Expiry and documentation

- Time-based expiry is allowed (MAY), and the resource SHOULD define and
  publish an expiration policy (§2.3). The draft sets no duration.
- Document your idempotency behaviour, including expiry and fingerprinting
  (SHOULD, §2.5.2). Draft 09 relaxed this from MUST to SHOULD.

### Security

- Validate the key's format before using it to look up anything (§5).
- Store keys under a composite cache key that includes something only the
  server knows about the caller, such as the authenticated client ID, so one
  client cannot replay into another's results (§5).

---

## Recognisable markers

1. `Idempotency-Key: "<uuid>"` on `POST` and `PATCH`, quoted as a String.
2. A stored fingerprint per key.
3. `409` for a concurrent duplicate, `422` for a reused key with new payload.
4. `400` when an operation that requires a key receives none.
5. A published expiry window for keys.

---

## Do not copy

- **Unquoted values.** The draft defines a Structured Field String, so a bare
  `Idempotency-Key: abc123` is not a valid String. Send and expect quotes.
- **Vendor header names.** The draft's §4.1 lists services that do the same job
  with `PayPal-Request-Id` or a body property. A header standardized under one
  name beats several under different ones.
- **Replaying for a different payload.** Serving the stored response to a
  request that is not the stored request hides a client bug. Fingerprint and
  fail with `422`.
- **Treating the key as authorization.** The key only deduplicates. Scope it to
  the authenticated caller.
- **Citing the draft as an RFC.** It is draft 09 and still in the working
  group. Say so in your own documentation.

---

## Sources

IETF HTTPAPI working group, read 2026-12-29:
[datatracker page for draft-ietf-httpapi-idempotency-key-header](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/)
(current version -09, 21 November 2026; WG document, Standards Track intended,
expires 25 May 2027) ·
[draft -09 full text](https://datatracker.ietf.org/doc/html/draft-ietf-httpapi-idempotency-key-header-09).
Section numbers above are to -09.

Not verified: the draft examples were read as summarised, so the error example
above keeps only the `type` and `title` it shows; how implementations
listed in §4 handle quoting was not checked; whether the status codes survive to
the final RFC is unknowable today.
