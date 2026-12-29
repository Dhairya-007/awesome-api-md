# API.md — RFC 9421 HTTP Message Signatures

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will sign and verify HTTP requests and responses with the
> IETF standard, instead of a vendor scheme or a home-made HMAC over the body.
>
> **Pick this when** a message must stay attributable and tamper-evident across
> proxies and queues, when you sign webhooks or server-to-server calls with
> asymmetric keys, or when you want one signature scheme that works for
> requests and responses alike.
>
> **Do not pick it when** TLS plus a bearer token is enough, or when you are
> already committed to AWS's scheme ([aws-sigv4](../aws-sigv4/API.md)) or to
> [Standard Webhooks](../standard-webhooks/API.md). RFC 9421 is a toolkit: you
> still have to write a profile that says what is covered.

## Identity in one line

Two dictionary headers, `Signature-Input` and `Signature`, a labelled list of
covered components, derived `@` components for the request line, and a
signature base the verifier rebuilds byte for byte.

---

## Rules

### Write the profile first

RFC 9421 does not decide what to sign. §1.4 says an application using it must
specify, at minimum:

- which component identifiers and signature parameters are **required**;
- how the key is retrieved (usually from `keyid`);
- which algorithms are allowed, and how the algorithm is determined for a key;
- how the derivation context is found, for example the external hostname
  behind a proxy;
- what error responses mean an invalid signature, a bad key, or a stale
  timestamp.

Put that profile in your API documentation. A verifier MUST fail any signature
that does not meet it (§3.2.1).

### The two headers

Both are Structured Field **Dictionaries** keyed by a label (§4.1, §4.2). The
label in `Signature-Input` and `Signature` must match.

```http
Signature-Input: sig1=("@method" "@authority" "@path" "content-digest" "content-length" "content-type");created=1618884473;keyid="test-key-rsa-pss"
Signature: sig1=:<base64 signature bytes>:
```

- `Signature-Input` maps the label to an inner list of covered components plus
  signature parameters.
- `Signature` maps the label to a Byte Sequence: base64 between colons.
- Send both as headers, not trailers (§4.1, §4.2 recommend this).
- Several signatures can travel together under distinct labels (§4.3). A proxy
  that rewrites `Host` can verify the client's `sig1` and add its own
  `proxy_sig` covering the new authority and `Forwarded`.

### Cover derived components, not their header shadows

Derived components start with `@` (§2.2):

| Component | Value |
|---|---|
| `@method` | The method, case preserved |
| `@target-uri` | The full target URI |
| `@authority` | Lowercased host, default port omitted |
| `@scheme` | Lowercased scheme |
| `@path` | Absolute path, no query; empty becomes `/` |
| `@query` | Query including the leading `?`; no query is `?` alone |
| `@query-param` | One named parameter, with `;name="..."` |
| `@status` | The three-digit status, responses only |
| `@request-target` | The request-target as sent |

- Cover `@authority`, not `Host` (§2.2.3, §7.2.4).
- Prefer the `created` parameter to covering the `Date` header (§7.2.4).
- Avoid `@request-target` when HTTP versions other than 1.1 may be in play
  (§2.2.5).
- `@query-param` MUST NOT be used for a name that occurs more than once;
  cover `@query` instead (§2.2.8).
- `@status` MUST NOT appear in a request signature (§2.2.9).
- HTTP field names are lowercased in the component list: `"content-type"`.

### Component parameters

- `;sf` re-serializes a Structured Field strictly, so formatting differences
  between hops do not break the signature (§2.1.1).
- `;key="a"` covers one member of a Dictionary field (§2.1.2).
- `;bs` wraps each field line as a Byte Sequence, for fields unsafe to combine
  (§2.1.3). Incompatible with `sf` and `key`.
- `;tr` takes the value from trailers (§2.1.4).
- `;req` in a response signature covers a component **of the request** that
  triggered it, binding the two (§2.4). It MUST NOT be used in a request
  signature.

### Signature parameters

| Parameter | Type | Use |
|---|---|---|
| `created` | Integer, Unix seconds | RECOMMENDED; enforce a maximum age |
| `expires` | Integer, Unix seconds | Optional hard expiry |
| `nonce` | String | Unique per signature; for replay detection |
| `alg` | String | From the HTTP Signature Algorithms registry |
| `keyid` | String | Identifies the key |
| `tag` | String | Names the application profile |

