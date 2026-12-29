# API.md — WebSub (W3C Recommendation)

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will build publish/subscribe over plain HTTP webhooks the
> way the W3C WebSub Recommendation specifies: discovery by `Link` header,
> subscriptions through a hub, verification by challenge, leases that expire,
> and full-content delivery signed with a subscriber-chosen secret.
>
> **Pick this when** anyone on the web, not just your own customers, should be
> able to subscribe to a resource's updates — feeds, profiles, public datasets —
> without an account and without polling.
>
> **Do not pick it when** your webhooks go to authenticated API customers who
> register endpoints in a dashboard. Use `apis/standard-webhooks` for the
> delivery format there. WebSub's open discovery and per-topic leases are for
> public content.

## Identity in one line

A topic URL that advertises its hub in `Link: rel="hub"`, form-encoded
`hub.*` subscription requests answered `202`, a `hub.challenge` the subscriber
must echo, and the topic's full content POSTed back with `X-Hub-Signature`.

---

## Rules

### Roles

- **Publisher**: owns the topic URL and tells its hubs when it changes.
- **Hub**: accepts subscriptions, verifies them, and delivers updates.
- **Subscriber**: discovers the hub, subscribes, and receives updates at a
  callback URL.

### Discovery

- Advertise on the topic URL at least one `rel="hub"` and **exactly one**
  `rel="self"`:

  ```http
  HTTP/1.1 200 OK
  Content-Type: text/html
  Link: <https://hub.example.com/>; rel="hub"
  Link: <https://example.com/feed>; rel="self"
  ```

- `Link` headers are the primary mechanism. For HTML pages and XML feeds you may
  also embed `<link rel="hub">` and `<link rel="self">` — in the HTML `<head>`
  only, since consumers may not look in `<body>`, and because user content in
  `<body>` could point subscribers at a hostile hub.
- Subscribers check `Link` headers first (`GET` or `HEAD`), and only then
  embedded links, stopping at the first match.
- `rel="self"` is the **canonical topic URL**, and the one subscribers must use.
  Give each representation its own `self`: answer `Accept: application/json`
  with `Link: </feed.json>; rel="self"`, `Accept-Language: de-DE` with
  `/feed-de.json`. A hub cannot content-negotiate on a subscriber's behalf.
- List several hubs for redundancy if you like, and then notify every one.

### Subscribing

- `POST` to the hub URL with `Content-Type: application/x-www-form-urlencoded`,
  UTF-8, and these parameters:

  | Parameter | |
  |---|---|
  | `hub.callback` | Required. Where updates are delivered |
  | `hub.mode` | Required. `subscribe` or `unsubscribe` |
  | `hub.topic` | Required. The `rel="self"` URL from discovery |
  | `hub.lease_seconds` | Optional. Requested lifetime, in seconds |
  | `hub.secret` | Optional. Under 200 bytes; enables signed delivery. Send it only over HTTPS |

- Make the callback an **unguessable capability URL**, unique per subscription,
  on HTTPS, not reused across hubs, and changed on renewal. It is the hub's only
  proof that it is talking to the right subscriber.
- The hub answers **`202 Accepted`** if it can handle the request, before any
  verification, and the response **MUST NOT** depend on how verification turns
  out. On an invalid request it returns a `4xx` or `5xx` with a plain-text
  description meant for developers. A hub that does not take subscriptions may
  `307` or `308` to one that does, with a `Location`.
- Hubs **MUST** ignore parameters they do not understand, and **MUST** let a
  subscriber re-subscribe. A verified request replaces the state for that
  topic-and-callback pair; a failed one changes nothing. That is how renewals
  avoid a gap.
- Unsubscribing is the same request with `hub.mode=unsubscribe`.

### Verification of intent

- Before activating anything, the hub sends a `GET` to the callback with
  `hub.mode`, `hub.topic`, `hub.challenge` (a random, single-use string) and,
  for subscriptions, the granted `hub.lease_seconds`. Existing query parameters
  on the callback are kept; the hub appends with `&`.
- The subscriber checks that `hub.topic` matches a pending request, then
  replies with a `2xx` whose **body is exactly the challenge**, or `404` if it
  did not ask for this.
- Serve that reply as a **safe media type** such as `application/octet-stream`
  with `X-Content-Type-Options: nosniff`, and cap the challenge's length. An
  echoed challenge is otherwise a reflected-XSS vector.
