# Verification log

Every `API.md` in this repo cites where its claims come from. Most come from the
provider's own documentation. A few come from asking the live API, because the
docs did not say, or because what they said did not match what the wire did.

This file records those runs: what was measured, what came back, and what is
still unresolved. The scripts are in [`scripts/verify/`](scripts/verify) so you
can re-run any of it yourself.

Dates are the day the measurement was taken. An API can change the day after,
which is the whole reason the scripts are here rather than just the answers.

---

## GitHub: do conditional requests cost rate limit?

**Question.** Common advice is that `If-None-Match` requests are free, so you
should poll with an ETag. GitHub's
[rate-limit documentation](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)
lists the headers and the budgets but never says whether a `304 Not Modified`
is charged.

**Method.** [`scripts/verify/github-conditional-requests.sh`](scripts/verify/github-conditional-requests.sh).
Fetch `GET /repos/octocat/Spoon-Knife`, keep the `ETag`, replay it four times
with `If-None-Match`, and read `x-ratelimit-used` off each response.

**Result, 2026-12-25, authenticated bucket:**

```
replay 1: HTTP 304  used=53 remaining=4947
replay 2: HTTP 304  used=53 remaining=4947
replay 3: HTTP 304  used=53 remaining=4947
replay 4: HTTP 304  used=53 remaining=4947
```

`used` does not move. **On the authenticated bucket a 304 is free**, and ETag
polling is as cheap as the advice claims.

**Unresolved: the unauthenticated bucket.** Two earlier runs without a token
returned `HTTP 304` while `used` climbed by one each time (`8 → 9 → 10`, then
`12 → 13 → 14`). That suggests the 60/hour bucket charges for conditional
requests where the 5,000/hour bucket does not. It is recorded here as an
observation, not a finding: the bucket was exhausted before the result could be
reproduced, and the section below is why that matters. Re-run the script
without a token on a fresh hour and open an issue with what you get.

---

## GitHub: is `X-GitHub-Api-Version` really enforced?

**Question.** The docs say an unsupported version returns `400 Bad Request`.
Worth confirming, because an unenforced version header is a trap: you think you
are pinned and you are not.

**Method.** [`scripts/verify/github-api-version-header.sh`](scripts/verify/github-api-version-header.sh).
Four endpoints, four header values: two supported versions, one well-formed but
unsupported date, one string that is not a date.

**Result, 2026-12-25, authenticated:**

| Endpoint | `2022-11-28` | `2026-03-10` | `1999-01-01` | `not-a-date` |
|---|---|---|---|---|
| `/zen` | 200 | 200 | 400 | 400 |
| `/octocat` | 200 | 200 | 400 | 400 |
| `/repos/{owner}/{repo}` | 200 | 200 | 400 | 400 |
| `/repos/{owner}/{repo}/issues` | 200 | 200 | 400 | 400 |

Enforced, uniformly, on every endpoint tested, for both a stale date and a
non-date. The documentation is accurate. **Pin the header and you are pinned.**

### The wrong answer this nearly produced

An earlier pass of the same test, run **without a token**, reported a mess:
`/zen` and `/repos/{owner}/{repo}` accepted every value including `not-a-date`,
while `/octocat` and `.../issues` rejected `1999-01-01`. Reading that table, the
conclusion was "enforcement is inconsistent per endpoint" — an interesting
finding, and wrong.

What actually happened: the unauthenticated bucket is 60 requests an hour, the
probe burned through it mid-run, and an exhausted bucket answers `403`, not
`400`. Some rows were measurements and some were quota errors, and nothing in
the output distinguished them.

Two things came out of that, and both are in the scripts now: they print
`x-ratelimit-remaining` alongside every status, and they abort with a message
rather than emit numbers once the bucket is dry. If you verify an API against
rate-limited endpoints, assume every anomaly is quota until you have ruled it
out.

---

## GitHub: the error envelope

**Question.** GitHub's troubleshooting page describes error *codes* thoroughly
and never prints the error *body*. The shape had to come from somewhere.

**Method.** [`scripts/verify/github-error-shapes.sh`](scripts/verify/github-error-shapes.sh),
provoking five different failures.

**Result, 2026-12-25:**

```jsonc
// 404, GET /repos/octocat/definitely-not-a-real-repo-9f3a
{
  "message": "Not Found",
  "documentation_url": "https://docs.github.com/rest/repos/repos#get-a-repository",
  "status": "404"
}

// 401, POST /repos/octocat/Spoon-Knife/issues with no credentials
{
  "message": "Requires authentication",
  "documentation_url": "https://docs.github.com/rest",
  "status": "401"
}

// 400, POST /markdown with a body that is not JSON
{
  "message": "Problems parsing JSON",
  "documentation_url": "https://docs.github.com/rest/markdown/markdown#render-a-markdown-document",
  "status": "400"
}
```

