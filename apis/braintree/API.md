# API.md — Braintree GraphQL style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a payments API that behaves like Braintree's
> GraphQL API. Pair it with [graphql](../graphql/API.md) for the general
> GraphQL conventions; this file covers what Braintree adds on top.
>
> **Pick this style when** you are building a payments or money-movement API
> in GraphQL and need the things plain GraphQL leaves out: a date-pinned
> version, idempotent mutations, machine-readable error classes, and a way to
> migrate clients off an older REST/SDK ID scheme.
>
> **Do not pick it when** your clients rely on HTTP status codes or caches.
> Braintree answers `200` to everything and sends every operation as `POST`.

## Identity in one line

One `POST /graphql` endpoint, a required `Braintree-Version: YYYY-MM-DD`
header, mutations that take `input` and return a `Payload` with
`clientMutationId`, an `apiRequestKey` for idempotency, and errors classed by
`extensions.errorClass`.

---

## Rules

### Transport

- One endpoint per environment, `POST` for queries and mutations alike:

  ```text
  https://payments.sandbox.braintree-api.com/graphql
  https://payments.braintree-api.com/graphql
  ```

- Body: `{ "query": "<one GraphQL document>", "variables": { ... } }`,
  `Content-Type: application/json`.
- **Require a dated version header** on every request:

  ```text
  Braintree-Version: 2026-01-15
  ```

  Recommend the date the integration was started. GraphQL schemas evolve
  additively, but the header still gives you a lever for the change you
  cannot make additively.
- Authenticate server calls with `Authorization: Basic base64(public_key:private_key)`;
  client-side credentials (tokenization keys, client tokens, access tokens)
  use `Bearer`.

### Responses

- Top-level `data`, `errors` and `extensions`; partial success is allowed.
- **Put a `requestId` in `extensions` on every response** — the handle for
  support, independent of whether anything failed.
- Each error carries `message`, `locations`, `path` and `extensions`:

  ```jsonc
  {
    "data": { "chargePaymentMethod": null },
    "errors": [
      {
        "message": "Amount must be greater than zero.",
        "locations": [ { "line": 2, "column": 3 } ],
        "path": [ "chargePaymentMethod" ],
        "extensions": {
          "errorClass": "VALIDATION",
          "legacyCode": "81531",
          "inputPath": [ "input", "transaction", "amount" ]
        }
      }
    ],
    "extensions": { "requestId": "a1b2c3d4-..." }
  }
  ```

- `errorClass` is a short closed set to branch on (`AUTHENTICATION`,
  `AUTHORIZATION`, `VALIDATION`, `NOT_FOUND`, `RESOURCE_LIMIT`,
  `NOT_IMPLEMENTED`, `INTERNAL`, ...). `legacyCode` maps to the codes older
  SDK integrations already handle. `inputPath` points into the **input
  object**, not the response — the field a form should highlight.
- `message` is "not intended to be parsed." Say it in those words.

### Mutations: input, payload, clientMutationId

- Every mutation takes a single `input` argument of a named input type and
  returns a named payload type:

  ```graphql
  chargePaymentMethod(input: ChargePaymentMethodInput!): TransactionPayload
  captureTransaction(input: CaptureTransactionInput!): TransactionPayload
  refundTransaction(input: RefundTransactionInput!): RefundTransactionPayload
  vaultPaymentMethod(input: VaultPaymentMethodInput!): VaultPaymentMethodPayload
  ```

- Every input accepts a `clientMutationId` (up to 255 characters) that the
  payload echoes, so a client batching several mutations can match results to
  requests.
- Name mutations verb-first after the business action, not the resource:
  `authorizePaymentMethod`, `chargePaymentMethod`, `captureTransaction`,
  `reverseTransaction`, `refundTransaction`.

### Idempotency inside the input

- Money-moving inputs take an **`apiRequestKey`**:
  - A new key is processed normally.
  - A repeat of a key whose first request created a transaction returns **that
    transaction in its current status** — not a stale copy of the first
    response.
  - A repeat must have identical input and must arrive **after** the first
    completes; in flight or with different input it is a `VALIDATION` error.
  - Keys last **30 days**, then count as new.
  - If the first attempt failed with `AUTHENTICATION`, `AUTHORIZATION`,
    `NOT_FOUND`, `RESOURCE_LIMIT` or `NOT_IMPLEMENTED` and created nothing, the
    key is not consumed.
- Write all of that into the field's description in the schema, where
  generated clients will show it.

### IDs and migration

- Objects implement `Node` with a global `id`, and also expose a `legacyId`
  — the ID older SDKs used. Provide a lookup from legacy to global IDs
  (`idsFromLegacyIds`, 1–50 pairs per call).
