# API.md — Datadog style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Datadog HTTP API.
>
> **Pick this style when** your API has two very different jobs — swallowing
> telemetry at enormous volume, and managing configuration at human speed —
> and you run the same API in several regional or sovereign deployments.
>
> **Do not pick it when** one major version is enough. Datadog serves `v1` and
> `v2` side by side with different conventions, and this file says which half
> to take.

## Identity in one line

Identical paths on many regional hosts, a write key (`DD-API-KEY`) separate
from a read/manage key (`DD-APPLICATION-KEY`), compressed intake endpoints that
answer `202` with `{"errors": []}`, JSON:API-shaped `v2` resources, and
`X-RateLimit-Name` naming the bucket.

---

## Rules

### One API, many sites

- Serve the **same paths on every regional host** and let the customer's site
  pick the host:

  | Site | API host |
  |---|---|
  | `app.datadoghq.com` | `https://api.datadoghq.com` |
  | `us3.datadoghq.com` | `https://api.us3.datadoghq.com` |
  | `us5.datadoghq.com` | `https://api.us5.datadoghq.com` |
  | `app.datadoghq.eu` | `https://api.datadoghq.eu` |
  | `ap1.datadoghq.com` | `https://api.ap1.datadoghq.com` |
  | `app.ddog-gov.com` | `https://api.ddog-gov.com` |

- Make the host a client configuration value (Datadog's clients default to the
  US site and are pointed elsewhere with `DATADOG_HOST`), and document every
  endpoint against every site.
- Publish a cheap key check — `GET /api/v1/validate` — so a client can confirm
  key and site together before sending data.

### Two keys, two privileges

- **`DD-API-KEY`** authenticates requests that write data — metrics, events,
  logs.
- **`DD-APPLICATION-KEY`**, sent together with the API key, is additionally
  required for requests that read data ("full access").
- Send both as custom headers:

  ```http
  DD-API-KEY: <api key>
  DD-APPLICATION-KEY: <application key>
  ```

- The split is worth copying: the credential you spread across a fleet of
  agents should be able to add data without also being able to read it back.

### Intake endpoints: accept fast, validate later

- Telemetry intake (`POST /api/v2/series`) returns **`202 Accepted`** with a
  body listing any problems, usually none:

  ```json
  { "errors": [] }
  ```

- Accept compressed bodies and say which encodings:
  `Content-Encoding: deflate` (the default), `gzip`, or `zstd1` on `v2`.
- Publish hard size limits for both forms: a 500 KB (512,000-byte) payload,
  and less than 5 MB (5,242,880 bytes) once decompressed.
- Document the cost of a data point (Datadog: about 100 bytes — 64-bit
  timestamp, 64-bit value, metric name, series) so clients can size batches.
- Do not rate-limit intake by request count. Datadog does not limit metric or
  log submission that way, and caps event submission per organisation (250,000
  events per minute); configuration endpoints are where per-request limits
  live.

  ```json
  {
    "series": [
      {
        "metric": "system.load.1",
        "type": 0,
        "points": [ { "timestamp": 1636629071, "value": 0.7 } ],
        "resources": [ { "name": "dummyhost", "type": "host" } ]
      }
    ]
  }
  ```

### Configuration endpoints (`v2`): JSON:API shape

- Version in the path: `/api/v1/...` and `/api/v2/...` coexist; new resources
  go to `v2`.
- Shape `v2` resources as JSON:API documents — `data` with `type`, `id`,
  `attributes`, `relationships`; related objects in `included`; counts in
  `meta`:

  ```json
  {
    "data": [ { "type": "users", "id": "...", "attributes": { }, "relationships": { } } ],
    "included": [ ],
    "meta": { "page": { "total_count": 0, "total_filtered_count": 0 } }
  }
  ```

- Page with `page[size]` (default 10, max 100) and `page[number]` (from 0).
  Report both the total and the total after filtering, so a UI can say "12 of
  340".
- Filter with `filter` (free text) and `filter[<attribute>]`
  (`filter[status]=Active,Pending`). Sort with `sort=-name` for descending.
