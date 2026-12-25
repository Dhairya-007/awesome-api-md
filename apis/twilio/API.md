# API.md — Twilio style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Twilio's REST API.
>
> **Pick this style when** your API fronts something physical and asynchronous —
> a message, a call, a shipment, a print job — where the request only *starts*
> the work and a webhook finishes the story, and where failures come from the
> outside world rather than from the caller.
>
> **Do not pick it when** you are starting clean and want one casing convention.
> Twilio's shape is excellent on asynchronous work and genuinely inconsistent
> on naming, and this file is explicit about which half to take.

## Identity in one line

Prefixed SIDs, form-encoded writes, pages that carry their own next link, and a
numeric error dictionary that the whole support organisation speaks.

---

## Rules

### Take this: the numeric error dictionary

The single best idea in this API.

- Every failure has a **stable numeric code** alongside the HTTP status:

  ```jsonc
  {
    "status": 400,
    "message": "No 'To' number is specified",
    "code": 21201,
    "more_info": "https://www.twilio.com/docs/errors/21201"
  }
  ```

- `status` is the HTTP status, repeated in the body. `message` is for a human.
  `code` is the stable identifier. `more_info` is a URL **per code**, so every
  error has a page.
- **Band the codes by domain** and keep the bands forever:

  | Band | Domain |
  |---|---|
  | `00000–09999` | Generic HTTP-shaped failures |
  | `10000–19999` | Per-product operational errors |
  | `20000–29999` | Auth, permissions, and HTTP-status analogues (`20003`, `20404`, `20429`) |
  | `30000–39999` | Delivery and carrier outcomes (`30004` blocked, `30007` carrier violation) |

- Why it is worth copying: a number is searchable, quotable in a ticket, stable
  across translations and rewordings, and groupable in a dashboard. "Error
  30007" names a problem precisely in a way that "Message blocked" never will.
  Reserve the bands up front — renumbering later is a breaking change.

### Take this: asynchronous work and webhooks

- A write that starts real-world work returns **`201 Created` immediately** with
  the resource in a pending state. It does not block until the thing happens.
- The resource carries its own progress: a `status` field that moves
  `queued → sending → sent → delivered`, plus `error_code` and `error_message`
  that are `null` until they are not.
- Terminal outcomes arrive by **webhook** to a URL the caller configured, not by
  polling. Polling is the fallback, not the design.
- Separate "we accepted it" from "it worked" in your status codes: `202
  Accepted` for work queued, `204 No Content` for a delete that completed.

### Take this: typed, self-describing identifiers

- Every resource ID is a **34-character SID**: a two-letter type prefix plus 32
  hex characters, matching `^AC[0-9a-f]{32}$`.
- Prefixes name the type: `AC` account, `SM` message, `CA` call, `PN` phone
  number, `MG` messaging service, `AD` address.
- Same payoff as Stripe's `cus_`: self-describing in logs, and passing the
  wrong kind of ID is caught by shape rather than by a lookup.
- Fixed width is the improvement on Stripe — a SID is always exactly 34
  characters, so it fits a `CHAR(34)` column and validates with one regex.

### Take this: pagination that carries its own links

- Request with `PageSize`. Default 50, maximum 1000.
- The response embeds the navigation:

  ```jsonc
  {
    "messages": [ /* ... */ ],
    "page": 0,
    "page_size": 50,
    "uri": "/2010-04-01/Accounts/AC.../Messages.json?PageSize=50&Page=0",
    "first_page_uri": "...",
    "next_page_uri": "/2010-04-01/Accounts/AC.../Messages.json?PageSize=50&Page=1&PageToken=PA...",
    "previous_page_uri": null
  }
  ```

- The array lives under **the resource name in lowercase**: `messages`, `calls`,
  `addresses`.
- `page` is zero-indexed.
- **Clients follow `next_page_uri` and nothing else.** The URL already carries
  the page token and any filters, so the client keeps no paging state at all.
  `null` means the end.
- The token in `next_page_uri` is the real cursor; `Page` is "simply for client
  state," which is Twilio's own phrasing for "decorative."

### Take this: resource self-reference

