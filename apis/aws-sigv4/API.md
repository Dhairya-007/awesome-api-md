# API.md — AWS Signature Version 4

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will authenticate requests by signing them rather than by
> presenting a bearer token.
>
> **Pick this when** a stolen credential must not be replayable, when requests
> cross untrusted intermediaries, or when you need to hand someone a
> time-limited URL that grants exactly one operation.
>
> **Do not pick it when** a bearer token over TLS is enough — which is most of
> the time. This is the most operationally expensive auth scheme in this repo,
> and every client author will get it wrong at least once.

## Identity in one line

A per-request HMAC over a canonicalised request, keyed by a signing key derived
from your secret, the date, the region and the service — so a captured request
proves nothing and expires.

---

## Rules

### Why sign rather than bear

A bearer token is a password: whoever holds it can do anything you can, for as
long as it lives. A signature covers *this request only*. Replay it and the
timestamp fails; change a byte and the hash fails; steal the header and you
have authorised exactly one call that already happened.

The derived key is the other half: it is scoped to one date, one region and one
service, so a leaked signing key cannot sign tomorrow's requests, or requests
to a different service.

### Step 1 — canonical request

Six parts joined by `\n`, in this order:

```
<HTTPMethod>\n
<CanonicalUri>\n
<CanonicalQueryString>\n
<CanonicalHeaders>\n
<SignedHeaders>\n
<HashedPayload>
```

- **CanonicalUri** — the URI-encoded absolute path from `/`. Empty becomes `/`.
  The `/` separators themselves are not encoded.
- **CanonicalQueryString** — URI-encode each name and value *individually*, then
  sort by name **after** encoding. A valueless parameter becomes `name=`.
- **CanonicalHeaders** — one `lowercase(name):trim(value)\n` per line, names
  sorted. Collapse runs of spaces to one, trim the ends, join multi-value
  headers with commas. Must include `host` (or `:authority` on HTTP/2) and
  every `x-amz-*` header.
- **SignedHeaders** — the same names, lowercase, sorted, `;`-separated:
  `host;x-amz-content-sha256;x-amz-date`. It tells the server which headers to
  include when it recomputes the signature.
- **HashedPayload** — `hex(sha256(body))`, lowercase. An empty body hashes the
  empty string.

**Canonicalisation is where every implementation breaks.** AWS defines its own
`UriEncode`: encode every byte except `A-Z a-z 0-9 - . _ ~`, space becomes
`%20` and **never** `+`, hex digits uppercase. The docs warn that your
platform's standard encoder probably does not match, and recommend writing your
own. If you design a signing scheme, say exactly this precisely, or your users
will debug mismatched signatures for a week.

### Step 2 — string to sign

```
AWS4-HMAC-SHA256\n
20220830T123600Z\n
20220830/us-east-1/ec2/aws4_request\n
<hex(sha256(canonical_request))>
```

- The timestamp is `YYYYMMDD'T'HHMMSS'Z'`, UTC, no milliseconds.
- The third line is the **credential scope**: `date/region/service/aws4_request`,
  all lowercase. It is what binds the signature to a narrow context.

### Step 3 — derive the key, then sign

```
DateKey              = HMAC-SHA256("AWS4" + SecretAccessKey, "20220830")
DateRegionKey        = HMAC-SHA256(DateKey, "us-east-1")
DateRegionServiceKey = HMAC-SHA256(DateRegionKey, "ec2")
SigningKey           = HMAC-SHA256(DateRegionServiceKey, "aws4_request")

signature            = hex(HMAC-SHA256(SigningKey, StringToSign))
```

Each step's output is the next step's *key*. The point: a signing key can be
handed to a subsystem that only ever talks to one service in one region on one
day, and it cannot be used for anything else.

### Step 4 — attach it

```
Authorization: AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20220830/us-east-1/ec2/aws4_request, SignedHeaders=host;x-amz-date, Signature=<64 hex chars>
```

One continuous string. No comma after the algorithm; commas between the three
elements.

### Required headers

