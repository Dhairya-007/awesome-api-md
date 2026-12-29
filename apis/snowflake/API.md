# API.md — Snowflake SQL API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like Snowflake's SQL API
> (`/api/v2/statements`).
>
> **Pick this style when** your API runs caller-supplied work of unpredictable
> duration (queries, reports, exports), must answer fast ones synchronously
> and slow ones by handle, and returns tabular results too large for one
> response.
>
> **Do not pick it when** you are exposing resources. This is one endpoint that
> runs a language; everything interesting is in the statement text.

## Identity in one line

One `POST /api/v2/statements` that waits up to 45 seconds and then hands back a
`statementHandle` with a `202`; results as typed column metadata plus rows of
strings, split into numbered partitions; and safe resubmission through a
client `requestId` and `retry=true`.

---

## Rules

### One endpoint, three verbs

- Run work with `POST /api/v2/statements`. Read status and results with
  `GET /api/v2/statements/{statementHandle}`. Stop work with
  `POST /api/v2/statements/{statementHandle}/cancel`. That is the whole API.
- Send execution context in the body, beside the statement, so a request is
  self-contained:

  ```json
  {
    "statement": "select * from orders where id = ?",
    "timeout": 60,
    "database": "SALES",
    "schema": "PUBLIC",
    "warehouse": "REPORTING_WH",
    "role": "ANALYST",
    "bindings": { "1": { "type": "FIXED", "value": "123" } },
    "parameters": { "query_tag": "nightly-report" }
  }
  ```

- Default every omitted context field to the user's own default
  (`DEFAULT_ROLE`, `DEFAULT_WAREHOUSE`, `DEFAULT_NAMESPACE`), and say that
  object names are case-sensitive and must match what a `SHOW` command returns.
- Cap execution with `timeout` in seconds; `0` means the maximum (604800).
- Require `Content-Type: application/json` and `Accept: application/json`, and
  ask clients to send a `User-Agent` that names their application.

### Take this: synchronous when fast, a handle when slow

- Wait for the statement, but not forever. If it finishes within 45 seconds,
  answer `200` with the results. If not, answer `202` with a status object:

  ```json
  {
    "code": "333334",
    "sqlState": "00000",
    "message": "...",
    "statementHandle": "e4ce975e-f7ff-4b5e-b15e-bf25f59371ae",
    "statementStatusUrl": "/api/v2/statements/e4ce975e-f7ff-4b5e-b15e-bf25f59371ae"
  }
  ```

- Return the status URL, not just the ID, so polling needs no URL building.
- Let the caller opt out of waiting with `async=true`, and tell them to pass it
  explicitly when they need asynchronous behaviour.
- Poll with the same `GET` until it stops answering `202`.

### Take this: idempotent resubmission with a request ID

- Accept a client-generated UUID as `requestId` on every call.
- To retry after a timeout or a dropped connection, resubmit the same request
  with the same `requestId` **and** `retry=true`. If the statement already ran,
  it is not run again.
- Make the retry flag explicit because it costs something: `retry=true` "adds
  processing overhead", so clients set it only when retrying.
- Tell clients which failures that recipe is for: retry `500` "using
  `requestId` and `retry`"; retry `429`, `502`, `503` and `504` with backoff;
  rebuild the request before retrying a `400`; get a new token before retrying
  a `401`.

### Results: metadata once, rows as strings, partitions by number

- Return a `ResultSet` with the column types in `resultSetMetaData.rowType` and
  the rows in `data` as arrays of strings:

  ```json
  {
    "code": "090001",
    "statementHandle": "536fad38-b564-4dc5-9892-a4543504df6c",
    "resultSetMetaData": {
      "numRows": 50000,
      "format": "jsonv2",
      "rowType": [
        { "name": "ROWNUM", "type": "FIXED", "length": 0, "precision": 38, "scale": 0, "nullable": false },
        { "name": "ACCOUNT_NAME", "type": "TEXT", "length": 1024, "precision": 0, "scale": 0, "nullable": false }
      ],
      "partitionInfo": [
        { "rowCount": 12288, "uncompressedSize": 124067, "compressedSize": 29591 },
        { "rowCount": 37712, "uncompressedSize": 414841, "compressedSize": 84469 }
      ]
    },
    "data": [["1", "customer1"], ["2", "customer2"]]
  }
  ```

- Ship partition 0 with the first response and the rest on request:
  `GET /api/v2/statements/{statementHandle}?partition=1`. Describe every
  partition up front (`rowCount`, sizes) so a client can fetch them in parallel
  and size its buffers.
- Send metadata once. Later partitions carry rows only.
- Compress partition responses (`Content-Encoding: gzip`).
- Return DML counts in `stats`: `numRowsInserted`, `numRowsUpdated`,
  `numRowsDeleted`, `numDuplicateRowsUpdated`.
- Mark a truncated result with its own code (`391908`, the result set was too
  large to return in full) instead of silently cutting rows.

