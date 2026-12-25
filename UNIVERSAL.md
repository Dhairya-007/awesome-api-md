# API.md — universal

> Drop this file in your repo root if you do not want to imitate anyone in
> particular. It is the set of decisions all four reference APIs agree on,
> plus a straight account of the places they disagree and how to choose.
>
> Use this when you are designing a new API and want it to be unsurprising.
> Use a vendor file instead when you want it to feel like that vendor's.

---

## Part 1: what they all agree on

Adopt these without thinking about them. Stripe, GitHub, Google and Twilio
arrived at all of them independently.

### Identifiers

- **Make IDs opaque strings, not sequential integers.** A sequential integer
  tells the world how many customers you have and lets anyone walk your data by
  counting.
- **Prefix an ID with its type.** `cus_4QFJOjw2pOmAGJ`, `AC32a3c49700934481`.
  Self-describing in a log, in a database column, in a bug report — and passing
  a customer ID where a charge ID belongs becomes a shape error rather than a
  mystery 404.
- Never expose a composite key, a tuple, or a `{type, id}` pair as the public
  identifier of a thing.

### Errors

- **A machine-readable code and a human-readable message, always both.** The
  code is what a client branches on; the message is what a person reads. A
  client that has to regex your prose is a client you have broken.
- **Keep the code vocabulary small and closed** at the top level. Stripe has
  four error types. GitHub has six validation codes. A client can exhaustively
  handle six things; it cannot handle sixty.