- `Host` (or `:authority`). Always signed.
- `X-Amz-Date`. If absent, the server falls back to `Date`.
- `X-Amz-Content-Sha256` — required for S3; carries the payload hash.
- `X-Amz-Security-Token` for temporary credentials. **Where it goes varies by
  service** — some require it inside the canonical request, others only after
  the signature is computed. That inconsistency is a wart, not a model.
- `Content-Type`, if present, must be signed.

### Presigned URLs

Move the whole thing into the query string so a URL alone authorises one
operation:

```
?X-Amz-Algorithm=AWS4-HMAC-SHA256
&X-Amz-Credential=AKIA.../20220830/us-east-1/s3/aws4_request   (/ as %2F)
&X-Amz-Date=20220830T123600Z
&X-Amz-Expires=3600
&X-Amz-SignedHeaders=host
&X-Amz-Signature=<hex>
```

- `X-Amz-Expires` is in seconds: minimum `1`, maximum `604800` (seven days),
  because the signing key itself is only valid for seven days.
- This is how you grant "upload exactly this object, for the next hour" without
  issuing a credential.

### Clock skew

"In most cases, a request must reach AWS within five minutes of the time stamp
in the request." The timestamp is the replay defence — there is no nonce and no
server-side request log. A five-minute window is small enough to make capture
impractical and large enough to survive ordinary clock drift. If you build
this, publish your window.

### SigV4a, for multi-region

- Algorithm `AWS4-ECDSA-P256-SHA256`, asymmetric rather than HMAC.
- **No region in the credential scope** — `YYYYMMDD/service/aws4_request` — with
  the regions moved into an `X-Amz-Region-Set` header, wildcards allowed
  (`us-west-*`).
- The lesson generalises: when a credential must be valid across a set, take
  the set out of the scope string and name it explicitly in a signed header.

---

## Recognisable markers

1. `Authorization: AWS4-HMAC-SHA256 Credential=…, SignedHeaders=…, Signature=…`
2. A credential scope of `date/region/service/aws4_request`.
3. `X-Amz-Date` and `X-Amz-Content-Sha256` on every request.
4. A four-step HMAC key derivation starting from `"AWS4" + secret`.
5. Presigned URLs carrying `X-Amz-Signature` and `X-Amz-Expires`.

---

## Do not copy

- **Any of it, unless you need it.** TLS already provides integrity and
  confidentiality. SigV4 adds replay resistance, scoped keys and presigned
  URLs. If none of those is a requirement, a bearer token costs your users
  nothing and this costs them days.
- **A bespoke `UriEncode`.** AWS needs its own because it predates settled
  practice; you do not. If you must sign, sign over bytes you did not have to
  re-derive — a canonical JSON body hash, not a reconstructed query string.
- **`UNSIGNED-PAYLOAD`.** It exists so S3 can stream an upload without buffering
  it to hash first, and it removes the payload from the signature's coverage.
  The docs are also genuinely ambiguous here about whether the canonical
  request carries the literal string or its hash. An escape hatch that is both
  weaker and unclear is not a pattern.
- **Service-dependent placement of `X-Amz-Security-Token`.** "Check the
  documentation for each AWS service" is an admission. One rule, everywhere.
- **Expecting anyone to implement it by hand.** If you ship a signing scheme,
  ship the SDKs. AWS does, and almost nobody signs AWS requests manually.

---

## Sources

AWS documentation, read 2026-12-25:
[Signature Version 4 overview](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_sigv.html) ·
[creating a signed request](https://docs.aws.amazon.com/IAM/latest/UserGuide/create-signed-request.html) ·
[signing elements](https://docs.aws.amazon.com/IAM/latest/UserGuide/signing-elements.html) ·
[authentication methods](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_sigv-authentication-methods.html)

All four pages were read in full, so the format strings, the key-derivation
chain, the header list and the presigned-URL parameters are quoted from the
documentation rather than summarised.

Not verified: a precise clock-skew tolerance beyond "five minutes … in most
cases"; a default `X-Amz-Expires`; any replay protection beyond the timestamp;
and a complete worked example with inputs producing a known signature — the
docs show an example signature without the inputs that generate it. The
`UNSIGNED-PAYLOAD` ambiguity noted above is in the source, not introduced here.
