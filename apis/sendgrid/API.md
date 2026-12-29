# API.md — SendGrid style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like SendGrid's v3 Web API.
>
> **Pick this style when** one request fans out into many deliveries — an email
> to a thousand people, a notification to every device — and the interesting
> part of the API is describing *who gets what*, followed by a firehose of
> per-recipient events that arrive later.
>
> **Do not pick it when** you need strong pagination, a structured error
> taxonomy, or idempotent writes. SendGrid's send call is excellent and its
> surrounding conventions are thin; this file says which is which.

## Identity in one line

One `202 Accepted` send call carrying an array of per-recipient
`personalizations`, a signed batch of events afterwards, and an
`on-behalf-of` header that lets a parent act as any child account.

---

## Rules

### Take this: one send, many personalizations

The single best idea in this API.

- Make the send call **describe a template plus a list of recipients**, not one
  message. `POST /v3/mail/send` requires exactly two fields, `personalizations`
  and `from`; everything else is shared defaults.

  ```jsonc
  {
    "from": { "email": "orders@example.com" },
    "subject": "Your order shipped",
    "content": [{ "type": "text/plain", "value": "Hi {{name}}" }],
    "personalizations": [
      { "to": [{ "email": "a@example.com" }], "custom_args": { "order": "1001" } },
      { "to": [{ "email": "b@example.com" }], "send_at": 1767052800 }
    ],
    "categories": ["shipping"],
    "custom_args": { "campaign": "q4" }
  }
  ```

- `personalizations` is "an array of messages and their metadata." Each entry
  may **override** a top-level value: a personalization-level `send_at` beats
  the message-level one, and personalization-level `custom_args` beat the
  top-level ones. Document the override order once and apply it everywhere.
- Publish the limits in the schema, not in a support article: at most 1000
  `personalizations`, 1000 each of `cc`, `bcc` and `reply_to_list`, 10
  `categories` of up to 255 characters, 10,000 bytes of `custom_args`.
- Two mutually exclusive spellings are a smell, but if you must keep one, say
  so in the field description: "use either `reply_to` or `reply_to_list` but
  not both."
- Separate **grouping** from **tracking**. `categories` is for aggregate
  reporting and SendGrid says outright it is "not meant to be used to track
  individual mail sends"; per-message correlation goes in `custom_args`, which
  is echoed back on every event.

### Take this: accept now, deliver later

- A send returns **`202 Accepted`**, not `200` or `201`. The request was valid
  and queued; nothing has been delivered yet. Never make the caller wait for
  the outside world.
- Allow scheduling in the same call: `send_at` is a Unix timestamp, capped at
  72 hours ahead. A server-side cap on scheduling stops your queue becoming a
  calendar.
- Let a caller name a group of scheduled sends with a `batch_id` so it can
  pause or cancel the whole group later.

### Take this: an event stream keyed for deduplication

- After the `202`, report outcomes by POSTing a **JSON array of event objects**
  to a URL the customer configures. One delivery can carry many events.
- Each event has `email`, `timestamp`, `event`, `sg_event_id` and
  `sg_message_id`, plus any `custom_args` the sender attached.
- `event` is a small vocabulary split by phase: delivery (`processed`,
  `dropped`, `delivered`, `deferred`, `bounce`), engagement (`open`, `click`,
  `spamreport`, `unsubscribe`, `group_unsubscribe`, `group_resubscribe`) and
  account (`account_status_change`).
- Give every event a unique ID and tell receivers to use it: SendGrid's docs
  say of `sg_event_id`, "Use this ID for deduplication purposes."
- Treat **any `2xx`** as success. Retry everything else "at increasing intervals
  for up to 24 hours after the event occurs."

### Take this: sign events with an asymmetric key

- Sign each delivery with **ECDSA**. The receiver holds only a public key, so a
  leaked verification key cannot be used to forge events.
- Send two headers: `X-Twilio-Email-Event-Webhook-Signature` and
  `X-Twilio-Email-Event-Webhook-Timestamp`.
- The signed bytes are `timestamp + payload`, hashed with SHA-256, over the
  **raw** body. Tell receivers in bold not to re-serialise the JSON before
  verifying; re-encoding changes bytes and breaks the signature.
- Offer OAuth client-credentials as an independent second option: SendGrid
  fetches a token and sends it in `Authorization`. The two can be enabled
  together.

### Take this: act on behalf of a child account

- A parent account manages subaccounts by adding one header with its own key:
  `on-behalf-of: <subuser-username>`, or `on-behalf-of: account-id <id>` for a
  customer account.
- The parent's credentials are always the ones presented; the header only
  changes the target. This keeps one key per integrator instead of one per
  tenant.