- Manage relationships at their own URL:
  `PATCH /api/v2/users/{user_id}/relationships/identity_providers`.

### Errors

- Return an `errors` array on failure, with the standard status:

  ```json
  { "errors": [ "Bad Request" ] }
  ```

- Intake endpoints document `202`, `400`, `403`, `408`, `413` and `429`. Give
  `413` its own meaning — payload over the limit — rather than folding it into
  `400`.

### Rate limits

- Bucket limits per endpoint or group of endpoints, and say which bucket a
  response counted against:

  | Header | Meaning |
  |---|---|
  | `X-RateLimit-Limit` | Requests allowed in the period |
  | `X-RateLimit-Period` | Period length in seconds, **calendar-aligned** |
  | `X-RateLimit-Remaining` | Requests left in this period |
  | `X-RateLimit-Reset` | Seconds until reset |
  | `X-RateLimit-Name` | The bucket's name — quote it when asking for an increase |

- Reject excess with `429`.
- Publish usage as data: Datadog emits its own rate-limit consumption as
  metrics (`datadog.apis.rate_limit.usage.per_org_count`,
  `...per_user_blocked_count`, `...per_api_key_pct`) so customers can alert on
  approaching a limit with the product itself.

---

## Recognisable markers

1. The same path on `api.datadoghq.com`, `api.datadoghq.eu`, `api.us3.datadoghq.com`...
2. `DD-API-KEY` and `DD-APPLICATION-KEY` — write key and read key.
3. `202 Accepted` with `{ "errors": [] }` from intake.
4. `X-RateLimit-Name` beside a calendar-aligned `X-RateLimit-Period`.
5. `v1` and `v2` in one API, `v2` in JSON:API form with `page[size]`.

---

## Do not copy

- **Two majors with different conventions, both current.** `v1` and `v2`
  differ in envelope, paging and errors, and clients must know which endpoint
  lives where. If you need a new major, migrate endpoints to it and retire the
  old ones on a date.
- **Errors as bare strings.** `{"errors": ["Bad Request"]}` gives a client
  nothing to branch on and no field to highlight. Use objects with a code and
  a pointer (see [`jsonapi`](../jsonapi/API.md) or
  [`rfc9457`](../rfc9457/API.md)).
- **Numeric enums in JSON.** `"type": 0` for a metric type is unreadable in a
  log. Use strings.
- **`sort=-name` and `sort_dir` on the same endpoint.** The users list
  documents both — with ascending by default in one and `desc` default in the
  other. One mechanism per concern.
- **Offset paging on `v2`.** `page[number]` with a total count is the
  expensive kind. Use cursors for anything that grows.
- **Custom auth headers.** `DD-API-KEY` works, but generic tooling expects
  `Authorization`. If you need two credentials, consider two token types under
  one scheme.

---

## Sources

Datadog documentation, read 2026-12-29:
[API reference overview (keys, headers)](https://docs.datadoghq.com/api/latest/) ·
[Authentication (sites, validate)](https://docs.datadoghq.com/api/latest/authentication/) ·
[Rate limits](https://docs.datadoghq.com/api/latest/rate-limits/) ·
[Using the API](https://docs.datadoghq.com/api/latest/using-the-api/) ·
[Submit metrics (v2 and v1)](https://docs.datadoghq.com/api/latest/metrics/submit-metrics/) ·
[List all users (v2 paging, filter, sort, JSON:API shape)](https://docs.datadoghq.com/api/latest/users/list-all-users/)

Not verified: the site table is partial (us2.ddog-gov.com, ap2 and uk1 are
also listed); whether every `v2` endpoint follows the users endpoint's
JSON:API shape and offset paging; the error body for non-intake endpoints
(only intake examples were read). The "write key cannot read" framing follows
the authentication page ("Requests that write data require ... an API key.
Requests that read data require ... an application key"). Nothing here was
checked against the live API — in particular, whether an API key alone is
refused on every read endpoint.
