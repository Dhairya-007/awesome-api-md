# API.md — Standard Webhooks

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will send webhooks that a consumer can verify, deduplicate
> and survive, using an agreed spec rather than a scheme you invented.
>
> **Pick this when** you deliver events to endpoints you do not control. The
> signing scheme in particular is the part people get wrong, and getting it
> wrong means anyone can forge your events.
>
> **Pair it with** any other file. Webhooks are the outbound half of an API and
> none of the request/response styles here specify them.

## Identity in one line

`POST` a signed JSON event with three headers — `webhook-id`,
`webhook-timestamp`, `webhook-signature` — where the signature covers all three
things and the id doubles as the consumer's idempotency key.

A caveat the spec itself sets: it mostly says "should" and "recommended", not
"MUST". Treat it as a strong convention.

---

## Rules

### The payload

```jsonc
{
  "type": "invoice.paid",
  "timestamp": "2022-11-03T20:26:10.344522Z",
  "data": { /* the event */ }
}
```

- `type` is a full-stop delimited, hierarchically grouped event name:
  `user.created`, `invoice.paid`. Identifiers limited to `[a-zA-Z0-9_]`.
- `timestamp` is **when the event occurred**, not when it was delivered, ISO
  8601. The distinction matters on a retry three hours later.
- `data` carries the event. The spec permits squashing it into the top level
  instead, and deliberately "does not dictate the structure".
- **"A payload associated with an event type should always have the same
  schema."** The event type is the contract.

### Signing, and why each part is signed

Three headers:

```http
webhook-id: msg_2KWPBgLlAfxdpx2AI54pPJ85f4W
webhook-timestamp: 1674087231
webhook-signature: v1,K5oZfzN95Z9UVu1EsfQmfVNQhnkZ2pj9o9NDN/H/pI4=
```

The signed content joins three values with full stops:

```
msg_id.timestamp.payload
signature = base64(HMAC-SHA256(secret, "msg_id.timestamp.payload"))
```

- The secret is 24–64 random bytes, base64-encoded, prefixed `whsec_` — and the
  key is **the decoded bytes after the prefix**, not the prefixed string. Keys
  must be unique per endpoint.
- The `v1,` prefix names the scheme version, so it can be rolled later.

**What each signed element prevents:**

- **The payload** — tampering. Obvious, and the only part most homegrown
  schemes cover.
- **The timestamp** — replay. It is the time of *this delivery attempt*, so it
  changes on every retry, and a consumer rejecting old timestamps rejects a
  captured-and-resent request.
- **The id** — forged deduplication. The consumer uses it as an idempotency
  key, so if it were unsigned an attacker could change it and get the same
  event processed twice.

Neither the id nor the timestamp may be user-controlled, and **neither may
contain `.`**, since that is the separator.

### Verifying

- **Sign the exact bytes received.** "It's important to make sure that the
  payload sent is the same as the payload signed" — do not parse and
  re-serialise JSON before verifying, because key order and whitespace change
  the signature.
- **Constant-time comparison.** Always.
- **Check the timestamp against a tolerance.** The spec requires this and
  deliberately gives no number — pick one, document it. (The "five minutes"
  often quoted is from its idempotency-store example, not a tolerance.)

### Rotation, via a list of signatures

`webhook-signature` is a **space-delimited list**:

```http
webhook-signature: v1,K5oZfzN95Z9UVu... v2a,kG9XaxZjAEpKB8Ke...
```

During rotation the producer signs with both the new and old key for a period,
and the consumer tries each until one verifies. Zero-downtime rotation without
coordinating a cutover. This is the design detail most hand-rolled schemes
omit, which is why rotating their secret means breaking every consumer at once.

### Asymmetric signatures

- Prefix **`v2a,`**, ed25519 over the SHA-256 hash of the content, signing the
  raw 32-byte hash.
- The signed content gains the endpoint id:
  `endpoint_id.msg_id.timestamp.payload`. The endpoint id is **not sent in the
  request** — the consumer uses the one the producer shared out of band, "never
  one taken from the request."
