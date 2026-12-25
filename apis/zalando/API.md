# API.md — Zalando RESTful guidelines

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will follow a numbered, enforceable guideline rather than one
> company's observed habits.
>
> **Pick this style when** many teams ship APIs that must look like one
> product, and you want rules a linter can check and a reviewer can cite. It is
> the most prescriptive entry here: every rule carries a number and a MUST,
> SHOULD or MAY.
>
> **Do not pick it wholesale.** Several of its rules are contrarian — no URL
> versioning, no `Link` header, 400 instead of 422 — and they are right *for an
> organisation that enforces them uniformly*. Adopting three of them at random
> gets you the cost without the consistency.

## Identity in one line

API-first with an OpenAPI contract reviewed before any code, `snake_case`
everywhere, problem+json for every error, and versioning avoided rather than
versioned.

---

## Rules

Rule numbers are Zalando's own, so you can cite them in a review.

### API first

- **MUST follow API first (#100):** define the API before implementing it, as
  OpenAPI, check it with a linter, and get review from peers *and from client
  developers* before integration. Publishing a spec for review after
  integration has started is named as bad practice.
- **MUST provide API specs using OpenAPI (#101)** as a single self-contained
  YAML file.
- **MUST publish the spec (#192)**, and **SHOULD monitor API usage (#193)**.
- The point is not the document. It is that the contract is reviewable by the
  people who will consume it, while changing it is still cheap.

### Naming

- **MUST use `snake_case` for property names (#118)**, matching
  `^[a-z_][a-z_0-9]*$`. Never `camelCase`.
- **MUST use `snake_case` for query parameters (#130).**
- **MUST use `kebab-case` for path segments (#129)**, matching
  `^[a-z][a-z\-0-9]*$`.
- **SHOULD use `kebab-case` with uppercase separate words for HTTP headers
  (#132)**, e.g. `X-Flow-ID`.
- Four conventions for four namespaces is more discipline than most APIs
  manage, and it means you can tell what kind of name you are looking at from
  its shape alone. Compare [Twilio](../twilio/API.md#do-not-copy), which mixes
  two casings in one request/response pair by accident.
- **SHOULD declare enum values as `UPPER_SNAKE_CASE` (#240)**, except
  externally sourced values such as ISO 639-1 codes.
- **MUST pluralize resource names (#134).** A singleton is modelled as a
  collection with `minItems = maxItems = 1`.
- **SHOULD pluralize array names (#120)**; object names stay singular.
- **MUST use domain-specific resource names (#142):** `sales-order-items`, not
  `order-items`.
- **MUST keep URLs verb-free (#141)** and **MUST avoid actions — think about
  resources (#138).**
- **MUST use common field names (#174):** `id` is an opaque string;
  references are `xyz_id` (`partner_id`, not `partner_number`).
- **SHOULD name date fields with a type indicator or `_at` suffix (#235):**
  `created_at`, not `created`.
- **MUST stick to conventional query parameters (#137):** `q`, `sort`,
  `fields`, `embed`, `offset`, `cursor`, `limit`. Don't invent a synonym for
  paging on every endpoint.

### Errors

- **MUST support problem JSON (#176).** RFC 9457,
  `application/problem+json`, and **every endpoint must be able to return it**
  for 4xx and 5xx. See [the RFC 9457 file](../rfc9457/API.md) for the format
  itself.
- A deliberate divergence from the RFC: Zalando says problem `type` and
  `instance` identifiers **are not meant to be resolved**, and proposes
  *relative* URIs such as `/problems/out-of-stock`. Absolute URIs are "not
  forbidden but strongly discouraged". The RFC recommends absolute; Zalando
  argues a type identifier is an identifier, and dressing it as a fetchable URL
  invites clients to fetch it.
- **MUST NOT expose stack traces (#177).** They are implementation details and
  leak sensitive information.
- **MUST specify all success and service-specific error responses (#151).**

### Status codes

- **MUST use only official HTTP status codes (#243)**, consistent with their
  registered semantics. No Nginx-invented codes.
- **SHOULD only use the most common status codes (#150)**, and **MUST use the
  most specific one (#220).**
- **MUST use `207` for batch or bulk requests (#152)** — the whole response is
  `207` unless the failure is not item-specific. An explicit rejection of
  returning `200` for a batch where some items failed.
- **MUST use `429` with headers for rate limits (#153):** `Retry-After` in
  seconds, or the `X-RateLimit-Limit` / `-Remaining` / `-Reset` trio. Note
  their `X-RateLimit-Reset` is **relative seconds**, not
  [GitHub's epoch](../github/API.md#rate-limits) — if you copy the header
  names, pick one meaning and document it.
- **MUST preserve end-to-end semantics of status codes (#256):** middleware
  must not answer `404` for a missing route; use `502`, `503` or `504`. So a
  `404` always means "the resource is not there", never "the gateway is
  confused".
- **SHOULD be careful interpreting `404` (#257).**
- **`422` is marked do-not-use** — `400` covers semantic validation too. This
  is contrarian; most of this repo's other styles use `422`. The argument is
  that one code for "your request was wrong" is easier to handle than two with
  a blurry boundary.
- **SHOULD NOT use redirection codes (#251):** `303`, `307`, `308` are
  do-not-use; `304` is the exception.

### Compatibility, and where they break with Postel

- **MUST NOT break backward compatibility (#106).** Either extend compatibly,
  or run a new version with a deprecation plan.
- **SHOULD prefer compatible extensions (#107):** add only optional fields,
  never remove a field, never change a field's meaning.
- **MUST prepare clients to accept compatible extensions (#108):** ignore
  unknown fields *without dropping them* before a `PUT`, tolerate new enum
  values, handle undocumented status codes, follow `301`.
- **SHOULD design APIs conservatively (#109):** servers **should reject**
  unknown input fields with `400` rather than ignore them. The guideline calls
  this "a specific deviation from Postel's Law", and it is the most interesting
  judgement in the document: be liberal in what you accept as a *client*, and
  strict as a *server*, because a server that silently ignores a misspelled
  field turns a typo into data loss nobody notices.
- **MUST treat OpenAPI objects as open by default (#111):**
  `additionalProperties: false` must not be declared.
- **MUST always return JSON objects as top-level structures (#110)** — never a
  bare array — so you can add pagination or metadata later without breaking
  anyone. The rule that makes #107 possible.
- **SHOULD use open-ended enums (#112)** for output values likely to grow.

### Versioning, which they would rather you didn't

- **SHOULD avoid versioning (#113).** The document says they "discourage
  versioning by all means"; a new resource variant or a new endpoint is
  preferred, and a new version in the same service is "last resort".
- **MUST use media type versioning when versioning is unavoidable (#114):**
  `application/x.<custom-media-type>+json;version=<version>`, negotiated via
  `Accept`, with `Content-Type` added to `Vary`. Stay on plain
  `application/json` until a breaking change is genuinely needed.
- **MUST NOT use URL versioning (#115)**, e.g. `/v1/customers`, because it
  couples clients to the version and breaks link-based navigation.
- **MUST use semantic versioning for the spec document (#116)** (`info.version`).
- This is the sharpest disagreement in this repo. Every other style here puts a
  version in a path or a header; Zalando's position is that a version is a
  symptom, and the cure is a contract extensible enough not to need one.

### Pagination

- **MUST support pagination (#159)** for lists that may exceed "just a few
  hundred entries".
- **SHOULD prefer cursor-based and avoid offset-based (#160).** The cursor is
  opaque and must not be inspected or constructed by clients.
- **SHOULD use pagination links (#161)** and the **pagination response page
  object (#248)**: `self`, `first`, `prev` (omitted on the first page), `next`
  (omitted on the last), `last`, plus `items`. Only `items` is required.
- **SHOULD avoid a total result count (#254)** — costly, and hard to remove
  later. If clients need it, let them ask with `Prefer: return=total-count`
  (#181 MAY), so the expensive query only runs on request.
- **MUST use full absolute URIs in links (#217).**

### JSON

- **MUST use JSON with a top-level object (#167)**, also complying with
  RFC 7493: UTF-8, valid Unicode, unique member names.
- **MUST use the same semantics for `null` and absent properties (#123).** The
  only exception is JSON Merge Patch. This kills an entire category of bug: no
  client ever has to distinguish "absent" from "explicitly null".
- **MUST NOT use `null` for booleans (#122)** — use a named enum. **SHOULD NOT
  use `null` for empty arrays (#124)** — use `[]`.
- **MUST use RFC 3339 date formats (#169)**, uppercase `T` and `Z`, UTC with no
  offset: `2015-05-28T14:07:17Z`. **SHOULD choose `date-time`, `date`,
  `time-local` or `date-time-local` deliberately (#255).**
- **MUST use the common money object (#173):** `amount` (number, format
  `decimal`) plus `currency` (format `iso-4217`). Money is a **closed type** —
  do not extend it by inheritance; compose instead (`price`,
  `discounted_price`). Amounts **must not be parsed as float or double**.
- **MUST define a format for number and integer types (#171)** and **MUST use
  standard formats (#238)**.
- **MUST use ISO codes (#170):** 3166-1 alpha-2 countries, 639-1 languages,
  BCP 47 tags, 4217 currencies. Don't invent an enum for something ISO already
  numbered.
- **SHOULD use standard media types (#172).**

### Hypermedia

- **MUST use REST maturity level 2 (#162).** **MAY use level 3 / HATEOAS
  (#163)** — but "we do not generally recommend" it, because API-first already
  documents the links and a generic hypermedia client is "a theoretical
  concept".
- **MUST use common hypertext controls (#164):** an object with `href`, link
  names from the IANA relation registry with hyphens replaced by underscores.
- **SHOULD use simple hypertext controls (#165)** — a plain URI string — for
  pagination and `self` links.
- **MUST NOT use the `Link` header with JSON media types (#166)**, which is a
  direct rejection of [GitHub's pagination](../github/API.md#pagination). The
  argument: a JSON document should carry its own links where a JSON client will
  look for them.

### Governance

The part most vendor docs have no equivalent for, and arguably the most useful.

- **An audience classification (#219):** every API declares `x-api-audience` —
  component-internal, business-unit-internal, company-internal, external.
  Review obligations follow from it, so "who is allowed to depend on this" is
  part of the spec rather than folklore.
- **A functional naming schema (#223–#225)** for hostnames and scopes.
- **A mandatory `X-Flow-ID` header (#233)** for tracing a request across
  services.
- **`Cache-Control: no-store` by default, `Expires` forbidden (#227).**
- **An `Idempotency-Key` header (#230, MAY)**, flagged honestly as not an RFC
  standard.
- **Deprecation as a process, not a header (#185–#191):** obtain client
  approval before shutdown (#185), collect partner consent on the timescale
  (#186), reflect it in the spec with a sunset date (#187), monitor usage of
  anything scheduled for sunset (#188), add `Deprecation` and `Sunset` headers
  (#189) and monitor for them as a client (#190), and **MUST NOT start using a
  deprecated API (#191)**. The headers are explicitly not a substitute for
  consent.

---

## Recognisable markers

1. `snake_case` bodies, `snake_case` query parameters, `kebab-case` paths.
2. No version anywhere in the URL.
3. `application/problem+json` on every error, with relative `type` URIs.
4. A money object of `amount` plus ISO 4217 `currency`, never a float.
5. `X-Flow-ID` on every request and an `x-api-audience` on every spec.

---

## Do not copy

- **Picking rules à la carte.** The value is uniformity across hundreds of
  APIs. Three Zalando rules bolted onto a GitHub-shaped API gives you two
  conventions and no consistency.
- **Media type versioning (#114), unless you mean it.**
  `application/x.order+json;version=2` is correct, and almost no tooling,
  gateway, CDN or client generator handles it well. URL or header versioning is
  worse theory and better practice. If you cannot enforce `Vary: Content-Type`
  end to end, you will serve the wrong version from a cache.
- **Banning `422` (#243/#150).** Defensible inside one organisation, confusing
  outside it — `422` is widely understood and in the IANA registry. The
  underlying rule (only registered codes, used per their semantics) is the part
  to keep.
- **Banning the `Link` header (#166).** Fine as a house rule; do not read it as
  a verdict on GitHub, whose header-based pagination works and whose clients
  expect it.
- **`amount` as a JSON `number` with `format: decimal` (#173).** The format
  annotation does not change the fact that a JSON number is an IEEE double, and
  the guideline has to add a separate instruction not to parse it as a float —
  which is an admission that the type is wrong. Send a decimal **string**. See
  [UNIVERSAL.md](../../UNIVERSAL.md#naming-and-types).
- **The full governance apparatus, at small scale.** Audience classifications,
  functional naming schemas and consent-based deprecation are how you run
  hundreds of APIs across dozens of teams. On five services they are overhead.

---

## Sources

[Zalando RESTful API Guidelines](https://opensource.zalando.com/restful-api-guidelines/),
read 2026-12-25 across seven windows of the single-page document. Rule numbers
and MUST/SHOULD/MAY levels are as the page states them.

Read verbatim: #100–#184 broadly, including API-first, all naming rules, errors,
status codes, compatibility and versioning (#106–#116), pagination
(#159–#161, #248, #254), JSON conventions and hypermedia.

**Weaker provenance, flagged rather than dropped:** the deprecation rules
#185–#193, including the exact wording on `Deprecation` and `Sunset` headers
and the remark discouraging `Link rel=sunset`, came from a summary of a section
not read verbatim. Treat the deprecation subsection as the least certain part
of this page.

Not found: no dedicated rule on abbreviations, despite being asked for — only
the `ID` exception for headers (#132) and the `customer_number` exception
(#174). The events sections and appendices were not read.