- **Say what the client should do, not just what went wrong.**
  [gRPC's status guidance](apis/grpc/API.md#retryability-stated-as-a-decision-procedure)
  is the model: `UNAVAILABLE` means retry this call, `ABORTED` means retry at a
  higher level, `FAILED_PRECONDITION` means do not retry until something is
  fixed. Most error vocabularies describe the failure and leave retry strategy
  to guesswork.
- **Link to documentation from inside the error.** Every one of the four does
  it: `documentation_url`, `doc_url`, `more_info`, `Help.links`. It is the
  cheapest support-cost reduction available to an API.
- **Consider not designing an error body at all.** All five house styles here
  invented one, and [RFC 9457](apis/rfc9457/API.md) standardised the same idea:
  `application/problem+json`, a `type` URI as the stable identifier, `title`
  and `detail` for humans, extensions for everything specific to you. A
  gateway, a client library or a test tool can recognise it without reading
  your documentation, which no bespoke shape achieves.
- **Name the offending field.** `param`, `errors[].field`, `BadRequest`
  violations. A form cannot highlight what it cannot locate.

### Pagination

- **Cursors, not offsets.** Offsets skip and duplicate rows whenever the
  underlying collection changes between pages, which on an active collection is
  always.
- **No total count.** Three of the four omit it deliberately. Counting a large
  collection is an expensive query almost no caller actually needs, and once it
  is in your response shape you can never remove it.
- **One unambiguous end-of-collection signal**, and only one. Empty
  `next_page_token`, `has_more: false`, absent `next_page_uri`. Pick yours and
  never also imply the end a second way.
- **A maximum page size, enforced.** Clamp quietly or reject loudly — both are
  defensible — but never let a caller ask for everything.
- **Design pagination into v1.** Adding it later is a breaking change, and you
  will need it later.

### Writes

- **`PATCH` for partial updates.** Of the four, only Twilio overloads `POST`,
  and Google bans `PUT` outright.
- **Make retries safe.** Either accept an idempotency key (Stripe) or make the
  operation naturally idempotent. A client on a flaky network *will* retry; the
  only question is whether you decided what happens when it does.
- **`DELETE` returns `204 No Content`.**
- **Validate before you act, and fail the whole request.** No partial success.
  Google states it outright: do not support partial errors. A `200` carrying a
  list of things that failed is a contract clients get wrong.

### Operational honesty

- **Put rate-limit state in response headers, on success as well as failure.** A
  client that only learns its budget by exceeding it cannot be well-behaved.
- **Version deliberately, and let callers pin.** A header is better than a URL
  segment, because it lets one client upgrade without rewriting every path.
- **Default an unversioned request to the oldest supported version**, not the
  newest. Silence should mean "nothing changes," never "give me your latest."
- **Announce deprecation in the response**, with `Deprecation` and `Sunset`
  headers, long before you remove anything.

### Naming and types

- **One casing convention, both directions.** `snake_case` is the most common
  in this set. Which one matters far less than using the same one in requests
  and responses — see Twilio's *Do not copy*.
- **ISO 8601 with an offset for timestamps**: `2026-12-25T09:41:00Z`. Not Unix
  seconds (Stripe), not RFC 2822 (Twilio). Both of those are compatibility
  scars, and both of their own docs effectively admit it.
- **Numbers as JSON numbers.** The one defensible exception is decimal money,
  and it is not really an exception: a JSON number is an IEEE double, so
  `0.1 + 0.2` is not `0.3`. Send money as a documented decimal string, or as an
  integer count of minor units. Shopify does the former deliberately.
- **An absent value is `null`, consistently** — not omitted sometimes and null
  other times.
- **Give mutable objects a `metadata` map.** It is the pressure valve that stops
  every customer asking you for one more bespoke field.

---

## Part 2: where they disagree

These are real forks. Pick one on purpose and write down why.

### Should a forbidden resource return 403 or 404?

| | Choice |
|---|---|
| **GitHub** | `404`. A `403` confirms the resource exists, which leaks private repository names to anyone who can guess them. |
| **Google** | `403 PERMISSION_DENIED`, checked *before* existence, so the answer is identical whether or not the thing is there. |

Both are defensible and they are solving the same leak two ways. GitHub hides
existence; Google makes the permission error uninformative. **Choose by
audience:** a public API with guessable names (`/repos/{owner}/{name}`) wants
GitHub's 404. An enterprise API where callers legitimately need to know they
are missing a grant wants Google's 403 — "does not exist" sends them debugging
the wrong thing.

What you must not do is check existence first and return 404 or 403 depending
on what you find. That is the leak both styles exist to close.

### Where do the page links live?

| | Choice |
|---|---|
| **GitHub** | A `Link` response header. The body stays a clean array. |
| **Stripe** | `has_more` in the body; the client builds the next call from the last ID. |
| **Google** | `next_page_token` in the body; the client passes it back. |
| **Twilio** | A fully-formed `next_page_uri` in the body. |

Twilio's is the kindest to client authors — follow the URL, keep no state — and
the least kind to anyone caching or rewriting URLs, since the links bake in your
hostname. Google's token is the most portable. GitHub's header keeps the body
pure at the cost of making every client parse a header grammar. **Default to a
token in the body** unless you have a reason; it is the easiest to evolve.

### Is a total count ever worth it?

Three of four say no. Twilio exposes `page` and `page_size` but still no total.
If a UI genuinely needs "1–50 of 1,284", put it behind an explicit opt-in
parameter so the expensive query only runs when someone asks for it, and treat
it as an estimate.

### What happens when a caller asks for a version you retired?

| | Choice |
|---|---|
| **GitHub** | `400` for unknown, `410 Gone` for retired. The call fails loudly. |
| **Shopify** | Serve it with the oldest supported version and say so in a response header. The call succeeds, differently. |

Failing is honest and strands an integration whose author stopped watching.
Falling forward keeps it running and silently changes its behaviour. **Choose by
what breaking costs your users:** if a dead integration means a merchant cannot
take orders, fall forward; if a silently different answer means corrupt data,
fail.

Whichever you pick, return the version actually used in a response header, so a
client that cares can tell.

### How opaque should a cursor be?

| | Choice |
|---|---|
| **Stripe** | An object ID the client already has. Transparent, debuggable, no extra concepts. |
| **Google** | Strictly opaque, unparseable, possibly expiring, carrying no authority. |

Stripe's is simpler and constrains you to cursoring on one sortable column
forever. Google's lets you change the underlying paging strategy — switch from
a keyset to a search index — without breaking a single client. **Opaque if you
expect the implementation to change; transparent if the sort order is a
permanent part of your contract.**

### Should the response be wrapped in an envelope?

| | Choice |
|---|---|
| **GitHub, Stripe, Google** | A bare body. The payload is the response. |
| **Cloudflare** | `{success, errors, messages, result}` on everything — **with** correct status codes. |
| **Slack** | `{ok, error, ...}` on everything — **instead of** correct status codes. |

The first two rows are a real trade: an envelope costs every caller an unwrap
on every call, and buys a stable place for warnings, paging metadata and
anything you add later. A status code cannot express "it worked, and you should
know something"; `messages` can.

The third row is not a trade, it is a defect. Verified in
[VERIFICATION.md](VERIFICATION.md): Cloudflare answers `403`, `400` and `404`
with its envelope attached, while Slack answers `200` for `not_authed`. **If
you want an envelope, take Cloudflare's version.** Carrying it instead of a
status code breaks `raise_for_status()`, retry middleware, caches and every
error-rate dashboard pointed at your service.

### Who owns the time budget?

| | Choice |
|---|---|
| **Most HTTP APIs** | Each hop picks its own timeout. They compose by accident. |
| **gRPC** | The caller sets a deadline; it propagates down the call tree as a recomputed timeout. |
| **Azure** | Work over ~1s becomes an LRO: `202` plus a status monitor the client polls. |

The HTTP default is the broken one. A leaf service keeps working for a request
whose originator gave up ten seconds ago, which is how a system falls over under
load. [gRPC's propagated deadline](apis/grpc/API.md#deadlines-the-idea-worth-taking)
fixes it at the protocol level; [Azure's
LRO](apis/microsoft-azure/API.md#long-running-operations) fixes it by making
slow work an addressable resource instead of a held-open connection.

If you are building over HTTP and can do neither, at least pass a deadline
header down your own call tree and honour it.

### Custom actions

| | Choice |
|---|---|
| **Google** | `POST /v1/books/456:archive` — a colon-delimited verb. |
| **Everyone else** | A subresource, a status field, or a dedicated resource. |

The colon is legal and confuses proxies, log parsers and OpenAPI tooling.
**Prefer modelling the action as a resource** (`POST /books/456/archive`), or as
a state transition on a field you already have.

---

## Part 3: the checklist

Before you publish v1. Most of it is mechanical, so
[`scripts/review-openapi.py`](scripts/review-openapi.py) checks the mechanical
part against an OpenAPI description and prints the rest as manual checks:

- [ ] IDs are opaque, type-prefixed strings.
- [ ] One casing convention, used in requests and responses alike.
- [ ] Timestamps are ISO 8601 with an offset.
- [ ] Every list endpoint paginates, with a maximum page size and exactly one
      end-of-collection signal.
- [ ] Every error carries a stable machine-readable code, a human message, a
      documentation link, and the field at fault where there is one.
- [ ] The top-level error vocabulary is small enough to handle exhaustively.
- [ ] Writes are safe to retry, by idempotency key or by construction.
- [ ] Rate-limit headers appear on successful responses too.
- [ ] Callers can pin a version, and an unversioned request gets the oldest
      supported one.
- [ ] You have decided 403-versus-404 for forbidden resources, and written down
      which and why.
- [ ] Nothing returns partial success.
- [ ] A `GET` returns an `ETag`, honours `If-None-Match`, and a `304` does not
      cost the caller rate limit.

---

## Sources

Distilled from the four reference files in [`apis/`](apis), each of which cites
the vendor documentation it came from. Where a claim here was measured against
a live API rather than read in a doc, the measurement is in
[VERIFICATION.md](VERIFICATION.md).