Three details worth copying, none of them documented:

1. **`status` is a string**, not a number — `"404"`, not `404`. It duplicates
   the HTTP status, which is redundant but means a client that only reads the
   body still knows what happened.
2. **`documentation_url` is per-operation**, not generic. The 404 points at the
   exact endpoint reference; the parse error points at the operation you called.
   It degrades to the generic `/rest` page when GitHub cannot tell which
   operation you meant.
3. **A trailing slash is a 404.** `GET /repos/octocat/Spoon-Knife/` fails where
   the same path without the slash succeeds.

---

## Slack: what status does an application error return?

**Question.** Slack's Web API documents the `ok` field and the `error` code and
never states the accompanying HTTP status. The whole shape of the "do not copy"
advice in [apis/slack/API.md](apis/slack/API.md) depends on the answer.

**Method.** [`scripts/verify/slack-error-status.sh`](scripts/verify/slack-error-status.sh).
Call four methods unauthenticated — an unauthenticated call is itself the error
case, so no credentials are needed — then repeat with a well-formed but invalid
bearer token.

**Result, 2026-12-25:**

```
METHOD                     HTTP   BODY
auth.test                  200    {"ok":false,"error":"not_authed"}
conversations.list         200    {"ok":false,"error":"not_authed"}
chat.postMessage           200    {"ok":false,"error":"not_authed"}
users.list                 200    {"ok":false,"error":"not_authed"}

Authorization: Bearer xoxb-not-a-real-token
auth.test                  200    {"ok":false,"error":"invalid_auth"}
```

**`200 OK` for an unauthenticated request, and for an invalid token.** Failure
is reported in the body only. Every `raise_for_status()` is useless against it,
retry middleware cannot see a `429` carried inside a `200`, and an error-rate
dashboard stays flat through an outage.

The `ok` envelope itself is worth copying — it can express "succeeded, with a
warning," which a status code cannot. Carrying it *instead of* a real status is
the mistake.

---

## Cloudflare: does the envelope replace the status code?

**Question.** Cloudflare wraps every response in
`{ success, errors, messages, result }` — the same shape as Slack's `ok`
envelope. Slack returns `200` for every failure and puts the outcome in the
body, which breaks `raise_for_status()`, retry middleware and error-rate
dashboards. So: same mistake, or not?

Cloudflare's docs do not answer it. The page that would —
`/fundamentals/api/reference/errors/` — returns 404, as does the pagination
page beside it.

**Method.** [`scripts/verify/cloudflare-envelope-and-status.sh`](scripts/verify/cloudflare-envelope-and-status.sh).
Four failing calls, no credentials needed, since an unauthenticated call is
itself an error case.

**Result, 2026-12-25:**

```
no credentials                         HTTP 403
  {"success":false,"errors":[{"code":9106,"message":"Missing X-Auth-Email header"},
                             {"code":9107,"message":"Missing X-Auth-Key header"}],
   "messages":[],"result":null}

malformed token                        HTTP 400
  {"success":false,"errors":[{"code":6003,"message":"Invalid request headers",
     "error_chain":[{"code":6111,"message":"Invalid format for Authorization header"}]}],
   "messages":[],"result":null}

unknown route                          HTTP 404
  {"success":false,"errors":[{"code":10404,"message":"No route for that URI"}],
   "messages":[],"result":null}
```

**Not the same mistake.** `403`, `400`, `404` — real status codes, with the
envelope alongside them. An envelope and HTTP semantics are not alternatives,
and Cloudflare is the proof: it gets a uniform response shape *and* keeps every
piece of generic HTTP infrastructure working.

Three things here are in no Cloudflare document:

1. **The shape of an `errors[]` entry** — a numeric `code` and a `message`.
2. **`error_chain`**, nesting the specific cause under a general code. The
   `6003` "Invalid request headers" carries `6111` "Invalid format for
   Authorization header" inside it. The outer code is what a client branches
   on; the chain is what a human needs.
3. **Several errors at once.** Calling with no credentials returns both `9106`
   and `9107`, so a caller fixes both in one round trip rather than discovering
   them one at a time.

---

## How to add to this log

Measure something the docs leave open, commit the script next to the others,
and add a section here with the question, the method, the raw output and the
date. Two rules, both learned the hard way above:

- **Print enough context to catch your own confounds.** Quota headers, status
  line, the full body. A number without its context is how you end up
  publishing an artifact as a finding.
- **Say what you could not establish.** An unresolved observation marked as
  unresolved is useful. The same observation presented as a result is not.