- Keys are prefixed `whsk_` (private) and `whpk_` (public).
- Consumers verify against a trusted list of public keys and **must not trust
  keys supplied in headers**.
- Note `v1a,` was the earlier asymmetric prefix and is **deprecated** in favour
  of `v2a,`.

### Delivery, retries and consumer obligations

- `POST`, with the payload as the body. JSON recommended.
- **Only `2xx` is success** (200–299). Everything else is a failure: timeouts,
  resets, `404`, `500`.
- Retry on a schedule spanning days with exponential backoff and jitter. The
  spec's example runs immediately, then 5s, 5m, 30m, 2h, 5h, 10h, 14h, 20h,
  24h.
- Status-specific handling, which is the useful part:
  - **`3xx`** — a failure. "Update the webhook URL" rather than following
    redirects.
  - **`410 Gone`** — disable the endpoint and stop sending. The consumer's way
    to say "stop, permanently".
  - **`429`**, **`502`**, **`504`** — throttle.
  - Respect `retry-after` where present.
- Request timeout "somewhere between 15 and 30s", so the consumer must
  acknowledge fast — which means acknowledge first and process later.
- **The consumer must deduplicate on `webhook-id`**, which stays the same across
  every retry of one event. At-least-once delivery is the only honest
  guarantee, and the id is what makes it tolerable.

### Payload size, and thin versus fat

- No technical limit, but keep payloads "usually smaller than 20kb", and link
  large assets rather than inlining them.
- The spec declines to mandate thin (id only, fetch the rest) or full
  payloads, and says the choice "is not a binary decision". Thin payloads get
  better performance, more flexibility and auditable access; full payloads save
  the consumer a round trip.

### Other recommendations

- HTTPS, since signatures authenticate but do not encrypt.
- Let consumers subscribe per event type, and filter producer-side.
- Publish static source IPs, and mitigate SSRF when fetching consumer URLs.

---

## Recognisable markers

1. `webhook-id`, `webhook-timestamp`, `webhook-signature` on every delivery.
2. A signature over `msg_id.timestamp.payload`, base64, prefixed `v1,`.
3. A space-delimited signature list for key rotation.
4. `whsec_` / `whsk_` / `whpk_` prefixed secrets.
5. `410 Gone` from a consumer disabling the endpoint for good.

---

## Do not copy

Mostly things people do instead of this spec.

- **Signing only the payload.** Without the timestamp there is no replay
  defence; without the id an attacker can defeat the consumer's deduplication.
- **Signing a re-serialised body.** The most common verification bug. Parse
  after verifying, never before.
- **A single signature header.** You will need to rotate a secret eventually,
  and a scalar header means breaking every consumer on the same day.
- **`v1a,`** for asymmetric signatures — deprecated in favour of `v2a,`.
- **Treating `3xx` as success, or following redirects.** The spec is explicit:
  update the URL.
- **Promising ordering.** The spec says nothing about ordering, which is the
  honest position for a retrying delivery system. If you promise it, you must
  build it.
- **Expecting the consumer to process inside the timeout.** A 15–30 second
  budget means acknowledge-then-process. Say so in your docs or your consumers
  will time out doing real work in the handler.

---

## Sources

[Standard Webhooks specification](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md),
version 1.0.0, Apache-2.0, read 2026-12-25.

Quoted above from the spec: the payload fields and event-type naming, the
signing scheme and signed content format, the secret prefixes and key
derivation, the space-delimited signature list and its rotation rationale, the
`v2a,` asymmetric scheme and the `v1a,` deprecation, the retry schedule, the
status-code handling table, the `2xx`-only success rule, the 15–30s timeout,
the `webhook-id` deduplication obligation, and the payload-size guidance.

Not specified by the spec, and therefore not asserted here: a numeric timestamp
tolerance, an event-type versioning convention, a `webhook-id` format or
retention period, any ordering guarantee, and an explicit `Content-Type` value.
The endpoint-verification extension lives in a separate document and was not
read.
