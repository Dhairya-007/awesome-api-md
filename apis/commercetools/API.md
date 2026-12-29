# API.md — commercetools style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the commercetools
> Composable Commerce HTTP API.
>
> **Pick this style when** your resources are large, deeply structured
> documents edited by many clients and background processes at once — a
> product catalogue, carts, orders — so updates must be small, ordered,
> atomic and conflict-checked, and environments (dev, staging, prod) must be
> kept in sync by keys you choose.
>
> **Do not pick it when** a plain `PATCH` with a partial document would do.
> Update actions are a whole vocabulary to learn per resource.

## Identity in one line

`POST /{projectKey}/{resource}/{id}` with `{ version, actions: [...] }`,
`key=` addressing beside platform `id`s, `{ typeId, id }` references with
`expand=` to inline them, `where=` predicates, and errors as an array of
coded objects.

---

## Rules

### Hosts and projects

- **One host per region, fully isolated**, and the tenant (project) first in
  the path:

  ```text
  https://api.europe-west1.gcp.commercetools.com/{projectKey}/products
  https://api.us-east-2.aws.commercetools.com/{projectKey}/carts/{id}
  ```

  "No data is transferred between" regions; accounts are per region.
- Keep retired hostnames working as aliases, and say they are deprecated.
- Reject malformed transport outright: a body on a method that does not allow
  one, an `Upgrade` header, or URL plus headers over about 15 KB.
- HTTPS only, TLS 1.2 minimum; publish the cipher suites clients may rely on.
  A plain-HTTP request gets a `404`.

### Identifiers: yours and theirs

- Every resource has a platform-generated, immutable `id` — and may have a
  client-chosen `key`. Address either in the path:

  ```text
  GET  /{projectKey}/products/{id}
  GET  /{projectKey}/products/key={key}
  POST /{projectKey}/products/key={key}
  ```

- Recommend `key` for anything that must match across environments: IDs
  differ between projects, keys do not. (For orders, `orderNumber` plays the
  role of `key` and is immutable once set.)

### Updates are ordered lists of actions

The defining idea.

- Update a resource by `POST` to its URL with the **expected version** and a
  list of named actions:

  ```jsonc
  // POST /{projectKey}/products/{id}
  {
    "version": 1,
    "actions": [
      { "action": "setTitle", "title": "My title" },
      { "action": "setText",  "text":  "My text" }
    ]
  }
  ```

- Actions apply **in order** and **atomically** — all succeed or the whole
  request is rejected. Each resource documents its own action set
  (`setTitle`, `changeName`, `addVariant`, `publish`, ...).
- Offer dedicated endpoints for transitions that cannot be combined with
  other actions.
- The response is the updated resource with its new `version`.

### Optimistic concurrency, without ETags

- Every resource has a `version`. **Every update and delete must send the
  current version**; a mismatch is `409` with `ConcurrentModification`, which
  carries `currentVersion`:

  ```jsonc
  {
    "statusCode": 409,
    "message": "Object 6f5d... has a different version than expected. Expected: 1 - Actual: 2.",
    "errors": [ { "code": "ConcurrentModification", "message": "...", "currentVersion": 2 } ]
  }
  ```

- Background processes may bump the version too: tell clients **not** to
  assume it increments by one per request.

### Consistency, stated per feature

- Guarantee read-after-write on the resource itself.
- List exactly which derived data is **eventually** consistent (discounted
  prices, search indexes, inherited associates, subscription changes taking
  up to a minute) so nobody files a bug about a delay you designed.
- After a `500`, say the action may still have completed and how to check —
  for creates, query by the unique identifier the client supplied.

### References and expansion

- Point at other resources with a typed reference: `{ "typeId":
  "product-type", "id": "..." }`.
- `expand=productType` (dot paths, e.g. `expand=customer.customerGroup`, at
  most three levels) adds the referenced object under an `obj` field, beside
  the reference, so the shape of the parent never changes.

### Queries

- Filter with a **predicate language** in `where`, combinable by repeating
  the parameter:

  ```text
  GET /{projectKey}/orders?where=lineItems(variant(attributes(name="color" and value="blue")))
  ```

  Each endpoint documents which fields predicates may use.
- `sort=key asc`; for localized fields `sort=name.en-US asc`.
- `limit` 0–500 (default 20), `offset` up to 10,000. Lists return
  `{ limit, offset, count, total, results }`.
- Make totals opt-out — `withTotal=false` — and cap `total` for predicate
  queries.
- **Document the safe way to iterate everything**: sort by `id`, skip
  totals, and page with `where=id > "<lastId>"` instead of offsets.
- Warn that unknown query parameters are silently ignored.

### Data types