Use `tag` to name the application profile a signature follows, and have the
verifier require the value it expects.

### Build the signature base exactly

For each covered component, in order (§2.5):

1. The component identifier as serialized, a colon, a space, the value.
2. A single `\n`.

Then the mandatory last line, `"@signature-params": ` followed by the same
inner list and parameters as in `Signature-Input`, with **no trailing
newline**. Duplicate components are an error. The base must be ASCII.

```text
"@method": POST
"@authority": example.com
"@path": /foo
"content-digest": sha-512=:WZDPaVn/7XgHaAy8pmojAkGWoRx2UFChF41A2svX+TaPm+AbwAgBWnrIiYllu7BNNyealdVLvRwEmTHWXvJwew==:
"content-length": 18
"content-type": application/json
"@signature-params": ("@method" "@authority" "@path" "content-digest" "content-length" "content-type");created=1618884473;keyid="test-key-rsa-pss"
```

The order of components MUST NOT change for the life of the signature, and
`@signature-params` MUST NOT be listed as a covered component (§3.1).

### Sign the body through `Content-Digest`

RFC 9421 does not hash content itself (§1, §7.2.8). Require a
`Content-Digest` header on any message with a body, and require it to be
covered, as the example above does.

### Algorithms

Registered identifiers (§3.3), interpreted as whole strings (§6.2):
`rsa-pss-sha512`, `rsa-v1_5-sha256`, `hmac-sha256`, `ecdsa-p256-sha256`,
`ecdsa-p384-sha384`, `ed25519`. JWS algorithms may also be used, never `none`
(§3.3.7).

- **Fix the algorithm per key in configuration.** If the algorithm is given in
  more than one place, they MUST agree (§3.2). Do not let `alg` in the message
  choose it.
- RSA-PSS and ECDSA signatures are non-deterministic; verify with the verify
  function, never by comparing bytes (§7.3.5).

### Verify in this order

1. Parse both headers; pick the label your policy requires; fail if absent.
2. Check the signature meets this RFC and your profile (required components,
   age, nonce).
3. Resolve `keyid` to a key you already trust; an unknown key fails.
4. Determine the algorithm from configuration or the key.
5. Rebuild the base from the message you received and verify.

### Ask for what you need

`Accept-Signature` (§5) lets a party request a signature on the next message,
with the components and parameters it wants, including a fresh `nonce`. The
responder MAY ignore requests that do not fit its policy.

---

## Recognisable markers

1. `Signature-Input: sig1=(...)` beside `Signature: sig1=:...:`.
2. `"@method" "@authority" "@path"` in the covered list.
3. `content-digest` covered on every message with a body.
4. `created` and `keyid` parameters; `alg` pinned by key.
5. Response signatures binding the request with `;req`.

---

## Do not copy

- **`rsa-v1_5-sha256` for new keys.** It is registered for compatibility. The
  RFC's downgrade discussion says a verifier may need to reject keys using "the
  weaker RSA 1.5 specification" (§7.3.6). Use `ed25519`, `ecdsa-p256-sha256` or
  `rsa-pss-sha512`.
- **Signing the `Signature` header of a previous hop.** "Signatures of
  signatures do not provide transitive coverage" (§2.4); including the client's
  `Signature` in a proxy signature is NOT RECOMMENDED (§4.3). Cover the
  components themselves.
- **Covering `Host` and `Date`.** Use `@authority` and `created`.
- **A profile that requires nothing.** A signature over `("@method")` alone is
  valid and nearly worthless. Under-coverage is the first security
  consideration listed (§7.2.1).

---

## Sources

[RFC 9421, HTTP Message Signatures](https://www.rfc-editor.org/rfc/rfc9421.html),
February 2024, Standards Track. Read 2026-12-29: §1–§6 and §7.1–§7.4. Section
numbers above are to that document.

Not verified: §7.5 (HTTP processing and canonicalization attacks) and
Appendix B (test vectors) were not read, so the full signature value for the
example above is omitted; RFC 9530
(`Content-Digest`) itself was not read.
