# API.md — Stripe style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Stripe's API.
>
> **Pick this style when** your API moves money or anything else that must not
> happen twice, when clients retry aggressively, and when your objects form a
> graph that callers will want to traverse in one round trip.
>
> **Do not pick it when** you need a hypermedia API, or when your consumers are
> internal services that would rather have strict typing than flexibility.

## Identity in one line

Flat, typed, prefixed objects; cursor lists that never count; client-supplied
idempotency on every write; and versions pinned per account so nothing moves
under a caller who is not ready.

---

## Rules

### URLs and objects

- Plural `snake_case` nouns under a version segment: `POST /v1/customers`,
  `GET /v1/payment_intents/{id}`.
- Keep the resource graph **flat**. Relate objects by holding an ID in a field
  (`customer`, `payment_intent`), not by nesting URLs several levels deep.
- **One object per request.** No bulk create, no bulk update. If a caller needs
  a hundred, they send a hundred — and the idempotency rules below make that
  safe. Batch endpoints are where atomicity guarantees go to die.
- Every object carries the same four fields, whatever it is:

  ```jsonc
  {
    "id": "cus_4QFJOjw2pOmAGJ",
    "object": "customer",      // the type name, so a client can switch on it
    "created": 1405641735,     // Unix seconds, integer
    "livemode": false,         // which world this object belongs to
    "metadata": { "order_id": "6735" }
  }
  ```

- **Prefix every ID with its type**: `cus_`, `ch_`, `pi_`, `sub_`. A prefixed ID
  is self-describing in a log, a database column and a bug report, and it makes
  "you passed a customer where a charge was expected" a client-side error
  instead of a 404 three services away.
- Give every object a writable `metadata` map. It is the pressure valve that
  stops customers asking you for a bespoke field every quarter.
- Field names are `snake_case`. Timestamps are Unix seconds, not ISO 8601 —
  see *Do not copy*.

### Idempotency

The reason to choose this style at all.

- Honour an `Idempotency-Key` header on **every** `POST`. Ignore it on `GET` and
  `DELETE`, which are already idempotent.
- The client generates the key. A v4 UUID, or any random string with real
  entropy, up to 255 characters.
- Save the **status code and body** of the first request made with a key, once
  execution begins. A replay returns the saved response byte for byte —
  including a saved `500`.
- If a replayed key arrives with **different parameters**, fail it. Do not
  silently serve the old response for a request that is not the old request.
- Do not save a request that failed parameter validation, or that collided with
  a concurrently executing one. Those are safe for the client to retry.
- Expire keys after a stated window. Stripe's is 24 hours.
- Document all of the above. An idempotency guarantee nobody understands is a
  guarantee nobody uses.

### Pagination

- Three parameters on every list endpoint: `limit`, `starting_after`,
  `ending_before`.
- `limit` defaults to 10, maximum 100.
- `starting_after` and `ending_before` take **an object ID**, not an opaque
  cursor. The caller already has IDs, so paging needs no extra bookkeeping.
  The two are mutually exclusive.
- Results come back newest first.
- The envelope is four fields and **no total count**:

  ```jsonc
  {
    "object": "list",
    "url": "/v1/customers",
    "has_more": false,
    "data": [ /* ... */ ]
  }
  ```

- `has_more` is the only thing a client needs to know whether to keep going.
  Omitting `total_count` is deliberate: counting a large collection is an
  expensive query that almost no caller actually needs.

### Errors

- A single envelope, with the error nested under one key, so a client checks
  for the presence of `error` and nothing else:

  ```jsonc
  {
    "error": {
      "type": "card_error",
      "code": "card_declined",
      "decline_code": "insufficient_funds",
      "message": "Your card has insufficient funds.",
      "param": "payment_method",
      "doc_url": "https://docs.example.com/error-codes#card-declined",
      "request_log_url": "https://dashboard.example.com/logs/req_123"
    }
  }
  ```

- `type` is a **short closed enum** a client can branch on. Stripe's is four
  values: `api_error`, `card_error`, `idempotency_error`,
  `invalid_request_error`. Keep yours under half a dozen.
- `code` is the machine-readable specific cause; `message` is the sentence a
  human reads. Never make the client parse `message`.
- `param` names the field at fault, so a form can highlight it.
- `request_log_url` deep-links to that exact request in your dashboard. This is
  the highest-leverage field in the whole envelope: it turns "it failed" into a
  support conversation that starts with evidence.