- Money: `{ "type": "centPrecision", "currencyCode": "EUR", "centAmount":
  4200, "fractionDigits": 2 }` — `centAmount` an int64 in minor units, with a
  separate high-precision type for more fraction digits.
- Localized text is an object keyed by locale: `{ "de": "Hundefutter", "en":
  "dog food" }`.
- Responses are **sparse**: absent fields mean "not set", never `null`.
  Clients must ignore unknown fields; adding fields is backward-compatible.

### Errors

- One envelope for every API: `statusCode`, `message` (the first error's
  message) and an `errors` array of objects discriminated by `code`, each
  with its own extra fields:

  ```jsonc
  {
    "statusCode": 400,
    "message": "First error message.",
    "errors": [
      { "code": "SyntaxError",   "message": "First error message." },
      { "code": "SemanticError", "message": "Second error message." }
    ]
  }
  ```

- Codes are PascalCase nouns grouped under a status: `400`
  (`InvalidInput`, `InvalidField`, `RequiredField`, `DuplicateField`,
  `ReferenceExists`, `MoneyOverflow`, `QueryTimedOut`, ...), `401`
  (`invalid_token`), `403` (`insufficient_scope`), `404`
  (`ResourceNotFound`), `409` (`ConcurrentModification`, `SearchNotReady`),
  `413` (`ContentTooLarge`), `429` (non-production projects only).

### Authorization

- OAuth 2.0 client credentials at `POST https://{auth_host}/oauth/token`
  with Basic auth and `grant_type=client_credentials&scope=manage_project:{projectKey}`;
  tokens last 48 hours by default.
- Scopes are `permission:{projectKey}`; `manage_project:{projectKey}` is
  always valid for everything.

### Notifications

- Deliver to message queues, not URLs: SQS, SNS, EventBridge, Azure Service
  Bus, Event Grid, Pub/Sub, Confluent Cloud — or as CloudEvents.
- Payloads are messages, resource changes or events. Dedupe on `resource.id`
  + `sequenceNumber` (messages) or `resource.id` + `version` +
  `notificationType` (changes); order by the same fields.
- At-least-once, unordered; retry 48 hours on temporary errors, then drop.
  Expose a health endpoint per subscription.

---

## Recognisable markers

1. `{ "version": n, "actions": [ { "action": "setX", ... } ] }` updates.
2. `/{projectKey}/products/key={key}` beside `/{id}`.
3. `{ "typeId": "...", "id": "...", "obj": {...} }` with `expand=`.
4. `where=` predicates and `withTotal=false`.
5. `{ statusCode, message, errors: [ { code: "ConcurrentModification" } ] }`.

---

## Do not copy

- **Updates and deletes without `PATCH` or `If-Match`.** The API "does not use
  `ETag` and `If-Match` HTTP headers"; version lives in the body, invisible to
  caches and proxies. Put the version in `If-Match` and accept action lists
  as a `PATCH` media type.
- **Misspelled fields ignored.** "Misspelled optional fields within the
  `actions` array are treated as additional fields and ignored" — and unknown
  query parameters too. Reject unknown fields with `400`.
- **Offset pagination with a 10,000 ceiling.** The docs themselves tell you to
  iterate by `where=id >`. Make that the cursor.
- **Rate limits only outside production.** Clients first meet `429` after a
  production incident on someone else's side. Publish limits everywhere.
- **Two casings in one error vocabulary.** `ConcurrentModification` beside
  OAuth's `invalid_token`. Pick one.

---

## Sources

commercetools documentation, read 2026-12-29:
[general concepts](https://docs.commercetools.com/api/general-concepts) ·
[errors](https://docs.commercetools.com/api/errors) ·
[query predicates](https://docs.commercetools.com/api/predicates/query) ·
[types](https://docs.commercetools.com/api/types) ·
[authorization](https://docs.commercetools.com/api/authorization) ·
[subscriptions](https://docs.commercetools.com/api/projects/subscriptions) ·
[products](https://docs.commercetools.com/api/projects/products) ·
[API reference RAML](https://github.com/commercetools/commercetools-api-reference)
(`ErrorResponse`, `ErrorObject`, `ConcurrentModificationError`, `Money`,
`CentPrecisionMoney`, `Reference`, `PagedQueryResponse`, and the
`ErrorResponse` / `CentPrecisionMoney` examples)

The `invalid_token` / `insufficient_scope` codes are the `discriminatorValue`s
of `InvalidTokenError` and `InsufficientScopeError` in the RAML.

Not verified: the ConcurrentModification example
body (assembled from the type definition's message template); whether delete
takes `version` as a query parameter; rate-limit header names; the exact
`errors` content for `429`.
