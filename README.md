<p align="center">
  <img src=".github/social-preview.png" alt="awesome-api-md: 124 API.md files that stop your coding agent inventing REST conventions. Every rule cites its source." width="860">
</p>

<div align="center">

<strong>124 drop-in <code>API.md</code> files that make your coding agent design APIs like Stripe, GitHub, Kubernetes or gRPC, instead of generic CRUD.</strong>

<br />
<br />

![API.md count](https://img.shields.io/badge/API.md%20count-124-10b981?style=flat-square)
![Categories](https://img.shields.io/badge/categories-15-6366f1?style=flat-square)
[![Last verified](https://img.shields.io/badge/last%20verified-2026--12--29-2ea44f?style=flat-square)](VERIFICATION.md)
[![Claims sourced](https://img.shields.io/badge/claims-sourced%20%2B%20measured-7b5cff?style=flat-square)](CONTRIBUTING.md)
[![License: CC0](https://img.shields.io/badge/license-CC0-blue?style=flat-square)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/Dhairya-007/awesome-api-md?label=last%20update&style=flat-square)](https://github.com/Dhairya-007/awesome-api-md/commits/main)

</div>

# Awesome API.md

Copy an `API.md` into your project, tell your coding agent "add an endpoint", and get an API that follows a real house
style: the naming, IDs, pagination, versioning, idempotency and errors of an API people already trust.

Ask an agent to "add a REST endpoint" with nothing to go on and you get `POST /createUser`, a 200 with
`{"success": false}`, offset pagination, and an error body invented on the spot. Not because the model is bad at
APIs, but because nothing in the repo told it which conventions this project follows. An `API.md` tells it.

**Every rule cites the page it came from.** Where the docs were silent, the answer came from asking the live API, and
the scripts and raw output are in [VERIFICATION.md](VERIFICATION.md).

## What is API.md?

`API.md` is a plain-text API style guide that coding agents read before they design an endpoint. It's just a markdown
file. No OpenAPI generator, no plugin, no SDK. Drop it next to your code and any agent knows how your API names things,
paginates, versions and fails.

| File | Who reads it | What it defines |
|------|-------------|-----------------|
| `AGENTS.md` | Coding agents | How to build the project |
| `DESIGN.md` | Design agents | How the project should look |
| **`API.md`** | **Coding agents** | **How the project's API should behave** |

**This repo provides 124 ready-to-use `API.md` files**, each built from the provider's own documentation or the
specification itself, with the compatibility scars called out rather than copied.

## Use it

**One command.** Picks a style, writes `API.md`, and points your agent at it:

```bash
curl -fsSL https://raw.githubusercontent.com/Dhairya-007/awesome-api-md/main/scripts/install.sh \
  | bash -s -- stripe --errors
```

```
wrote API.md from apis/stripe/API.md
appended RFC 9457 errors
added a pointer to AGENTS.md
```

`--errors` and `--caching` append the RFC 9457 and RFC 9111 rules, because most
projects want a house style *plus* a standard error body and sane caching.
`--list` shows all 124 styles, `--output` writes elsewhere, and nothing is
overwritten without asking.

**Or just take the file**, if you'd rather not run a script:

```bash
curl -o API.md https://raw.githubusercontent.com/Dhairya-007/awesome-api-md/main/UNIVERSAL.md
```

Then the request "add an endpoint for refunds" produces `POST /v1/refunds` with
a type-prefixed ID, an `Idempotency-Key`, a cursor list and a `402` for a
refused refund — because the file said so.

---

## Keep it honest in CI

The reviewer's twenty rules are also a check. Add it to a workflow and every pull request
that touches your spec gets a summary table, each finding linked to the rule it
came from:

```yaml
- uses: Dhairya-007/awesome-api-md@main
  with:
    spec: openapi.yaml
    fail-on-findings: 'false'   # report first, enforce once you're clean
```

Set `comment: 'true'` (with `pull-requests: write`) to put the table in a PR
comment that updates in place rather than stacking one per push.

Or as a pre-commit hook:

```yaml
repos:
  - repo: https://github.com/Dhairya-007/awesome-api-md
    rev: main
    hooks:
      - id: review-openapi
```

---

<div align="center">

<table>
<tr>
<td align="center" width="100%">

<h4>💜 Sponsor this project. Your developer tool goes in front of the engineers designing APIs with coding agents, and your sponsorship funds the work.</h4>

<sub>Placements are labelled "Sponsored" and never change what a rule says.</sub>

<br />

<a href="https://dhairya-007.github.io/awesome-api-md/sponsors/"><img src="https://img.shields.io/badge/💜_Sponsor_this_project-See_placements-8b74ff?style=for-the-badge&logoColor=white" alt="Sponsor this project" /></a>

</td>
</tr>
</table>

</div>

---

## Collection

Start here if you want one file and no particular accent:

- [**UNIVERSAL.md**](UNIVERSAL.md) - What they all agree on, plus an honest account of the six places they split.

### 🧩 Agent Protocols & Schemas

How agents, tools and machines describe and call each other.

- [**Model Context Protocol**](apis/mcp/API.md) - Stateless JSON-RPC: per-request `_meta`, `input_required` retries, `isError` results. *Reach for it:* exposing tools and data to AI models.
- [**Agent2Agent (A2A)**](apis/a2a/API.md) - Agent Card discovery, `TASK_STATE_*` lifecycle, one model, three bindings. *Reach for it:* long-running work delegated between independent agents.
- [**OpenAPI 3.2**](apis/openapi/API.md) - `openapi: 3.2.1` paths, unique `operationId`s, JSON Schema 2020-12 schemas. *Reach for it:* one machine-readable contract for an HTTP API.
- [**JSON Schema 2020-12**](apis/json-schema/API.md) - Self-identifying `$id` schemas, `$defs`/`$ref` reuse, `format` only annotates. *Reach for it:* payload contracts validated in every language.

### 💳 Payments & Commerce

Money moves, so writes are idempotent and every state is explicit.

- [**Stripe**](apis/stripe/API.md) - Flat typed objects, idempotent writes, versions pinned per account. *Reach for it:* money, or anything that must not happen twice.
- [**Shopify**](apis/shopify/API.md) - A version per quarter, requests that fall forward, cost-based limits. *Reach for it:* platforms other people build businesses on.
- [**Adyen**](apis/adyen/API.md) - Versioned paths, pspReference everywhere, resultCode steps, transient-error retry header. *Reach for it:* payments decided elsewhere, finished by webhook.
- [**PayPal**](apis/paypal/API.md) - State-dependent HATEOAS links, UPPER_SNAKE errors with debug_id. *Reach for it:* state machines whose next steps vary.
- [**Square**](apis/square/API.md) - POST search queries, body idempotency keys, version-checked updates. *Reach for it:* POS catalogs edited from many devices.
- [**Braintree**](apis/braintree/API.md) - GraphQL with date version header, apiRequestKey idempotency, error classes. *Reach for it:* payments over GraphQL.
- [**Checkout.com**](apis/checkout-com/API.md) - Per-merchant hosts, banded five-digit response codes, coded error lists. *Reach for it:* separating request errors from bank declines.
- [**Klarna**](apis/klarna/API.md) - Session-token-order handshake, open vs closed enums, owner-suffixed IDs. *Reach for it:* purchases split across browser and server.
- [**Mollie**](apis/mollie/API.md) - HAL links with types, ID-only webhooks, IETF RateLimit headers. *Reach for it:* small readable payments API with hypermedia.
- [**Razorpay**](apis/razorpay/API.md) - Server-created orders, client completion verified by HMAC signature. *Reach for it:* payments completed in clients you don't control.
- [**GoCardless**](apis/gocardless/API.md) - Version header, resource-name envelopes, errors typed by who acts. *Reach for it:* slow scheme-driven payments like direct debit.
- [**Plaid**](apis/plaid/API.md) - RPC-style POST calls, token exchange, delta sync cursors. *Reach for it:* brokering access to third-party user data.
- [**Wise**](apis/wise/API.md) - Quarterly path versions, quote-then-commit, server-described form requirements. *Reach for it:* priced, regulated, route-dependent money movement.
- [**Coinbase Exchange**](apis/coinbase/API.md) - Signed CB-ACCESS headers, decimal strings, cursor headers. *Reach for it:* signed, latency-sensitive trading APIs.
- [**Marqeta**](apis/marqeta/API.md) - Client-chosen tokens as IDs and idempotency keys, per-program hosts. *Reach for it:* platform infrastructure customers build products on.
- [**Chargebee**](apis/chargebee/API.md) - POST for writes, bundled list entries, resource_version-ordered webhooks. *Reach for it:* subscription billing synced via unreliable webhooks.
- [**Recurly**](apis/recurly/API.md) - Accept-header media-type versioning, natural-key path prefixes, HEAD counts. *Reach for it:* strict versioning and lookups by caller keys.
- [**Paddle**](apis/paddle/API.md) - {data, meta} envelope, sortable prefixed IDs, archive not delete. *Reach for it:* regular JSON API with record retention.
- [**Lemon Squeezy**](apis/lemon-squeezy/API.md) - JSON:API commerce, cents plus formatted strings, test_mode everywhere (service shuts down 31 March 2027; kept as a style reference). *Reach for it:* lightweight storefront and subscription APIs.
- [**BigCommerce**](apis/bigcommerce/API.md) - Store-scoped v3 paths, colon filter operators, sparse fieldsets. *Reach for it:* multi-tenant catalogs pulled by integrators.
- [**WooCommerce**](apis/woocommerce/API.md) - Namespaced self-describing routes, create/update/delete batches, header-described webhooks. *Reach for it:* APIs shipped inside self-hosted plugins.
- [**commercetools**](apis/commercetools/API.md) - Versioned update-action lists, key addressing, predicate queries. *Reach for it:* large documents edited concurrently.

### 🛠️ Developer Platforms & DevOps

APIs that developers script against all day.

- [**GitHub**](apis/github/API.md) - Nested nouns, date-header versioning, `Link` pagination, loud rate limits. *Reach for it:* read-heavy public APIs with integrators you don't control.
- [**GitLab**](apis/gitlab/API.md) - `iid` beside `id`, URL-encoded namespace paths, paging in `x-` headers. *Reach for it:* self-hosted APIs with namespaced, per-project numbering.
- [**Bitbucket Cloud**](apis/bitbucket/API.md) - `fields=+/-` partial responses, `q=` filter grammar, braced UUIDs. *Reach for it:* large graph objects needing caller-chosen slices.
- [**Vercel**](apis/vercel/API.md) - Per-endpoint versions, `teamId` scoping, SHA-addressed file uploads. *Reach for it:* versioning endpoints independently, deduplicated uploads.
- [**Netlify**](apis/netlify/API.md) - Path-to-SHA manifest answered by `required`, sites addressable by domain. *Reach for it:* atomic deploys that upload only changed files.
- [**Heroku Platform**](apis/heroku/API.md) - Media-type version, per-resource stability levels, `Range` header paging. *Reach for it:* schema-first APIs with explicit deprecation notice.
- [**Sentry**](apis/sentry/API.md) - `/api/0/`, `Link` cursors with `results=`, scopes by verb. *Reach for it:* polling clients and self-hosted deployments.
- [**Datadog**](apis/datadog/API.md) - Regional hosts, write key versus read key, `202` compressed intake. *Reach for it:* telemetry intake plus configuration, many regions.
- [**PagerDuty**](apis/pagerduty/API.md) - Five-field references, `include[]`, separate events API with `dedup_key`. *Reach for it:* high-volume machine events beside human CRUD.

### 🗂️ Productivity & Collaboration

Workspaces of user-shaped data: blocks, boards, tables and files.

- [**Slack**](apis/slack/API.md) - RPC methods under one path, an `ok` envelope, tiered rate limits. *Reach for it:* operations that are verbs and refuse to become nouns.
- [**Discord**](apis/discord/API.md) - Snowflake IDs, rate limits bucketed per route and resource. *Reach for it:* many third-party clients that must self-regulate.
- [**Notion**](apis/notion/API.md) - Required `Notion-Version` date header, self-naming `type` discriminator, retry guidance. *Reach for it:* typed block trees with per-object sharing.
- [**Linear**](apis/linear/API.md) - Public in-house GraphQL, typed filters, relative dates, complexity headers. *Reach for it:* public GraphQL with one filter language.
- [**Jira Cloud**](apis/jira/API.md) - `issueIdOrKey`, `customfield_NNNNN`, `update` set/add/remove operations. *Reach for it:* customer-defined fields and human record keys.
- [**Confluence Cloud v2**](apis/atlassian-confluence/API.md) - `Link` cursors, kebab-case `include-*` flags, versioned pages, trash then purge. *Reach for it:* versioned documents with drafts and trash.
- [**Asana**](apis/asana/API.md) - `data` envelopes, `opt_fields` graph paths, `Asana-Enable` per-feature deprecations. *Reach for it:* rolling out breaking changes per feature.
- [**Trello**](apis/trello/API.md) - Nested resources by path or query, `actions` log, time-ID paging. *Reach for it:* containment trees loaded in one request.
- [**monday.com**](apis/monday/API.md) - Quarterly `API-Version` train, complexity budget, idempotent GraphQL mutations. *Reach for it:* GraphQL on a fixed quarterly release cycle.
- [**Airtable**](apis/airtable/API.md) - Names or IDs everywhere, merge-field upsert, ping-then-pull webhooks. *Reach for it:* user-defined tables that customers rename.
- [**Figma**](apis/figma/API.md) - Document trees by node ID; partial-failure maps; seat-aware limits. *Reach for it:* huge documents read and rendered in slices.
- [**Box**](apis/box/API.md) - Etag preconditions, chosen representations, as-user impersonation. *Reach for it:* collaborative documents where lost updates matter.
- [**Dropbox**](apis/dropbox/API.md) - Tagged unions, 409 endpoint errors, cursors as sync bookmarks. *Reach for it:* IDL-generated SDKs and client sync.

### 🌐 Social & Platform Graphs

Huge object graphs behind one endpoint family, read by millions of apps.

- [**Microsoft Graph**](apis/microsoft-graph/API.md) - One host, v1.0 beside beta, delta links, validated webhooks. *Reach for it:* one API over many back-end products.
- [**Meta Graph API**](apis/meta-graph/API.md) - Nodes, edges, nested `fields=` expansion, two-year path versions. *Reach for it:* social-graph data needing nested reads per call.
- [**X API v2**](apis/x-api/API.md) - Minimal objects, per-type fields, side-loaded `includes`, problem-details errors. *Reach for it:* wide objects clients each slice differently.
- [**Reddit**](apis/reddit/API.md) - Type-prefixed fullnames, listings anchored on items, User-Agent identity. *Reach for it:* fast-moving feeds where page numbers break.
- [**LinkedIn**](apis/linkedin/API.md) - Monthly `Linkedin-Version` header, `urn:li:` refs, Rest.li methods. *Reach for it:* partner APIs on a monthly release train.

### 🤝 CRM & Customer Support

Customer-defined objects, bulk jobs and per-tenant hosts.

- [**Salesforce REST**](apis/salesforce/API.md) - `v68.0` path, three-year support policy, composite `@{ref}` requests. *Reach for it:* long-lived integrations on an extensible platform.
- [**HubSpot CRM**](apis/hubspot/API.md) - Generic object API by `objectTypeId`, `/batch/*`, `idProperty` upsert. *Reach for it:* many uniform object types with batch writes.
- [**Zendesk**](apis/zendesk/API.md) - Resource-name wrappers, `page[after]` cursors, `job_status` bulk jobs. *Reach for it:* per-tenant subdomains with concurrent record edits.
- [**Intercom**](apis/intercom/API.md) - Per-app version overridable by header, `error.list`, 10-second windows. *Reach for it:* marketplace apps pinning and testing versions.

### 📨 Messaging & Communications

Requests that start real-world work and webhooks that finish it.

- [**Twilio**](apis/twilio/API.md) - Prefixed SIDs, numeric error dictionary, webhook-completed work. *Reach for it:* asynchronous real-world work: messages, calls, jobs.
- [**Vonage**](apis/vonage/API.md) - Webhooks answered with JSON programs; JWT-signed apps and callbacks. *Reach for it:* steering live sessions from customer servers.
- [**SendGrid**](apis/sendgrid/API.md) - One send, many personalizations; signed, deduplicated event batches. *Reach for it:* fan-out sends with per-recipient outcomes.
- [**Mailgun**](apis/mailgun/API.md) - Prefixed form fields, domain in path, refusable webhooks. *Reach for it:* thin scriptable fronts over rich protocols.
- [**Postmark**](apis/postmark/API.md) - ErrorCode on every response, two token tiers, message streams. *Reach for it:* small, single-purpose developer APIs.
- [**Telegram Bot API**](apis/telegram-bot/API.md) - One ok/result envelope; offset-acknowledged update stream. *Reach for it:* event-stream APIs for SDK-less hobbyist clients.
- [**Zoom**](apis/zoom/API.md) - Rate limits by weight class; challenge-validated webhook URLs. *Reach for it:* endpoints with wildly different costs.

### 🎬 Media, Content & Search

Read-heavy catalogues, quotas and content graphs.

- [**Spotify Web API**](apis/spotify/API.md) - Three-form IDs, self-linking pages, market-aware catalogue responses. *Reach for it:* read-heavy catalogues with regional availability.
- [**YouTube Data API**](apis/youtube-data/API.md) - Required parts, per-method quota pricing, resumable uploads. *Reach for it:* wide resources budgeted by cost.
- [**Twitch**](apis/twitch/API.md) - Versioned, metered event subscriptions; always-a-list responses. *Reach for it:* selective subscriptions to high-volume live events.
- [**Contentful**](apis/contentful/API.md) - sys on everything, side-loaded links, delta sync with tombstones. *Reach for it:* CDN-served content graphs with separate editors.
- [**Algolia**](apis/algolia/API.md) - Offline-derived restricted keys, async taskIDs, client failover. *Reach for it:* latency-critical reads called from browsers.
- [**Mapbox**](apis/mapbox/API.md) - Prefixed public/secret tokens, per-API path versions, lon,lat. *Reach for it:* browser-embedded tokens and URL-sized inputs.
- [**Google Maps Platform**](apis/google-maps/API.md) - Required field masks that set the price, `ZERO_RESULTS` status. *Reach for it:* metered APIs where fewer fields cost less.

### 🤖 AI & LLM

Expensive, variable work: streaming, models and versions that move fast.

- [**OpenAI**](apis/openai/API.md) - `stream: true`, typed stream events, cost counted in tokens. *Reach for it:* expensive variable work whose partial output is useful.
- [**Anthropic**](apis/anthropic/API.md) - Date-pinned version header plus dated opt-in beta flags. *Reach for it:* fast-moving APIs with streamed typed output.
- [**Google Gemini**](apis/gemini/API.md) - Colon methods on named resources, v1/v1beta tracks, safety outcomes in 200. *Reach for it:* model-serving APIs on Google resource conventions.
- [**Mistral AI**](apis/mistral/API.md) - Versioned model IDs, alias rules, retire-or-reroute policy. *Reach for it:* serving engines you replace on a schedule.
- [**Cohere**](apis/cohere/API.md) - Purpose-declared inputs, index-pointing results, billing receipts. *Reach for it:* composable retrieval and RAG primitives.
- [**Hugging Face**](apis/hugging-face/API.md) - Git-style repos with revisions, NDJSON commits, model-suffix provider routing. *Reach for it:* versioned artifact hubs and multi-provider inference routers.

### 📊 Data & Analytics

Warehouses, streams, vectors and event pipelines.

- [**Snowflake SQL API**](apis/snowflake/API.md) - One statements endpoint: 45s sync, then handle; string rows in partitions. *Reach for it:* running long caller-supplied queries with large results.
- [**Databricks**](apis/databricks/API.md) - Per-service versioned RPC paths, exactly-once run tokens, open state enums. *Reach for it:* control planes that trigger and poll long jobs.
- [**Confluent Kafka REST v3**](apis/confluent-kafka-rest/API.md) - Self-describing `kind`/`self` resources, `:verb` actions, numeric `error_code`. *Reach for it:* admin APIs over cluster-shaped infrastructure.
- [**Twilio Segment**](apis/segment/API.md) - Fixed event verbs, client messageIds, clock-skew timestamps; data/errors envelope. *Reach for it:* high-volume event ingestion from untrusted client clocks.
- [**Pinecone**](apis/pinecone/API.md) - Quarterly dated version header, per-index data hosts, eventually consistent 202 writes. *Reach for it:* multi-tenant data services with pinned quarterly versions.

### ☁️ Cloud & Infrastructure

Control planes for slow, asynchronous, reconciled operations.

- [**Cloudflare**](apis/cloudflare/API.md) - `{success, errors, messages, result}` — with correct status codes, not instead of them. *Reach for it:* a uniform response shape, somewhere to put warnings.
- [**Microsoft Azure**](apis/microsoft-azure/API.md) - `202` plus a polled status monitor, required `api-version`, idempotent `POST`. *Reach for it:* operations that routinely outlive a request.
- [**Kubernetes**](apis/kubernetes/API.md) - `spec` you write, `status` the system writes, reconciled not replayed. *Reach for it:* anything where "did it work?" honestly answers "not yet".
- [**Amazon S3**](apis/amazon-s3/API.md) - Bucket hostnames, key paths, `x-amz-meta-` headers, XML errors. *Reach for it:* s3-compatible object storage.
- [**DigitalOcean**](apis/digitalocean/API.md) - Resource-named roots, slugs, and pollable action objects for slow work. *Reach for it:* developer cloud APIs with async infrastructure operations.
- [**Linode**](apis/linode/API.md) - JSON filter header, uniform page envelope, account-wide event feed. *Reach for it:* rich ad hoc filtering across many collections.
- [**Hetzner Cloud**](apis/hetzner/API.md) - Every write returns an Action; labels with selector queries. *Reach for it:* async infrastructure APIs driven by Terraform and scripts.
- [**Fastly**](apis/fastly/API.md) - Immutable config versions to clone/activate; purge by surrogate key. *Reach for it:* configuring production systems needing instant rollback.
- [**HCP Terraform**](apis/terraform-cloud/API.md) - JSON:API runs as state machines with actions and permissions flags. *Reach for it:* multi-step jobs with human approval gates.
- [**HashiCorp Vault**](apis/hashicorp-vault/API.md) - Path-mounted engines, leased secrets, policies on paths and verbs. *Reach for it:* issuing expiring, revocable credentials and secrets.
- [**OCI Distribution**](apis/oci-distribution/API.md) - Digest-addressed blobs, mutable tags, resumable chunked upload sessions. *Reach for it:* storing large immutable artefacts, or building registries.
- [**Elasticsearch**](apis/elasticsearch/API.md) - Underscore system endpoints, query DSL bodies, filter_path everywhere. *Reach for it:* search and analytics query engine APIs.
- [**MongoDB Atlas**](apis/mongodb-atlas/API.md) - Per-resource date versions in Accept header, published sunset lifecycle. *Reach for it:* large control planes evolving at different speeds.
- [**Supabase / PostgREST**](apis/supabase/API.md) - API generated from Postgres schema, secured by row-level security. *Reach for it:* table-centric apps with SQL-defined authorization.

### 🔐 Identity & Security

Who is calling, and proving it.

- [**OAuth 2.0**](apis/oauth2/API.md) - Code plus PKCE, flat token responses, bearer tokens, 2025 BCP rules. *Reach for it:* delegated third-party access to user data.
- [**OpenID Connect**](apis/openid-connect/API.md) - OAuth plus signed ID Token, iss+sub identity, discovery document. *Reach for it:* login and SSO that must identify users.
- [**Auth0 Management**](apis/auth0/API.md) - Provider-qualified user IDs, two metadata buckets, Lucene user search. *Reach for it:* identity admin planes with narrowly scoped machine tokens.
- [**Okta Management**](apis/okta/API.md) - Status-guarded lifecycle verbs, HAL links, E0000 error codes. *Reach for it:* objects moving through governed lifecycle states.
- [**SCIM 2.0**](apis/scim/API.md) - `schemas` URNs, filter language, `PatchOp`, string `status` errors. *Reach for it:* user and group provisioning from IdPs.
- [**RFC 9421 HTTP Message Signatures**](apis/rfc9421/API.md) - `Signature-Input`/`Signature` dictionaries over derived `@` components. *Reach for it:* signed requests, responses and webhooks.
- [**AWS SigV4**](apis/aws-sigv4/API.md) - Per-request signatures over a canonicalised request. *Reach for it:* a stolen credential must not be replayable.

### 📏 Organisation Guidelines

Numbered rules written to make many teams look like one.

- [**Google AIP**](apis/google-aip/API.md) - Resources plus five standard methods; `name` *is* the path. *Reach for it:* many services that must look like one product, generated clients.
- [**Zalando**](apis/zalando/API.md) - Numbered MUST/SHOULD rules, `snake_case`, no URL versioning. *Reach for it:* rules a linter can check and a reviewer can cite.

### 📜 Specifications & RFCs

Implement one and generic tooling already understands you.

- [**RFC 9110 HTTP Semantics**](apis/rfc9110/API.md) - Method semantics, header-obligating status codes, ETag preconditions. *Reach for it:* the HTTP baseline every style assumes.
- [**RFC 9457**](apis/rfc9457/API.md) - The IETF standard error body: `application/problem+json`. *Reach for it:* errors, in any style here. Don't design your own.
- [**RFC 9111**](apis/rfc9111/API.md) - HTTP caching: freshness, validation, `Vary`, invalidation. *Reach for it:* always. Anything sits between you and your clients.
- [**RFC 6585 + RateLimit**](apis/rfc6585/API.md) - Precise 428/429/431 plus IETF RateLimit and RateLimit-Policy headers. *Reach for it:* throttling and conditional writes clients understand.
- [**Idempotency-Key header**](apis/idempotency-key/API.md) - IETF draft-09: quoted key, fingerprint, `400`/`422`/`409`. *Reach for it:* safe retries of POST and PATCH.
- [**RFC 8288 Web Linking**](apis/rfc8288/API.md) - Typed Link headers with registered or URI relation types. *Reach for it:* paging and metadata links independent of body format.
- [**RFC 6902 JSON Patch**](apis/json-patch/API.md) - Ordered op/path operations on JSON Pointers, applied atomically. *Reach for it:* partial updates needing array edits or guards.
- [**RFC 7396 JSON Merge Patch**](apis/json-merge-patch/API.md) - Send changed fields, null deletes, arrays replaced whole. *Reach for it:* simple partial updates on object-shaped resources.
- [**JSON:API**](apis/jsonapi/API.md) - `application/vnd.api+json`: relationships, `included`, sparse fieldsets. *Reach for it:* data that is a graph the client has to traverse.
- [**HAL**](apis/hal/API.md) - _links and _embedded by relation, curies, in-band deprecation. *Reach for it:* minimal hypermedia with generic client libraries.
- [**OData v4.01**](apis/odata/API.md) - $filter/$select/$expand query language, key predicates, $metadata document. *Reach for it:* generic querying by BI and low-code tools.
- [**Server-Sent Events**](apis/sse/API.md) - `text/event-stream`, blank-line framing, free reconnection. *Reach for it:* results that arrive in pieces, one direction only.
- [**Standard Webhooks**](apis/standard-webhooks/API.md) - Signed `webhook-id` / `-timestamp` / `-signature` deliveries. *Reach for it:* events you push to endpoints you don't control.
- [**CloudEvents**](apis/cloudevents/API.md) - Four required attributes around opaque data, ce- headers or JSON. *Reach for it:* events crossing brokers, routers and team boundaries.
- [**AsyncAPI 3**](apis/asyncapi/API.md) - Channels separate from send/receive operations, per-protocol bindings. *Reach for it:* describing message-driven and broker APIs.
- [**WebSub**](apis/websub/API.md) - Hub-mediated webhooks: `Link` discovery, challenge verification, leases, signed delivery. *Reach for it:* public subscriptions to a resource's updates.

### 🔌 Non-HTTP

A different transport, the same design questions.

- [**GraphQL**](apis/graphql/API.md) - One endpoint, a typed schema, cursor connections, no versioning. *Reach for it:* clients need different shapes of the same data.
- [**gRPC**](apis/grpc/API.md) - Four RPC kinds, propagating deadlines, a 17-value status enum. *Reach for it:* services calling services, at volume, inside your own system.
- [**WebSocket**](apis/websocket/API.md) - Upgraded full-duplex stream, named subprotocol, close codes, jittered reconnect. *Reach for it:* both sides sending at any moment.

---

## What's inside every file

| # | Section | What it captures |
|---|---------|-----------------|
| 1 | Front matter | When to pick this style, and when not to |
| 2 | Identity in one line | The style, recognisable in a sentence |
| 3 | Rules | Directives an agent can follow, with real field names, headers and status codes |
| 4 | Recognisable markers | The five things that make an API look like this one |
| 5 | Do not copy | The backward-compatibility scars, and what to do instead |
| 6 | Sources | A dated link per page read, and an explicit list of what could not be verified |

Several are designed to be combined. RFC 9457 replaces the error body of any style; RFC 9111 governs caching for all
of them; Standard Webhooks or CloudEvents cover the outbound half; SSE supplies the wire format streaming APIs rely on.
The installer's `--errors` and `--caching` flags append the first two for you.

---

## Check your own API against it

The rules are also a linter. Point it at an OpenAPI description and it reports
what it finds, citing the rule each finding came from:

```bash
python3 scripts/review-openapi.py openapi.yaml
```

```
  [error] pagination-offset -- 1 place
      Offset pagination (`page`/`offset`) skips and duplicates rows whenever
      the collection changes between pages. Use a cursor.
      see UNIVERSAL.md#pagination
        GET /getUsers -- parameter `page`

  [warning] integer-id -- 8 places
      An integer identifier tells the world how many you have and lets anyone
      walk your data by counting. Use an opaque, type-prefixed string.
      see UNIVERSAL.md#identifiers
        Order.id -- type `integer`
        Order.petId -- type `integer`
        ... and 6 more (--max-per-rule 0 to see them)
```

Twenty rules, grouped so one mistake in forty places reads as one mistake.
Exits non-zero on errors, so it gates a pull request; `--json` for tooling,
`--markdown` for a CI summary, `--strict` to fail on warnings too, `--rules` to
list everything it checks.

Among them, `success-flag` catches the Slack antipattern in your own spec — a
boolean `success` or `ok` in a 2xx body means failures are reported in the body
where `raise_for_status()` cannot see them — and `float-money` catches a
genuine bug class: a `price` typed as a JSON number is an IEEE double, so
`0.1 + 0.2` is not `0.3` and cents go missing.

It reads structure, not intent, so it also prints the checks it *cannot* make
from a description — whether your cursors are really opaque, whether your
writes are really idempotent — rather than pretending a clean run means a good
API.

No dependencies for JSON specs; PyYAML only if you feed it YAML.

---

## What makes this different

Two things, and they are both in the files rather than in this README.

**Every claim is sourced, and some are measured.** Most API style guides are
written from memory. These cite the vendor page each rule came from, and where
the docs were silent, the answer came from asking the live API. The scripts are
in [`scripts/verify/`](scripts/verify) and the raw output is in
[VERIFICATION.md](VERIFICATION.md), so you can check the work or re-run it after
the vendor changes something.

Four things the documentation does not tell you, measured on 2026-12-25:

- GitHub's error body is `{message, documentation_url, status}` — and `status`
  is a **string**, `"404"`. No GitHub doc prints the envelope.
- Cloudflare nests the real cause under an undocumented `error_chain`, returns
  several errors at once, and — unlike Slack's identical-looking envelope —
  pairs it with a correct status code. The page that would have documented any
  of this is a 404.
- A `304 Not Modified` costs **nothing** on GitHub's authenticated bucket:
  four ETag replays, `x-ratelimit-used` pinned at 53. The rate-limit docs never
  say either way, and the answer is what makes ETag polling viable.
- `GET /repos/{owner}/{repo}/` with a trailing slash is a **404** where the same
  path without it is a 200.
- Discord's unauthenticated `401` carries `"code": 0` — the catch-all — and **no
  rate-limit headers at all**, so the documented error model only begins once a
  request is authenticated and routed.

**Every file has a "do not copy" section.** These APIs carry fifteen years of
compatibility scars, and a list that copies them uncritically is worse than no
list. Stripe's form-encoded bodies and Unix timestamps, Twilio's PascalCase
requests against snake_case responses, Google's colon-delimited custom methods —
all called out, with what to do instead. The point is to imitate the judgment,
not the scar tissue.

---

## The one table worth the visit

Where the four genuinely disagree, with a recommendation for each. Full
reasoning in [UNIVERSAL.md](UNIVERSAL.md#part-2-where-they-disagree).

| Question | Stripe | GitHub | Google | Twilio |
|---|---|---|---|---|
| Forbidden resource | not established | **`404`** | `403`, checked before existence | not established |
| Page links live in | `has_more` + last ID | `Link` header | `next_page_token` | `next_page_uri` |
| Total count | no | no | optional estimate | no |
| Cursor is | an object ID | opaque | strictly opaque | opaque token |
| Partial update | `PATCH` | `PATCH` | `PATCH` only, with `update_mask` | `POST` |
| Version pinned by | account + header | date header | URL segment | date in path |
| Timestamps | Unix seconds | ISO 8601 | ISO 8601 | RFC 2822 |

"not established" means the vendor documents what `403` *means* but not what it
returns for a resource belonging to another account. Rather than guess, it is
left open — and [CONTRIBUTING.md](CONTRIBUTING.md) explains how to close it.

---

## Contributing

A new `API.md` is welcome if it follows the format and **cites its sources**.
An unsourced rule will not be merged — the sourcing is the product. See
[CONTRIBUTING.md](CONTRIBUTING.md).

Most wanted: corrections with a script that proves them, a measured answer to anything a file lists under
"not verified", and new reviewer rules with a fixture that proves they fire. Corrections to anything already
here are worth more than a new file.
## License

[CC0 1.0](LICENSE). Public domain. Copy these into your repo, change them,
ship them, no attribution needed.
