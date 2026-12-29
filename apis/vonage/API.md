# API.md — Vonage style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Vonage's
> communications APIs (Messages, Voice, Verify).
>
> **Pick this style when** your API controls a live, stateful session — a phone
> call, a chat, a verification flow — and you want the customer's server to
> *steer* it in real time by answering webhooks with instructions, not just
> to be told what happened.
>
> **Do not pick it when** your API is plain CRUD. The application-and-JWT
> machinery is worth it for sessions and devices, and overhead for a list of
> invoices.

## Identity in one line

One polymorphic send endpoint keyed by `channel` and `message_type`,
applications that sign their own JWTs, webhooks that are themselves signed
JWTs, and call control by returning a JSON program (an NCCO).

---

## Rules

### Take this: webhooks that answer with a program

The single best idea in this API.

- When a session needs a decision, call the customer's webhook and let the
  **response body** be the decision. Vonage's Voice API takes an NCCO — a
  "Call Control Object" — which is "represented by a JSON array" of action
  objects:

  ```json
  [
    { "action": "talk", "text": "Welcome. Please wait while we connect you." },
    { "action": "connect", "from": "447700900000",
      "endpoint": [{ "type": "phone", "number": "447700900001" }] }
  ]
  ```

- Each element names its verb in an `action` key. Keep the verb set small and
  closed; Vonage's is `record`, `conversation`, `connect`, `talk`, `stream`,
  `input`, `notify`, `wait`, `transfer`.
- **Order is the control flow.** "The order of actions in the NCCO controls the
  flow of the Call." Mark each action as blocking or background — `record`
  keeps running while later actions execute — and end the session when the
  program runs out.
- Let an action that collects input hand control back: for `input`, the
  customer's webhook "should return another NCCO that replaces the existing
  NCCO." The program is then a state machine the customer writes, one
  response at a time, with no SDK.

### Take this: one send endpoint, discriminated by channel

- Expose one write for every channel: `POST /v1/messages`. Two fields select
  the shape of the rest: `channel` (`sms`, and the other channels) and
  `message_type` (`text`, and the other types).

  ```jsonc
  {
    "channel": "sms",
    "message_type": "text",
    "to": "447700900001",
    "from": "447700900000",
    "text": "Your code is 1234",
    "client_ref": "order-1001",
    "ttl": 600
  }
  ```

- Echo a caller-chosen reference everywhere: `client_ref`, up to 100
  characters, "included in every message status." The caller correlates
  events with its own IDs without storing yours.
- Allow per-request overrides of account settings: `webhook_url` replaces the
  configured status URL for this message only, and `webhook_version` (`v0.1`
  or `v1`) pins the shape of the callbacks it will receive.
- Bound retries in the request: `ttl` is "the duration in seconds the delivery
  of an SMS will be attempted," from 20 to 604800.
- Accept the send and return a `message_uuid`; report the outcome later on the
  status webhook, whose `status` moves through `submitted`, `delivered`,
  `rejected`, `undeliverable`, with an ISO 8601 `timestamp`.

### Take this: applications that mint their own tokens

- Make an **application** the unit of integration. It has an `application_id`
  and a key pair; you keep the public key, the customer keeps the private key.
- The customer signs short-lived JWTs locally with `RS256`. No token endpoint,
  no round trip, no shared secret on your side to leak.
- Claims: `application_id`, `iat` (Unix time, UTC), `jti` (unique per token)
  and `exp`. Default expiry is 15 minutes, **maximum 24 hours**. For client
  SDK tokens, add `acl`, an access control list, so a token handed to a phone
  can only do what that phone needs.
- Keep `Authorization: Basic base64(API_KEY:API_SECRET)` for server-to-server
  calls on newer APIs, and say what it cannot do: on Messages and Verify,
  Basic auth "doesn't support webhooks or ACLs."

### Take this: webhooks signed as JWTs

- Sign each callback by putting a JWT in its `Authorization` header, `alg`
  `HS256`, keyed with a dedicated **signature secret** — never the API secret.
