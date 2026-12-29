# API.md — Hugging Face (Hub API and Inference Providers) style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design endpoints that behave like the Hugging Face Hub
> API and its Inference Providers router.
>
> **Pick this style when** your resources are versioned like Git repositories
> (artifacts with revisions, commits, branches and large files), when most of
> your traffic is anonymous or bulk downloads, or when you front several
> upstream providers behind one OpenAI-compatible endpoint.
>
> **Do not pick it when** your resources are rows, not repositories, or when you
> need one uniform error contract today; the Hub does not publish one.

## Identity in one line

Repositories addressed as `{namespace}/{repo}` with a revision in every path,
commits sent as a stream of NDJSON operations, three named rate-limit buckets
reported in IETF `RateLimit` headers, and a router where the model id itself
picks the provider: `org/model:cheapest`.

---

## Rules

### Repositories are the resource

- Address everything by owner and name: `/api/models/{namespace}/{repo}`,
  `/api/datasets/{namespace}/{repo}`, `/api/spaces/{namespace}/{repo}`. The id a
  human types (`deepseek-ai/DeepSeek-R1`) is the id the API takes.
- Create through one endpoint for every type: `POST /api/repos/create` with
  `name`, `type` (`model` by default), `organization`, `private` or
  `visibility` (`private`, `public`, `protected`), and `region` (`us`, `eu`).
- On a create that collides, answer `409` and still give the URL:
  "Repository already exists, url is given". The caller usually wanted the
  repo to exist, and now knows where it is.
- Rename with a move, not a patch: `POST /api/repos/move` with `fromRepo` and
  `toRepo`.
- Change settings with `PUT /api/models/{namespace}/{repo}/settings`: `private`,
  `visibility`, `gated`, `discussionsDisabled`.

### Take this: a revision in every path

- Make the revision a path segment wherever content is read or written:

  ```text
  GET  /api/models/{namespace}/{repo}/tree/{rev}/{path}
  GET  /api/models/{namespace}/{repo}/commits/{rev}
  GET  /api/models/{namespace}/{repo}/compare/{compare}
  POST /api/models/{namespace}/{repo}/commit/{rev}
  POST /api/models/{namespace}/{repo}/branch/{rev}
  POST /api/models/{namespace}/{repo}/tag/{rev}
  GET  /api/models/{namespace}/{repo}/refs
  ```

- `{rev}` takes a branch, a tag or a commit SHA, so a pinned client and a
  "latest" client use the same route.

### Take this: downloads are redirects

- Serve file bytes from a resolver, outside `/api`:
  `GET /{namespace}/{repo}/resolve/{rev}/{path}` (with `/datasets/` and
  `/spaces/` prefixes for those types).
- Answer with a redirect to storage (`302`, or `307` to the Xet endpoint) or
  `304 Not Modified`, and say "this endpoint requires to follow redirection".
- Honour `Range`, so large files resume.
- Give the resolver its own, much higher, rate limit (below) and tell clients
  to "replace Hub API calls with Resolver calls, whenever possible".

### Commits are a list of operations

- Accept a commit as `application/x-ndjson`, one operation per line, with a
  `key` and a `value`:

  ```json
  {"key": "header", "value": {"summary": "Add weights", "parentCommit": "<40 or 64 hex>"}}
  {"key": "file", "value": {"path": "README.md", "content": "...", "encoding": "utf-8"}}
  {"key": "deletedEntry", "value": {"path": "old.bin"}}
  {"key": "lfsFile", "value": {"path": "model.safetensors", "oid": "<sha256>", "algo": "sha256", "size": 123}}
  ```

- Stream it: a commit with thousands of files never has to fit in one JSON
  document.
- Let the header name the `parentCommit` it was built on, so a writer can say
  what it expected the branch to be.
- Upload large files out of band and commit only their hash (`lfsFile` with a
  64-hex `oid`). Offer a preflight (`POST …/preupload/{rev}`) that tells the
  client which path each file should take.
- Let any commit become a review instead of a write: the `create_pr` query
  parameter opens a pull request from the commit.
- Express renames as `oldPath` on a file operation, not as delete plus add.

### Lists and pagination

- Page with a `cursor` the client never builds itself: read it from the
  `rel="next"` link of the previous response's `Link` header.
- Promise the link: "there will always be a pagination link if there are more
  entries."
- Set `limit` per endpoint and document both defaults when an expansion makes
  rows heavier: the tree listing returns 1,000 entries, or 100 with
  `expand=true`.
- Offer `full` and `expand` on search lists so the default row stays small.

### Authentication: tokens that say what they may do

- Accept a user access token as `Authorization: Bearer hf_...`. The `hf_`
  prefix, and `hf_oauth_` for OAuth tokens, makes a leaked token recognisable.
- Offer three roles: `read`, `write` and `fine-grained`. Fine-grained tokens are
  scoped organisation-wide, per resource group or per repository, and the
  narrower grant replaces the wider one. Recommend fine-grained for production.
- Let a link prefill the token form, so docs and agents can ask a human for
  exactly the permissions they need without creating anything:

  ```text
  https://huggingface.co/settings/tokens/new?tokenType=fineGrained&displayName=my-app&ownUserPermissions=inference.serverless.write
  ```

