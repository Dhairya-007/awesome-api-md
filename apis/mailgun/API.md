# API.md — Mailgun style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Mailgun's HTTP API.
>
> **Pick this style when** your API is a thin, scriptable front for a protocol
> that already has a rich vocabulary of its own — SMTP headers, MIME parts,
> per-recipient variables — and you want `curl -F` to be the reference client.
>
> **Do not pick it when** your payloads are deeply nested, or you want a typed
> error taxonomy. Mailgun is flat form fields and a `message` string, and
> proud of it.

## Identity in one line

Form fields with namespaced prefixes (`o:`, `h:`, `v:`, `t:`), the sending
domain in the path, Basic auth as user `api`, and webhooks you can refuse
with a `406`.

---

## Rules

### Take this: namespaced form fields

The single best idea in this API.

- Accept writes as `multipart/form-data`. It is the only encoding that carries
  attachments next to fields, and `curl -F` speaks it natively.
- **Namespace field names by what they control**, with a short prefix and a
  colon:

  | Prefix | Meaning | Example |
  |---|---|---|
  | none | the message itself | `from`, `to`, `subject`, `text`, `html` |
  | `o:` | a send option | `o:tag`, `o:deliverytime` |
  | `h:` | a header copied verbatim onto the email | `h:X-Custom-Header=my-value` |
  | `v:` | caller data attached to the message | `v:user-id=123` |
  | `t:` | a template option | `t:version` |

- The prefix tells a reader, at a glance, whether a field changes the message,
  the delivery, or nothing at all. It also lets you pass arbitrary headers
  through without adding a field to your schema each time.
- **Cap the namespaced fields as a group.** Mailgun limits `o:`, `h:`, `v:`
  and `t:` together to 16KB. A single total is easier to reason about than a
  limit per field.
- Batch sends take one JSON-encoded field, `recipient-variables`, mapping each
  recipient to its own variables, up to 1,000 recipients per batch.

```bash
curl --user 'api:YOUR_API_KEY' \
  https://api.mailgun.net/v3/mg.example.com/messages \
  -F from='Orders <orders@mg.example.com>' \
  -F to='a@example.com' \
  -F subject='Shipped' \
  -F text='Your order shipped' \
  -F o:tag='shipping' \
  -F v:order-id='1001'
```

### Take this: the tenant is the domain, in the path

- Scope sending resources by the **sending domain**: `POST
  /v3/{domain_name}/messages`. A log line then says which brand sent what
  without a lookup.
- Version per endpoint in the URI. Mailgun says "some endpoints may have
  different versions than others"; if you do the same, keep a table of which
  endpoint is at which version on one page.
- Run regions as separate hosts: `https://api.mailgun.net/` for the US,
  `https://api.eu.mailgun.net/` for the EU.

### Take this: credentials scoped to one verb on one domain

- HTTP Basic, username literally `api`, password the key:
  `curl --user 'api:YOUR_API_KEY'`.
- Offer **two kinds of key**. The primary account key can "perform all CRUD
  operations." A **domain sending key** can only `POST` to `/messages` and
  `/messages.mime` for the domain it was created on.
- The narrow key is the one you tell people to deploy. A leaked sending key
  can send mail as one domain; it cannot read logs, add domains or create
  more keys.

### Take this: a send returns an ID and a sentence

- A successful send returns `200` with two fields:

  ```jsonc
  { "id": "<message-id@mg.example.com>", "message": "<a success sentence>" }
  ```

- Make `id` the identifier the rest of the system uses. Mailgun's is the
  RFC 2392 message ID, the same string that appears in the email's headers, so
  a recipient's mail client and your API agree on what "this message" means.

### Take this: webhooks with a refusal code

- Deliver events as an HTTP POST with a JSON payload. The event vocabulary is
  the life of a message: `accepted`, `delivered`, `temporary_fail`,
  `permanent_fail`, `opened`, `clicked`, `unsubscribed`, `complained`.
- **Only `200` is success.** Anything else is retried, with exponential backoff
  over 8 hours: 5 minutes, 10 minutes, 15 minutes, 1 hour, 2 hours, 4 hours.
