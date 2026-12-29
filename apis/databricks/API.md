# API.md — Databricks REST API 2.x style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Databricks
> workspace REST API (`/api/2.x/...`).
>
> **Pick this style when** you run a control plane for long-running compute
> (jobs, clusters, pipelines, queries) that triggers work, hands back an ID and
> lets the caller poll a state machine, and when integrators script it from
> CI with long-lived tokens.
>
> **Do not pick it when** you want resource-oriented REST. Databricks puts
> verbs in its paths and versions each service separately; both are choices to
> make deliberately, not by default.

## Identity in one line

RPC-style paths with a version per service (`POST /api/2.2/jobs/run-now`,
`POST /api/2.1/clusters/create`), `int64` IDs and epoch-millisecond times, a
token on run triggers for exactly-once launches, `UPPER_SNAKE` state machines
that warn they will grow, and deprecated fields kept beside their replacements.

---

## Rules

### Paths: service, version, verb

- Shape every path as `/api/{major}.{minor}/{service}/{action}`:

  ```text
  GET  /api/2.2/jobs/list
  POST /api/2.2/jobs/run-now
  GET  /api/2.2/jobs/runs/get
  POST /api/2.1/clusters/create
  POST /api/2.0/sql/warehouses/{warehouse_id}/statements
  ```

- Version **each service on its own**. Jobs can move to `2.2` while clusters
  stay on `2.1`, so a breaking change in one service does not force a bump in
  every other.
- Label every endpoint with its launch stage ("Launch stage: GA") and every
  field or enum value that is newer than its endpoint with its own stage
  (`Public Preview`, `Beta`).
- State the scope an endpoint needs next to it ("API scopes: jobs"), so a token
  can be cut to exactly what a script calls.

### IDs and times

- Use numeric IDs where the platform generates them: `job_id` and `run_id` are
  `int64` (`11223344`, `455644833`). Make `run_id` "unique across all runs of
  all jobs", so a run can be looked up without its job.
- Use structured string IDs where they carry meaning: a `cluster_id` looks like
  `1234-567890-cited123`.
- Timestamps are epoch milliseconds: `"created_time": 1601370337343`.
- Name the person and the identity: `creator_user_name` (omitted once the user
  is deleted) and `run_as_user_name`, which can be a service principal.

### Take this: exactly-once triggers

- Accept an `idempotency_token` (at most 64 characters) on every call that
  starts work:

  ```json
  { "job_id": 11223344, "idempotency_token": "8f018174-4792-40d5-bcbc-3e6a527352c8" }
  ```

- If a run with that token exists, return its `run_id` instead of starting a
  second one. If that run was deleted, return an error rather than silently
  starting a new run.
- Promise it in writing: "upon failure you can retry until the request
  succeeds. Databricks guarantees that exactly one run is launched with that
  idempotency token."

### Take this: trigger, then poll a state machine

- Return an ID immediately from a trigger (`run-now` returns `run_id`) and let
  the caller poll a get endpoint.
- Split **where the run is** from **how it ended**. `life_cycle_state`:
  `QUEUED`, `PENDING`, `RUNNING`, `TERMINATING`, `TERMINATED`, `SKIPPED`,
  `INTERNAL_ERROR`, `BLOCKED`, `WAITING_FOR_RETRY`. `result_state`, set only in
  terminal states: `SUCCESS`, `FAILED`, `TIMEDOUT`, `CANCELED`,
  `UPSTREAM_FAILED`, `SUCCESS_WITH_FAILURES`, and more.
- Write next to every enum: "Additional states might be introduced in future
  releases." Clients must treat unknown values as "not finished, not failed".
- Keep a `state_message` beside the state for the human-readable reason.
- Link retries to the original: `original_attempt_run_id` is the first
  attempt's `run_id`, or the run's own ID when it is not a retry.
- Let the caller run part of a job: `only` takes task keys, with `+my_task` for
  upstream and `my_task+` for downstream.

### Waiting with a deadline

- For short work, let the caller choose how long the call blocks. The SQL
  statement API takes `wait_timeout` as `"0s"` (return at once with `PENDING`)
  or `"5s"` to `"50s"`, default `"10s"`.
- Make the timeout behaviour explicit: `on_wait_timeout` is `CONTINUE` (keep
  running, return the ID) or `CANCEL`.
- Return results inline when small and as links when large: `disposition`
  `INLINE` (up to 25 MiB) or `EXTERNAL_LINKS`, short-lived cloud-storage URLs
  that the docs warn callers to protect.