- Expire unused tokens: one year without use, with an email 30 days before.
  Each use resets the clock.
- Let **anyone** revoke a leaked token: `POST /api/credentials/revoke` with
  `{"credentials": ["hf_..."]}`, no rights over the owning account needed.
  Always answer `202 Accepted`, "whether or not any of the tokens you submitted
  existed", so the endpoint cannot be used to test whether a token is valid.

### Take this: rate-limit buckets with standard headers

- Split limits by kind of traffic: `api` (search, repo creation, user
  management), `resolvers` (file downloads) and `pages` (the website).
- Count over fixed 5-minute windows, which "allows for some level of
  burstiness".
- Report state in the IETF draft headers, naming the bucket:

  ```text
  RateLimit: "api";r=[remaining];t=[seconds until reset]
  RateLimit-Policy: "fixed window";"api";q=[allowed];w=[window seconds]
  ```

- Answer `429 Too Many Requests` when a bucket is empty, and make the SDK sleep
  for exactly `t` seconds before retrying.
- Limit anonymous callers per IP, and limit organisation members individually
  rather than sharing one pool, so one noisy member cannot starve the rest.

### Inference Providers: route by model id

- Expose an OpenAI-compatible surface at `https://router.huggingface.co/v1`
  (`/chat/completions`, `/embeddings`, `/audio/transcriptions`,
  `/audio/speech`) so existing SDKs work by changing the base URL.
- Let the **model id carry the routing policy**, because some tools only let
  users set a model name:

  | Model id | Routes to |
  |---|---|
  | `deepseek-ai/DeepSeek-V4.1-Flash` | Default routing: price, speed and reliability |
  | `deepseek-ai/DeepSeek-V4.1-Flash:fastest` | Highest throughput |
  | `deepseek-ai/DeepSeek-V4.1-Flash:cheapest` | Lowest price |
  | `deepseek-ai/DeepSeek-V4.1-Flash:novita` | Only that provider, or an error |

- Fail over automatically on unpinned requests; never replace a pinned one. A
  caller who named a provider gets that provider or an error.
- Bill a request to an organisation with a header, not a different token:
  `X-HF-Bill-To: my-org-name`. The organisation's provider settings then apply
  instead of the user's.
- Return per-provider pricing, context length and supported parameters from
  `GET /v1/models`, so the routing choice can be inspected.

---

## Recognisable markers

1. `{namespace}/{repo}` ids with `{rev}` in the path.
2. `/{namespace}/{repo}/resolve/{rev}/{path}` answering with redirects.
3. NDJSON commits with `header`, `file`, `deletedEntry` and `lfsFile` lines.
4. `RateLimit` and `RateLimit-Policy` headers naming `api`, `resolvers`, `pages`.
5. `model:provider` and `model:cheapest` suffixes, plus `X-HF-Bill-To`.

---

## Do not copy

- **Two content types for one endpoint "for legacy reason".** The commit
  endpoint takes both `application/json` and `application/x-ndjson`. Pick the
  streaming one and accept nothing else.
- **An implicit default type in paths.** Models are `/{namespace}/{repo}/resolve`
  while datasets are `/datasets/{namespace}/{repo}/resolve`, and metadata lives
  under `/api/` but files do not. Put the type in every path.
- **No documented error body.** The OpenAPI spec lists status codes with a
  one-line description (`422` "The request is invalid") and no schema. Publish
  one envelope with a machine-readable code.
- **Booleans typed as strings.** `create_pr`, `hot_reload`, `recursive` and
  `expand` ("If true, …") are `string` query parameters. Type them `boolean`.
- **Numbers for sort direction.** `direction` takes `1` or `-1`. Use `asc` and
  `desc`.
- **Mixed casing.** `parentCommit`, `deletedEntries`, `discussionsDisabled`
  beside `create_pr`, `license_name`, `short_description`. Choose one.
- **Undocumented action limits.** Repo creation, commits and discussions have
  limits that are deliberately unpublished because "they tend to change over
  time". Publish them and change them with notice.

---

## Sources

Hugging Face documentation, read 2026-12-29:
[Hub API endpoints](https://huggingface.co/docs/hub/api) ·
[OpenAPI spec, Markdown](https://huggingface.co/.well-known/openapi.md) ·
[Hub rate limits](https://huggingface.co/docs/hub/rate-limits) ·
[user access tokens](https://huggingface.co/docs/hub/security-tokens) ·
[Inference Providers](https://huggingface.co/docs/inference-providers/index) ·
[routing](https://huggingface.co/docs/inference-providers/routing) ·
[pricing and billing](https://huggingface.co/docs/inference-providers/pricing) ·
[chat completion](https://huggingface.co/docs/inference-providers/tasks/chat-completion)

Not verified: the query parameters of `GET /api/models` itself (the OpenAPI
Markdown read here documents the same pattern on `GET /api/kernels`, which is
where `sort`, `direction`, `limit`, `cursor`, `full` and `expand` are quoted
from); what the commit endpoint does when `parentCommit` is not the branch head;
the status code for a pinned provider suffix the model does not support; any
error body shape for the Hub or the router; and whether `Retry-After` is sent
with a `429`. Nothing here was tested against the live API.