- **`406 Not Acceptable` means "stop."** Mailgun treats it as a rejection and
  does not retry. Give receivers one status that says "I understood this and I
  do not want it," distinct from "I am broken, try later." It is the cheapest
  way to stop a retry storm against an endpoint that will never accept an
  event.

### Take this: signatures a receiver can check without the body

- Put a `signature` object beside `event-data` in each payload, with three
  members:

  | Field | Value |
  |---|---|
  | `timestamp` | seconds since the epoch |
  | `token` | a random 50-character string |
  | `signature` | hex HMAC-SHA256 of `timestamp + token`, keyed with the webhook signing key |

- Concatenate `timestamp` and `token` with no separator.
- Tell receivers to cache `token` and refuse a repeat, and to reject a
  `timestamp` far from now. Those two checks are the replay defence.

### Errors and rate limits

- Errors are JSON with a single `message` key holding human-readable text.
  Statuses used: `400`, `401`, `403`, `404`, `429`, `500`.
- A `401` means "invalid or missing API key" in the `Authorization` header.
- Send `X-RateLimit-Limit`, `X-RateLimit-Remaining` and `X-RateLimit-Reset` on
  rate-limited endpoints, and say what the reset unit is. Mailgun's is **Unix
  time in milliseconds, UTC**.
- Publish the defaults: Mailgun's are 80,000 calls per 10 seconds per account
  for `/messages`, and 300 requests per second for most other endpoints.

---

## Recognisable markers

1. `o:`, `h:`, `v:` and `t:` prefixes on form field names.
2. Basic auth with the literal username `api`.
3. The sending domain as the first path segment after the version.
4. `406` from a webhook receiver as a do-not-retry signal.
5. A `signature` object of `timestamp`, `token`, `signature` beside
   `event-data`.

---

## Do not copy

- **A bare `message` as the whole error.** A client cannot branch on prose.
  Add a stable machine-readable code next to it (see the RFC 9457 file).
- **Signing `timestamp + token` instead of the body.** The signature proves the
  request came from the sender; it does not prove the `event-data` beside it
  was not altered. Sign the raw body together with the timestamp.
- **RFC 2822 dates in options.** `o:deliverytime` takes `Fri, 14 Oct 2011
  12:00:00 +0000`. It does not sort and needs its own parser. Use ISO 8601.
- **Per-endpoint versions.** Mixing `/v3/` and `/v4/` across one product means
  every client keeps a table. Version the API, not the endpoint.
- **An event-polling API you then deprecate.** `GET /v3/{domain_name}/events`
  is now "deprecated in favor of" the Logs API. If you publish a log feed, keep
  it as one resource from the start.
- **Only `200` counts.** A receiver returning `201` or `204` is succeeding by
  any HTTP reading; treat every `2xx` as delivered.

---

## Sources

Mailgun documentation, read 2026-12-29:
[API overview](https://documentation.mailgun.com/docs/mailgun/api-reference/api-overview) ·
[authentication](https://documentation.mailgun.com/docs/mailgun/api-reference/authentication) ·
[send a message](https://documentation.mailgun.com/docs/mailgun/api-reference/send/mailgun/messages/post-v3--domain-name--messages) ·
[events](https://documentation.mailgun.com/docs/mailgun/api-reference/send/mailgun/events) ·
[webhooks](https://documentation.mailgun.com/docs/mailgun/user-manual/webhooks/webhooks) ·
[securing webhooks](https://documentation.mailgun.com/docs/mailgun/user-manual/webhooks/securing-webhooks) ·
[webhook retries](https://documentation.mailgun.com/docs/mailgun/user-manual/webhooks/webhook-retries)

Not verified: the exact text of a successful send's `message` (the reference
describes it only as "a success message"); which endpoints are on which version; the pagination shape of
list endpoints (the Events page read did not include it); the exact layout of
`event-data`; whether delivery notifications follow the same retry schedule
(an older help article gives a different schedule); and the webhook request
timeout.