- A hub treats any `3xx`, `4xx`, `5xx`, or a body that does not match, as
  failed verification.
- A hub that refuses a subscription sends a `GET` to the callback with
  `hub.mode=denied`, `hub.topic` and an optional `hub.reason`. It may do so at
  any time, even after accepting.

### Leases

- Every subscription expires. Hubs **MUST** enforce lease expiry and **MUST NOT**
  grant perpetual leases; the spec suggests 10 days as a short default.
- The hub may ignore the requested `hub.lease_seconds`. Subscribers renew before
  the granted lease runs out.

### Publishing and delivery

- When a topic changes, the publisher informs its hubs. *How* is left to the hub
  and publisher to agree.
- The hub `POST`s the **full content** of the topic to the callback, with the
  topic's own `Content-Type`. For Atom and RSS it may drop entries already
  delivered.
- Every delivery carries the `rel="hub"` and `rel="self"` `Link` headers.
  Subscribers **MUST NOT** use those to identify the subscription; the callback
  URL does that.
- The subscriber answers `2xx` as soon as it has **received** the message, not
  after processing it. `410 Gone` means "delete this subscription". Any other
  status is a failure, so a subscriber cannot move a subscription by
  redirecting.
- Hubs retry failures up to their own limits, and keep the subscription alive
  for the rest of its lease even if deliveries fail.

### Signatures

- If the subscriber gave a `hub.secret`, the hub **MUST** send
  `X-Hub-Signature: method=signature`: an HMAC of the raw body, keyed by the
  secret, in hex. `method` is `sha1`, `sha256`, `sha384` or `sha512`.

  ```http
  X-Hub-Signature: sha256=3f2a…
  ```

- Sign with at least `sha256`; the spec itself calls SHA-1 compromised.
- On a mismatch the subscriber **MUST** discard the message. It may still answer
  `2xx`, to process it asynchronously or to deter brute-forcing the signature.
- The signature covers the body only. Headers are trustworthy only over an HTTPS
  callback.
- Moving a topic? Redirect the old topic URL to the new one; subscribers find
  the new `self` and hub when they renew.

---

## Recognisable markers

1. `Link: <…>; rel="hub"` and `Link: <…>; rel="self"` on the topic.
2. Form-encoded `hub.mode`, `hub.topic`, `hub.callback` posted to a hub,
   answered `202 Accepted`.
3. A verification `GET` carrying `hub.challenge`, echoed verbatim in the body.
4. `hub.lease_seconds` on every subscription, and renewals before it runs out.
5. Full-content `POST` deliveries signed with `X-Hub-Signature: sha256=…`.

---

## Do not copy

- **SHA-1 signatures.** The spec notes that most hubs still sign with `sha1`
  for older subscribers. Use `sha256` or stronger.
- **GET-versus-POST as the mode switch.** The callback tells verification
  (`GET`) from delivery (`POST`) by method alone. The spec admits this is not
  best practice from a web-architecture view and keeps it only because it is
  simple. In a new protocol, give them distinct, explicit shapes.
- **The unspecified publish step.** The spec leaves publisher-to-hub
  notification open; some public hubs accept `hub.mode=publish` with `hub.url`,
  but that is a convention, not the standard. Document whatever you choose.
- **`<link>` discovery in `<body>`.** The working group could not agree on it,
  and it lets posted content redirect subscribers. Use `Link` headers, or
  `<head>` only.
- **Echoing the challenge as `text/html`.** That is the reflected-XSS hole the
  2026 revision's security text was added to close.

---

## Sources

W3C, read 2026-12-29:
[WebSub, W3C Recommendation 02 June 2026](https://www.w3.org/TR/2026/REC-websub-20260602/)
(the current `TR/websub` version; updated with XSS mitigations in the security
considerations) — sections 4 (discovery and content negotiation), 5
(subscribing, validation, verification of intent), 6 (publishing and
migration), 7 (content distribution and signatures) and 8 (security
considerations), read in full.

Not verified: the published errata (the document says errata exist; they were
not read); any public hub's actual behaviour, including the
`hub.mode=publish` convention, which is reported only as the spec's own
non-normative note describes it; and the `websub.rocks` test suite, which was
not run.