Status codes, used precisely:

| Status | Meaning |
|---|---|
| `400` | Missing a required parameter |
| `401` | No valid API key |
| `402` | **Parameters were valid, the request failed** — the card was declined |
| `403` | The key is valid but lacks permission |
| `404` | No such object |
| `409` | Conflict, including an idempotency key reused with different parameters |
| `424` | A dependency you call failed |
| `429` | Rate limited; tell the client to back off exponentially |
| `5xx` | Yours. Should be rare enough to be newsworthy |

`402` is the one worth stealing. "Your request was perfect and the answer is
no" is a real category, and collapsing it into `400` sends integrators hunting
for a bug in their own code.

### Versioning

- Pin with a request header: `Stripe-Version: 2026-12-16.endive`. The value is
  a date plus a release codename.
- An account has a **default version**, set once, and a request without the
  header uses it. A new integration is therefore pinned from day one without
  its author doing anything.
- Ship additive, non-breaking releases monthly; gather breaking changes into a
  named major release a couple of times a year. A caller can upgrade across any
  monthly release without touching code.
- Pin per webhook endpoint as well as per account. The version a webhook was
  created against is the version it keeps receiving.
- SDKs pin to the version current at their release, so upgrading a library is a
  deliberate act rather than a surprise.

### Expansion

- An `expand` parameter turns ID fields into full objects in the same response:
  `?expand[]=customer&expand[]=payment_intent.customer`.
- Dot notation goes deeper; cap the depth (Stripe's cap is four levels).
- On a list endpoint, paths start at the array: `expand[]=data.customer`.
- Expansion applies to that response only — it is not a stored preference.
- This is what makes a flat resource graph tolerable: the caller chooses
  between one round trip and a small payload, per call, instead of you guessing
  for them.

### Authentication

- HTTP Basic, secret key as the username, empty password. `curl -u sk_test_...:`
- **Prefix keys by environment and kind**: `sk_live_`, `sk_test_`, `pk_` for
  publishable, `rk_` for restricted. A leaked key is then instantly classifiable
  from its first four characters, and a test key pasted into production fails
  immediately and obviously.
- The key decides whether a request is live or test. Nothing else does — no
  header, no query flag, no subdomain. Every object then reports `livemode` so
  the two can never be confused after the fact.

---

## Recognisable markers

1. Type-prefixed IDs (`cus_`, `pi_`).
2. `object` as a field on every object, and `"object": "list"` on every list.
3. Cursor pagination keyed on object IDs, with `has_more` and no total.
4. `Idempotency-Key` honoured on all writes, replaying the saved response.
5. `402` for "valid request, refused," and a `request_log_url` in every error.

---

## Do not copy

- **Form-encoded request bodies.** Stripe accepts
  `application/x-www-form-urlencoded` and returns JSON, which is a 2011
  decision that it cannot now reverse. It forces conventions like
  `expand[]=a&metadata[key]=v` for anything nested. Accept JSON.
- **Unix timestamps.** `"created": 1405641735` is compact and unreadable, needs
  a timezone convention documented separately, and silently breaks in 2038 if
  anyone stores it as a 32-bit int. Use ISO 8601 with an offset.
- **Numbers as strings.** Stripe is mostly clean here but the pattern is
  endemic among payment APIs. If it is a number, emit a number.
- **Codenamed versions.** `2026-12-16.endive` is charming and means your
  clients cannot sort versions without a lookup table. A bare date sorts.
- **One object per request, with no exceptions.** The rule is right for money.
  If your API is a bulk-import tool, it is not right for you.

---

## Sources

Stripe documentation, read 2026-12-25:
[API reference](https://docs.stripe.com/api) ·
[errors](https://docs.stripe.com/api/errors) ·
[pagination](https://docs.stripe.com/api/pagination) ·
[idempotent requests](https://docs.stripe.com/api/idempotent_requests) ·
[versioning](https://docs.stripe.com/api/versioning) ·
[expanding objects](https://docs.stripe.com/api/expanding_objects)

Not independently verified against the live API: Stripe's endpoints require a
secret key, so everything here is from the documentation. The error envelope's
outer `error` key, and the `sk_live_` / `pk_` / `rk_` prefixes, are from
Stripe's wider docs rather than the six pages above — treat those two as
conventional rather than quoted.