- Every instance carries `uri`, its own path relative to the API root.
- Every instance carries `subresource_uris`, a map of what hangs off it:

  ```jsonc
  "subresource_uris": {
    "media": "/2010-04-01/Accounts/AC.../Messages/SM.../Media.json",
    "feedback": "/2010-04-01/Accounts/AC.../Messages/SM.../Feedback.json"
  }
  ```

- A client that has an object can reach everything related to it without
  building URLs from string fragments. This is the cheap 80% of HATEOAS: no
  media type negotiation, no link relations to learn, just a map of paths.

### Authentication and tenancy

- HTTP Basic. The API key SID is the username, the secret is the password.
- **Offer tiered key types**, not one all-powerful credential: full access, a
  standard tier that cannot touch accounts or keys themselves, and a restricted
  tier with fine-grained grants. "Rotate the key" is only a real remedy when the
  key was scoped in the first place.
- Account SID plus auth token also works, and the documentation tells you to
  prefer keys. Prefer keys in your API too, and say so in the same sentence
  that introduces the alternative.
- Scope resources under the account in the path:
  `/Accounts/{AccountSid}/Messages.json`. Tenancy is visible in every URL,
  which makes a cross-tenant bug obvious in a log.

### HTTP surface

- `POST` creates **and** updates. There is no `PUT`.
- `GET` reads; filters are query parameters.
- `DELETE` returns `204`.
- Statuses used: `200`, `201` (POST only), `202`, `204` (DELETE only), `302`,
  `304`, `401`, `404`, `405`, `429`, `500`, `503`.
- Bodies are `application/x-www-form-urlencoded` or `multipart/form-data`.
- Phone numbers are always E.164: `+14155554345`. Pick one canonical format for
  every domain value you accept and normalise to it on the way in.

---

## Recognisable markers

1. Fixed-width two-letter-prefixed SIDs.
2. A five-digit error code with a documentation page of its own.
3. `next_page_uri` in the body, and clients that follow it blindly.
4. `subresource_uris` mapping an object to everything beneath it.
5. A `status` field that progresses, with `error_code` arriving later by webhook.

---

## Do not copy

This is the half of Twilio that exists for backward compatibility, not because
it is good. Twilio cannot change it; you have not shipped yet.

- **PascalCase in, snake_case out.** You send `PageSize`, `FriendlyName`,
  `IsoCountry`; you get back `page_size`, `friendly_name`, `iso_country`. Every
  client needs two naming conventions for one field, and every developer gets it
  wrong at least once. **Pick one casing and use it in both directions.**
- **Numbers as JSON strings.** `"num_media": "0"`, `"num_segments": "1"`,
  `"price": "-0.00750"`, `"duration": "16"` — all strings, while `error_code` is
  an integer. Inconsistent *and* wrong. Emit numbers as numbers. (If you need
  decimal precision for money, use a string deliberately and document it as a
  decimal, rather than as an accident.)
- **RFC 2822 timestamps.** `Fri, 20 Aug 2010 01:13:42 +0000` does not sort, does
  not compare, and needs a dedicated parser. Use ISO 8601.
- **A date in the URL path.** `/2010-04-01/` has been the version for fifteen
  years, which tells you it never versioned anything. Newer Twilio products use
  `<product>.twilio.com/v1`, which is the admission. Put the version in a
  header, or at worst in a `/v1` segment you are prepared to increment.
- **`.json` suffixes.** Format belongs in the `Accept` header. The suffix exists
  because the 2010 API defaults to XML — a problem you do not have.
- **A `Page` parameter that does nothing.** If the real cursor is the token,
  do not also accept an offset that merely looks like it works.

---

## Sources

Twilio documentation, read 2026-12-25:
[API overview](https://www.twilio.com/docs/usage/api) ·
[requests to Twilio](https://www.twilio.com/docs/usage/requests-to-twilio) ·
[Twilio's response](https://www.twilio.com/docs/usage/twilios-response) ·
[error dictionary](https://www.twilio.com/docs/errors) ·
[Address resource](https://www.twilio.com/docs/usage/api/address)

Not verified: what a SID guarantees beyond its shape (the docs do not say),
how repeated parameters are encoded, the `SK` key prefix, and the meanings
across most of the `30000–39999` band. The `PageSize` maximum of 1000 is
documented for Addresses; other resources may differ.