- Tell clients the global ID format "is not a contract"; they must not parse
  it.
- Global IDs are unique across types; legacy IDs "may have the same legacy ID"
  across different kinds of object. That difference is the reason to migrate.

### Payments domain

- Distinguish **single-use** payment methods (from the client SDK; expire
  after 3 hours or one use) from **multi-use** vaulted ones. Vaulting
  consumes the single-use method and returns a new multi-use ID.
- Keep the payment details **as they were** on the transaction
  (`paymentMethodSnapshot`) separate from the current vaulted method
  (`paymentMethod`, `null` if none was vaulted).
- A transaction's `status` is a closed enum (`AUTHORIZING`, `AUTHORIZED`,
  `SUBMITTED_FOR_SETTLEMENT`, `SETTLING`, `SETTLED`, `SETTLEMENT_CONFIRMED`,
  `SETTLEMENT_PENDING`, `SETTLEMENT_DECLINED`, `PROCESSOR_DECLINED`,
  `GATEWAY_REJECTED`, `FAILED`, `VOIDED`, `AUTHORIZATION_EXPIRED`) with a
  `statusHistory` list of events, each with `status`, `timestamp` and
  `amount`.
- `reverseTransaction` voids if funds have not moved and refunds if they have,
  so the client does not need to know which.
- Money: `MonetaryAmount { value, currencyCode }`, where `value` is the
  `Amount` scalar — a whole number or a number with exactly two or three
  decimals. Timestamps are ISO 8601 in UTC with microsecond precision.

### Lists

- Relay connections: `edges { cursor node }`, `pageInfo { hasNextPage }`,
  arguments `first` and `after`:

  ```graphql
  transactions(input: $criteria, first: 20, after: "cursor-for-last-transaction-in-list")
  ```

- Search takes a criteria **input object** rather than many arguments.

---

## Recognisable markers

1. `Braintree-Version: YYYY-MM-DD` on a GraphQL endpoint.
2. `extensions.requestId` on every response.
3. `extensions.errorClass` + `legacyCode` + `inputPath` in each error.
4. `apiRequestKey` in money-moving inputs, valid 30 days.
5. `legacyId` beside global `id` on every node.

---

## Do not copy

- **`200` for every failure.** Monitoring, load balancers and retry
  middleware all see success. Return `4xx`/`5xx` when the whole operation
  failed, as `application/graphql-response+json` allows (see the
  [graphql](../graphql/API.md) file for the rule and its source).
- **Deprecated duplicates kept in place.** `errorType` beside `errorClass`,
  `currencyIsoCode` beside `currencyCode`, `idFromLegacyId` beside
  `idsFromLegacyIds`. Remove deprecated fields on a published schedule.
- **Idempotency key per mutation input.** Each input type must re-document
  `apiRequestKey`; a header would apply uniformly.
- **An in-flight duplicate as a `VALIDATION` error.** It is a conflict, not a
  bad input. Give it its own error class so clients know to wait and retry.
- **`Amount` as a string-typed decimal with a fixed number of places.** Two or
  three decimals depending on currency is a rule clients must reimplement.
  Use minor units, or publish the exponent per currency.

---

## Sources

Braintree documentation, read 2026-12-29:
[making API calls](https://developer.paypal.com/braintree/graphql/guides/making_api_calls/) ·
[payment API concepts](https://developer.paypal.com/braintree/graphql/guides/concepts/) ·
[pagination and Relay connections](https://developer.paypal.com/braintree/graphql/guides/connections/) ·
[migrating from a server SDK integration](https://developer.paypal.com/braintree/graphql/guides/migrating/) ·
[guides index](https://developer.paypal.com/braintree/graphql/guides/) ·
[GraphQL schema](https://github.com/braintree/graphql-api/blob/master/schema.graphql)
(`ChargePaymentMethodInput.apiRequestKey`, `clientMutationId`,
`TransactionPayload`, the mutation list, `PaymentStatus`,
`PaymentStatusEvent`, `MonetaryAmount`, `Amount`, `Timestamp`,
`idsFromLegacyIds`)

Not verified: the full `errorClass` list (the guide names `AUTHENTICATION`,
`VALIDATION`, `NOT_FOUND`; the schema's `apiRequestKey` text adds
`AUTHORIZATION`, `RESOURCE_LIMIT`, `NOT_IMPLEMENTED`, `INTERNAL`); the error
example above (message, `legacyCode` and IDs are illustrative); the
`Braintree-Version` date shown; webhook conventions, rate limits and request
timeouts, which were not on the pages read.