- Report failures inside the status object with an `UPPER_SNAKE`
  `error_code` and a `message`:

  ```json
  {
    "statement_id": "01ee48eb-5124-1922-bb90-f98c82f024fe",
    "status": {
      "state": "FAILED",
      "error": { "error_code": "BAD_REQUEST", "message": "[PARSE_SYNTAX_ERROR] Syntax error at or near ..." }
    }
  }
  ```

### Pagination

- Page with opaque tokens in both directions: `page_token` takes the
  `next_page_token` **or** `prev_page_token` from the previous response.
- Bound `limit` and give the default in the parameter itself: `1` to `100`,
  default `20`.
- Return `has_more` for callers that only need to know whether to continue.
- Cap nested arrays separately and paginate them through the parent: read
  endpoints "return only 100 tasks"; fetch the rest with the job's own
  `next_page_token`.

### Deprecation lives in the schema

- Keep a deprecated field working, mark it, and name its replacement:
  `state` is "Deprecated. Please use the `status` field instead."
- When a field is kept only for compatibility, say what it now holds:
  `number_in_job` "is set to the same value as `run_id`".

### Authentication

- Prefer OAuth for users and service principals; fall back to personal access
  tokens. Send either as `Authorization: Bearer <token>`.
- Scope PATs to one workspace, and let them be narrowed to the APIs they use.
- Give tokens lifetimes by default: a PAT without a lifetime expires after 14
  days, the maximum is one year, and tokens unused for 90 days are revoked.

### Rate limits

- Limit per endpoint **and** per workspace, and publish the table: `/jobs/run-now`
  20 requests per second, `/jobs/runs/submit` 35, Pipelines reads 150 and
  writes 50, per workspace.
- Answer `429` when exceeded.

---

## Recognisable markers

1. `/api/2.2/jobs/run-now`: a per-service version and a verb in the path.
2. `idempotency_token` guaranteeing exactly one run.
3. `life_cycle_state` plus `result_state`, `UPPER_SNAKE`, "might be introduced".
4. `page_token` fed from `next_page_token` or `prev_page_token`.
5. `int64` IDs and epoch-millisecond `created_time`.

---

## Do not copy

- **Verbs in paths.** `/jobs/create`, `/jobs/list`, `/jobs/runs/get`,
  `/clusters/create` duplicate what the HTTP method already says, and make
  every action a new route to document. Use `POST /jobs` and
  `GET /jobs/{job_id}`.
- **A version per service, chosen by the client.** One script calls `2.0`,
  `2.1` and `2.2` and must know which service is on which. If you version per
  service, publish one table of current versions.
- **Docs that disagree with the enum.** Notification text says a run fails
  with a "`TIMED_OUT` result_state"; the enum value is `TIMEDOUT`. Generate the
  prose from the schema.
- **Omitting empty arrays.** `jobs` is "only included in the response if there
  are jobs to list". Return `[]`; a missing key and an empty list are
  different facts.
- **Tooling syntax in descriptions.** "Use :method:jobs/get to paginate" is a
  generator directive leaking into published docs. Render it as a link.
- **Parallel deprecated fields forever.** `number_in_job` duplicates `run_id`
  and `state` duplicates `status`. Give deprecations a removal version.

---

## Sources

Databricks documentation, read 2026-12-29:
[REST API introduction](https://docs.databricks.com/api/workspace/introduction) ·
[List jobs](https://docs.databricks.com/api/jobs/v2/list-jobs.md) ·
[Trigger a new job run](https://docs.databricks.com/api/jobs/v2/run-now.md) ·
[Get a single job run](https://docs.databricks.com/api/jobs/v2/get-run.md) ·
[Create new cluster](https://docs.databricks.com/api/clusters/v2/create-cluster.md) ·
[Execute a SQL statement](https://docs.databricks.com/api/statement-execution/v2/execute-statement.md) ·
[StatementResponse object](https://docs.databricks.com/api/statement-execution/v2/statement-execution/object.md) ·
[resource and API rate limits](https://docs.databricks.com/aws/en/resources/limits) ·
[personal access tokens](https://docs.databricks.com/aws/en/dev-tools/auth/pat)

Not verified: the generic error envelope for the workspace APIs (the
`error_code` and `message` shape is quoted only from the statement API's
`status.error`, and the introduction page does not document one); the HTTP
status codes behind each `error_code`; whether a `429` carries `Retry-After`
(the limits page does not say); and any API-wide
versioning or deprecation policy, which none of the pages read describes.
Nothing here was tested against the live API.