### Bindings

- Bind values positionally: `?` placeholders mapped by `"1"`, `"2"`, … to
  `{"type": …, "value": …}`. Every `value` is a string, and the `type` is the
  database type (`FIXED`, `TEXT`, …), chosen to match the column.
- Never interpolate values into `statement`; bindings are how injection is
  prevented.

### Multiple statements

- Accept several semicolon-separated statements only when the caller states how
  many: `"parameters": {"MULTI_STATEMENT_COUNT": "3"}`, or `"0"` for "any
  number". A mismatch is an error ("Actual statement count … did not match the
  desired statement count …"), so a stray semicolon cannot smuggle in a second
  statement.
- Return one handle per statement in `statementHandles` and fetch each result
  separately.
- Stop at the first failure: "The statements after the statement with the error
  are not executed." Answer `422` with the failure status.

### Errors

- Put the vendor `code`, the ANSI `sqlState` and a `message` on **every** body,
  success or failure, alongside `statementHandle` and `statementStatusUrl`.
- Use `422` with a `QueryFailureStatus` for a statement that was accepted and
  then failed, and keep transport-level codes for transport problems:

  | Status | Meaning |
  |---|---|
  | `200` | Finished; a `ResultSet` follows |
  | `202` | Still running; a `QueryStatus` follows |
  | `400` | Malformed request payload |
  | `401` | Missing or invalid token |
  | `403` | Forbidden, including "API not enabled" |
  | `404` | No such endpoint |
  | `405` | Method not supported |
  | `408` | Statement timed out and was cancelled |
  | `415` | Unsupported `Content-Type` |
  | `422` | Statement failed during execution |
  | `429` | Rate or concurrency limit reached |
  | `500` / `503` / `504` | Server side; retry with backoff |

### Authentication

- Accept a bearer token and let the caller name its kind:
  `Authorization: Bearer <token>` with
  `X-Snowflake-Authorization-Token-Type: KEYPAIR_JWT`, `OAUTH` or
  `PROGRAMMATIC_ACCESS_TOKEN`. If the header is omitted, the server inspects
  the token.
- For key-pair auth, have the client sign its own short-lived JWT: `iss` is
  `ACCOUNT.USER.SHA256:<public key fingerprint>`, `sub` is `ACCOUNT.USER`, and
  the token is valid "for at most one hour after the token is issued, even if
  you specify a longer expiration time". No shared secret crosses the wire.
- Say exactly how identifiers are normalised: account and user in uppercase,
  periods in the account identifier replaced by hyphens.

---

## Recognisable markers

1. Everything through `POST /api/v2/statements`.
2. `202` with `statementHandle` and `statementStatusUrl` after 45 seconds.
3. `requestId` plus `retry=true` for safe resubmission.
4. `rowType` metadata with every value a string, paged by `?partition=N`.
5. `code` and `sqlState` on every body, including successes.

---

## Do not copy

- **Every value a string, in three epoch units.** Results return DATE as days
  since the epoch and TIMESTAMP as seconds with nine decimals; DATE bindings
  take milliseconds and TIME and TIMESTAMP bindings nanoseconds. Emit JSON
  numbers and booleans, and ISO 8601 for dates.
- **`nullable=false`.** It turns SQL NULL into the string `"null"`, which no
  client can tell apart from the word. Always send JSON `null`.
- **Error-style codes on success.** A successful result carries
  `"code": "090001"` and `"message": "successfully executed"`. Keep codes for
  failures; status and body already say it worked.
- **`408` for a server-side timeout.** `408 Request Timeout` means the client
  was too slow to send its request; here it means the statement ran too long.
  Return `200` or `422` with a timeout code.
- **`422` for a wrong media type.** The reference lists `422` for "only
  `application/json` is supported" as well as `415`. Use `415` alone.
- **No bindings in multi-statement requests.** "Snowflake does not currently
  support variable binding in multi-statement SQL requests", which pushes
  callers back to string interpolation exactly where it is most dangerous.

---

## Sources

Snowflake documentation, read 2026-12-29:
[submitting requests](https://docs.snowflake.com/en/developer-guide/sql-api/submitting-requests) ·
[handling responses](https://docs.snowflake.com/en/developer-guide/sql-api/handling-responses) ·
[submitting multiple statements](https://docs.snowflake.com/en/developer-guide/sql-api/submitting-multiple-statements) ·
[authenticating](https://docs.snowflake.com/en/developer-guide/sql-api/authenticating) ·
[SQL API reference](https://docs.snowflake.com/en/developer-guide/sql-api/reference)

Not verified: numeric rate or concurrency limits, and whether a `429` carries
`Retry-After`; the body of a `422` (no example `QueryFailureStatus` was on the
pages read); whether statements before a failing one in a multi-statement
request are committed or rolled back; the exact message of a `202`
(`"..."` above is a placeholder); and named `:name` bindings, which the
reference mentions but no page read demonstrates. Nothing here was tested
against the live API.