- State where it does not apply. SendGrid's header "does not work with the
  Mail Send API" — say so on the header's own page, not in a forum thread.

### Authentication and transport

- `Authorization: Bearer <API key>`. HTTPS only; "The API does not support
  HTTP."
- Let keys carry permissions that "limit which areas of your account the key
  can access." A send-only key is the one integrators should ship.
- Regional data residency is a **different host**, not a parameter:
  `https://api.sendgrid.com/v3/` globally, `https://api.eu.sendgrid.com/v3/`
  for EU subusers. A request must go to the host matching the account's
  region.

### HTTP surface

| Status | Meaning |
|---|---|
| `200` | Success |
| `201` | Created |
| `202` | Accepted for later processing — every mail send |
| `204` | Deleted |
| `400` | Bad request |
| `401` | No valid credential |
| `403` | Forbidden, **including** a `From` address that is not a verified sender, and temporary blocks after repeated bad requests |
| `406` | Missing `Accept` header |
| `413` | Content too large |
| `429` | Rate limited |
| `500` | Server error |

- Errors use an `errors` array; each item may carry `message`, `field` and
  `help`. Return all validation failures in one response, with `field` naming
  the culprit.
- Rate limits are reported per endpoint in `X-RateLimit-Limit`,
  `X-RateLimit-Remaining` and `X-RateLimit-Reset` on every response, success
  included.
- Repeated query parameters are spelled without brackets:
  `?parameter=data1&parameter=data2`.
- Request bodies are JSON on `POST`, `PUT` and `PATCH`; `OPTIONS` lists the
  verbs a resource allows.

---

## Recognisable markers

1. A `personalizations` array that turns one request into many messages.
2. `202 Accepted` from the send endpoint, with outcomes arriving as events.
3. Batched event POSTs, each event carrying `sg_event_id` for deduplication.
4. ECDSA-signed webhooks verified with a public key over `timestamp + payload`.
5. An `on-behalf-of` header that retargets a parent key at a child account.

---

## Do not copy

- **`X-RateLimit-Reset` without units.** SendGrid's page shows `1392815263`
  and never says what it is. It looks like Unix seconds; Mailgun's identically
  named header is milliseconds. Document the unit, or use the IETF
  `RateLimit` fields.
- **Offset pagination with a ceiling equal to the default.** `limit` defaults to
  500 and "cannot exceed the default limit", paired with `offset`. Offsets skip
  and duplicate on a collection that changes while you page it. Use a cursor.
- **Pagination split between body parameters and a `Link` header.** Pick one.
  If it is `Link`, every list endpoint must send it, not "batched" ones.
- **`403` for a business rule.** An unverified `From` address is a valid request
  that the account is not allowed to make *yet*; it deserves its own error code
  in the body, not a status shared with "you are temporarily blocked."
- **Vendor-renamed headers.** `X-Twilio-Email-Event-Webhook-Signature` carries a
  parent company's name into every receiver's code. Name headers after the
  product, or use the Standard Webhooks headers.
- **No idempotency on send.** A retried `POST /v3/mail/send` after a timeout can
  send twice. Accept an `Idempotency-Key` on any call that causes delivery.

---

## Sources

SendGrid (Twilio) documentation, read 2026-12-29:
[requests](https://www.twilio.com/docs/sendgrid/api-reference/how-to-use-the-sendgrid-v3-api/requests) ·
[responses](https://www.twilio.com/docs/sendgrid/api-reference/how-to-use-the-sendgrid-v3-api/responses) ·
[authentication](https://www.twilio.com/docs/sendgrid/api-reference/how-to-use-the-sendgrid-v3-api/authentication) ·
[rate limits](https://www.twilio.com/docs/sendgrid/api-reference/how-to-use-the-sendgrid-v3-api/rate-limits) ·
[on behalf of](https://www.twilio.com/docs/sendgrid/api-reference/how-to-use-the-sendgrid-v3-api/on-behalf-of) ·
[Mail Send](https://www.twilio.com/docs/sendgrid/api-reference/mail-send/mail-send) ·
[Event Webhook reference](https://www.twilio.com/docs/sendgrid/for-developers/tracking-events/event) ·
[getting started with the Event Webhook](https://www.twilio.com/docs/sendgrid/for-developers/tracking-events/getting-started-event-webhook) ·
[Event Webhook security](https://www.twilio.com/docs/sendgrid/for-developers/tracking-events/getting-started-event-webhook-security-features)

Not verified: the unit of `X-RateLimit-Reset`; the maximum number of events
per webhook POST and any ordering guarantee; the response header that carries
the message ID on a send (the Mail Send page does not document one); the
API key format; the maximum length of `sg_event_id` (the event page
contradicts itself on whether it can exceed 100 characters); and an overall
request size limit for Mail Send.
