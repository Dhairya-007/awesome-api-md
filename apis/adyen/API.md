# API.md — Adyen style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Adyen's Checkout API.
>
> **Pick this style when** the answer to a request is decided somewhere else
> (a card network, an issuer, a bank) and arrives later, so the synchronous
> response can only say "received" and the real outcome has to come by
> webhook. It suits payment orchestration, payouts and anything with a
> multi-step authentication dance in the middle.
>
> **Do not pick it when** your operations complete inside the request. The
> whole shape is built around a gap between "accepted" and "done"; without
> that gap it is ceremony.

## Identity in one line

A version number in every path, one reference (`pspReference`) that ties a
request, its modifications and its webhooks together, a `resultCode` that is
not the final word, and amounts always in minor units.

---

## Rules

### URLs and versions

- Put a whole-number version in the path: `/checkout/v72/payments`,
  `/bcl/v1/balanceAccounts`. Increment it per version; it is allowed to skip
  numbers.
- Ship a **breaking change only in a new version**. Breaking means: adding a
  required request field, removing an endpoint or field, renaming a field,
  changing a field's type, or changing a response's HTTP status code.
- Apply **non-breaking changes to every version at once**: a new endpoint, a new
  optional request field, a new response header. Old versions keep improving.
- Say up front whether adding a *response* field is breaking. Adyen treats it
  as non-breaking for its newer APIs and breaking for its classic ones. Decide
  once, for every API you own, and document it — then tell clients to ignore
  unknown fields.
- Keep older versions running "until you are ready to upgrade." Publish release
  notes per version.
- Give each live customer **its own hostname**: Adyen's live Checkout URL is
  `[prefix]-checkout-live.adyenpayments.com/checkout/[version]/[method]`, where
  the prefix is a hex random part plus the company name. Test uses one shared
  host, `checkout-test.adyen.com`, with no prefix.

### Modifications are sub-resources of the payment

- A follow-up action on a payment is a `POST` to a noun under the original
  reference: `POST /payments/{paymentPspReference}/captures`.
- The body repeats who is acting and how much:

  ```jsonc
  {
    "merchantAccount": "YourMerchantAccount",
    "amount": { "value": 2500, "currency": "EUR" },
    "reference": "your-capture-ref-001"
  }
  ```

- The response gives the modification **its own** reference and points back at
  the payment's — never reuse one for the other:

  ```jsonc
  {
    "status": "received",
    "pspReference": "993617895215577D",
    "paymentPspReference": "993617895204576J"
  }
  ```

- `status: "received"` means queued, not done. The outcome comes by webhook
  (a `CAPTURE` event); say so in the documentation for every modification.
- Let callers send **their own** `reference` alongside yours. Two references —
  yours (`pspReference`) and theirs (`merchantReference` / `reference`) — is
  what lets both sides reconcile without asking each other.

### Amounts

- Every amount is an object of `currency` (ISO 4217 code) and `value`
  (integer, **minor units, no decimal point**). GBP 10 is `1000`, JPY 10 is
  `10`, BHD 10 is `10000`.
- Publish your own decimals table and say where it overrides ISO 4217. Adyen
  does this for CLP, CVE, IDR and ISK; getting the exponent wrong is a 100x
  error.

### Result codes are not the final word

- The payment response carries a `resultCode`. Only four are final:
  `Authorised`, `Cancelled`, `Error`, `Refused`.
- Everything else is a step in a flow: `Received` (the initial state of every
  payment), `Pending`, `RedirectShopper`, `IdentifyShopper`, `ChallengeShopper`,
  `PresentToShopper`, `AuthenticationFinished`, `AuthenticationNotRequired`,
  `PartiallyAuthorised`. A client switches on the code to decide what to show
  the shopper next.
- When the result is not `Authorised`, add a `refusalReason`. Tell integrators
  not to show it to the shopper.
- Say plainly that **`200 OK` does not mean the payment succeeded** and that a
  status can still change after the result code arrives. Fulfil orders from the
  webhook, not the response.

### Errors

- One flat body, five fields, no wrapper:

  ```jsonc
  {
    "status": 422,                 // the HTTP status, repeated
    "errorCode": "<code>",         // your stable code, a string
    "message": "<short explanation>",
    "errorType": "validation",     // internal | validation | security | configuration
    "pspReference": "<reference>"  // optional: quote this to support
  }
  ```

- `errorType` is a closed set of four. `errorCode` is the specific cause.
- Return the `pspReference` in a response header too, so support can find a
  request even when the body is not one of yours.
- Do not store or bill a request that returned `4xx` or `5xx`. Adyen states
  "there is no charge for rejected payment requests"; make the same promise.
- Status codes as Adyen documents them: `400` malformed, `401` no valid
  credentials, `403` insufficient permissions (do not retry), `409` locked or
  already in progress, `413` body over 10 MB, `422` well-formed but invalid,
  `429` back off exponentially with jitter. `202` means accepted but not
  processed.

### Idempotency and transient errors

- Honour an `idempotency-key` request header (case-insensitive), at most 64
  characters. Recommend a v4 UUID, so two credentials on one account cannot
  read each other's replays.
- Scope keys to the **company account** and keep them 7 to 14 days.
- A replay of a finished request returns the first response. A duplicate that
  arrives **while the first is still running** gets `422` or `409` with error
  code `704`, "request already processed or in progress".