- Include an `api_key` claim so the receiver can pick the right secret, and a
  `payload_hash` claim, the SHA-256 of the body, so the receiver can detect
  tampering.
- Turn signing on by default. Vonage does so for Messages, Dispatch, Verify and
  Voice.
- Any status from `200` to `205` is success; anything else is retried. If you
  ever cannot sign, tell receivers to answer `5xx` so the retry arrives signed.
- Publish webhook timeouts as numbers. Vonage's Voice answer webhook gets 1
  second to connect and 5 to respond; the event webhook gets 1 and 10.

### Errors

- Return RFC 7807 problem details with `Content-Type: application/problem+json`
  and **`Content-Language: en`**:

  ```http
  HTTP/1.1 403 Forbidden
  Content-Type: application/problem+json
  Content-Language: en

  {
    "type": "https://example.com/Error#out-of-credit",
    "title": "You do not have enough credit",
    "detail": "Your current balance is 30, but that costs 50.",
    "instance": "<trace_id>"
  }
  ```

- Put a **trace ID** in `instance`. Support asks for one string and finds the
  request.
- Use the same four members for asynchronous failures: the status webhook's
  `error` object carries `type`, `title`, `detail` and `instance`, so a client
  parses one error shape whether it failed now or an hour later.
- Add `invalid_parameters` to validation failures so each bad field is listed.

### Addressing

- Phone numbers are E.164 **without** a leading `+` or `00`: `447700900001`.
- Regional routing is a host: `https://{api-region}.nexmo.com/v1/messages`,
  defaulting to `api`.

---

## Recognisable markers

1. Webhook responses that are JSON arrays of `{ "action": ... }` objects.
2. `channel` plus `message_type` selecting the shape of one send endpoint.
3. Customer-signed `RS256` JWTs carrying `application_id` and `acl`.
4. Callbacks carrying an `HS256` JWT with a `payload_hash` claim.
5. Problem details with a trace ID in `instance` and a `Content-Language`.

---

## Do not copy

- **Two error formats in one product line.** The SMS and Messages tables still
  list numeric codes (`1`, `1000` "Throttled") beside the RFC 7807 shape.
  Choose problem details and put any numeric code in an extension member.
- **A legacy brand in the hostname.** `api.nexmo.com` outlived the Nexmo name.
  Host names are forever; pick a neutral one.
- **E.164 without the plus.** Dropping `+` makes `447700900001` ambiguous with
  a national number in some places and breaks every library that expects
  E.164 as written. Require the `+`.
- **Payload hash optional "if you are using HTTPS."** TLS protects the wire,
  not a proxy that rewrites the body. Tell receivers to check the hash always.
- **A versioned webhook shape chosen per message.** `webhook_version` per request
  means one receiver may get two shapes for one event type. Version webhooks
  per application.
- **Auth that silently loses features.** If Basic auth cannot do webhooks or
  ACLs, reject the combination with an error instead of documenting it in a
  footnote.

---

## Sources

Vonage documentation, read 2026-12-29:
[API errors](https://developer.vonage.com/en/api-errors) ·
[authentication](https://developer.vonage.com/en/getting-started/concepts/authentication) ·
[webhooks](https://developer.vonage.com/en/getting-started/concepts/webhooks) ·
[Messages API reference](https://developer.vonage.com/en/api/messages) ·
[NCCO reference](https://developer.vonage.com/en/voice/voice-api/ncco-reference)

Not verified: the HTTP status of a successful Messages send and whether
`message_uuid` arrives in the body or a header (the rendered reference lists
it under headers, which may be a rendering artefact); how error short names
such as `throttled` and `invalid-params` map to full `type` URLs (the example
uses `example.com`); which claims are mandatory in an application JWT (the
table's "Required" column is blank); the retry schedule for non-Voice
webhooks; and the full list of `channel` and `message_type` values beyond
`sms` and `text`.