- Echo `idempotency-key` in the response so the client can confirm the request
  was handled idempotently.
- **Tell the client whether retrying is safe**, per response, with a header:
  `transient-error: true` means the error had no side effects and the same key
  may be reused later. Absent or `false` means do not retry. This is the idea
  most worth stealing — it removes the guesswork from every `409` and `5xx`.
- If the idempotency store itself is down, return `503` with code `703`,
  marked transient, rather than silently processing without protection.

### Webhooks

- `POST` JSON to the merchant's URL. The envelope is `live` (a test/live
  marker) and `notificationItems`, an array of `NotificationRequestItem`.
- Each item carries `eventCode` (`AUTHORISATION`, `CAPTURE`, ...), `success`
  (true or false), `pspReference`, `originalReference` (the payment a
  refund or capture belongs to), `eventDate` (ISO 8601), `reason` on failure,
  and `additionalData`.
- The receiver must answer `2xx` (`202` is fine) **within 10 seconds**, before
  doing any business logic. A slow or failing answer puts the event in a retry
  queue.
- Deliveries are at-least-once and unordered. Duplicates share `eventCode` +
  `pspReference`; tell receivers to dedupe on that pair and order by timestamp
  or `sequenceNumber`.
- Sign the payload with HMAC-SHA256, Base64-encoded. For standard webhooks the
  signature sits in `additionalData.hmacSignature`, computed over a
  colon-joined string of `pspReference`, `originalReference`,
  `merchantAccountCode`, `merchantReference`, `value`, `currency`, `eventCode`,
  `success`:

  ```text
  7914073381342284::TestMerchant:TestPayment-1407325143704:1130:EUR:AUTHORISATION:true
  ```

  Newer webhook types sign the raw body instead, in an `hmacsignature` header
  with a `protocol: HmacSHA256` header beside it. Prefer that — see *Do not
  copy*.

### Authentication

- An API key in the `x-API-key` header, or HTTP Basic with a web-service user
  named like `ws_123456@Company.YourCompanyAccount`.
- Keys are per environment: a live key is generated in the live Customer Area,
  never promoted from test.
- Let a credential carry an IP allowlist.

---

## Recognisable markers

1. `pspReference` on every response, and `paymentPspReference` on every
   modification pointing back at the payment.
2. `resultCode` with `RedirectShopper` / `ChallengeShopper` steps and only four
   final values.
3. `{ "value": 1000, "currency": "EUR" }` amounts in minor units.
4. `transient-error: true` telling the client a retry is safe.
5. Webhooks with `live` + `notificationItems` that must be answered with a `2xx`
   inside 10 seconds.

---

## Do not copy

- **Signing a hand-picked list of fields.** The standard webhook HMAC covers
  eight fields joined by colons, so everything in `additionalData` is
  unsigned and every receiver must rebuild the string in exactly the right
  order. Sign the raw body, as Adyen's newer webhooks do (and as
  [Standard Webhooks](../standard-webhooks/API.md) specifies).
- **Two meanings of "breaking."** A response field is non-breaking on new APIs
  and breaking on classic ones. Pick one rule for every API you ship.
- **`500` for a missing mandatory field.** Adyen's own table says `500` "is
  also returned for incorrect requests, such as a missing mandatory field."
  A caller's mistake is a `4xx`, always.
- **Two different status codes for the same condition.** "Already in progress"
  is `422` *or* `409`. Choose `409`.
- **A per-customer live hostname as a requirement.** It isolates tenants well
  but every SDK now needs a configuration step that test does not. If you do
  it, make the test environment use it too.

---

## Sources

Adyen documentation, read 2026-12-29:
[API idempotency](https://docs.adyen.com/development-resources/api-idempotency) ·
[response handling](https://docs.adyen.com/development-resources/response-handling) ·
[versioning](https://docs.adyen.com/development-resources/versioning) ·
[live endpoints](https://docs.adyen.com/development-resources/live-endpoints) ·
[API authentication](https://docs.adyen.com/development-resources/api-authentication) ·
[API credentials](https://docs.adyen.com/development-resources/api-credentials) ·
[currency codes and minor units](https://docs.adyen.com/development-resources/currency-codes) ·
[payment result codes](https://docs.adyen.com/online-payments/build-your-integration/payment-result-codes) ·
[capture](https://docs.adyen.com/online-payments/capture) ·
[webhooks overview](https://docs.adyen.com/development-resources/webhooks) ·
[webhook structure and types](https://docs.adyen.com/development-resources/webhooks/webhook-types) ·
[handle webhook events](https://docs.adyen.com/development-resources/webhooks/handle-webhook-events) ·
[verify HMAC signatures](https://docs.adyen.com/development-resources/webhooks/secure-webhooks/verify-hmac-signatures)

Not verified: the response-handling page gives the error fields as a table with
no example, so the JSON above is assembled from it; the HTTP status of a
capture response; the retry schedule for unacknowledged webhooks (on a
troubleshooting page not read); `merchantReference`, `merchantAccountCode` and
`amount` inside a webhook item come from the HMAC page's field list, not from a
documented payload; whether `success` is a JSON boolean or a string in the
payload; the `pspReference` values in the capture example are
illustrative; rate-limit numbers; and the current Checkout version (the
live-endpoints page mentions v69 in text and v72 in its example).
