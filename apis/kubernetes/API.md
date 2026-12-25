# API.md — Kubernetes style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a declarative API: clients write desired state,
> the system reconciles toward it, and nothing is an imperative command.
>
> **Pick this style when** your API controls something that takes time to
> change and can drift — infrastructure, deployments, devices, long-running
> jobs. Anywhere the honest answer to "did it work?" is "not yet."
>
> **Do not pick it when** your operations complete during the request. A
> declarative wrapper around a synchronous CRUD API is pure ceremony.

## Identity in one line

Every object is `apiVersion`, `kind`, `metadata`, `spec` and `status`; the
client owns `spec`, the system owns `status`, and the system drives toward the
most recent `spec` rather than replaying the path it took.

---

## Rules

### The object shape

Every object **MUST** carry `kind` and `apiVersion`, and has `metadata`:

```jsonc
{
  "apiVersion": "deploy.example.com/v1",   // GROUP/VERSION
  "kind": "Deployment",                     // CamelCase, singular
  "metadata": { "name": "web", "namespace": "default", "uid": "...",
                "resourceVersion": "41502", "generation": 3 },
  "spec":   { "replicas": 5 },              // desired state — the client writes this
  "status": { "readyReplicas": 3 }          // observed state — the system writes this
}
```

- `kind` is CamelCase and **singular**; the resource in the URL is lowercase
  and **plural**. `Deployment` the kind, `deployments` the path segment.
- `apiVersion` is `GROUP/VERSION`, with an empty group for your core types.
- An object with `spec` and `status` **should not have other top-level fields**
  beyond the standard metadata ones. Everything belongs in one of the two.

### `spec` and `status` are owned by different parties

The division that makes the whole style work.

- **`spec` is the complete description of desired state**, persisted with the
  object. If the spec is deleted, the object is purged.
- **`status` summarizes current state**, written by automated processes.
- `POST` and `PUT` **MUST ignore any `status` the client sends.** Expose a
  `/status` subresource so system components can update it without touching
  spec. Users get write on spec and read on status; controllers the reverse.
- **Be level-based, not edge-based.** If a client sets replicas 2 → 5 → 3, the
  system "is not required to 'touch base' at 5" — it drives toward the most
  recent spec. This is what makes the API tolerant of lost messages, restarts
  and out-of-order delivery: state is re-read, not replayed. An API that must
  see every transition breaks the first time a client retries.

### `resourceVersion` and optimistic concurrency

- Every object carries `metadata.resourceVersion`, "a string that identifies
  the internal version of this object." It **MUST be treated as opaque by
  clients and passed unmodified back to the server**.
- Do not assume it means anything across namespaces, kinds or servers.
- On a list, `metadata.resourceVersion` is the version the collection was built
  at; on an object, when that object last changed.
- **Updates carry it as a precondition.** A `PUT` sends the `resourceVersion`
  of the object it read. If the object changed in between, the server returns
  **`409 Conflict`**, and the client is expected to re-read, re-apply its
  change, and try again.
- That is the whole concurrency model: no locks, no transactions, no
  last-write-wins. The loser of a race is told, and retries against fresh
  state.
- `generation` is a separate, system-set, monotonically increasing counter for
  the desired state. Pair it with `status.observedGeneration` so a client can
  tell whether the status it is reading reflects the spec it wrote — without
  it, "status says ready" is unfalsifiable.

### Conditions, not phases

- Report state as a **list of condition objects, treated as a map keyed by
  `type`**:

  ```jsonc
  "conditions": [{
    "type": "Ready",
    "status": "True",                      // True | False | Unknown
    "observedGeneration": 3,
    "lastTransitionTime": "2026-12-25T09:41:00Z",
    "reason": "AllReplicasReady",          // CamelCase, one word, required
    "message": "5 of 5 replicas are ready"
  }]
  ```

- `status` is three-valued: `True`, `False`, **`Unknown`**. The third is the
  honest one — "I cannot currently tell" is a real state and a boolean cannot
  hold it.
- **`reason` is required** and machine-readable; `message` is for humans.
- A single `phase` enum is **deprecated** in favour of conditions, because an
  object is rarely in exactly one state: it can be scheduled, not ready, and
  degraded at once.

### `metadata`: labels versus annotations

Both are string maps. The difference is who they are for.

- **Labels are for selection by end users** — "select the pods that match this
  query." Keep them short; they are indexed and queryable.
- **Annotations are for tooling** — third-party automation decorating objects
  with metadata for its own use. Not queryable, no size discipline implied.
- Unprefixed keys are reserved for end users; **third parties must use
  prefixed keys**, and reserve your own domain's prefix for yourself.
- Keys are lowercase with dashes, not camelCase — the one place the convention
  inverts, because they are user-facing identifiers rather than API fields.

### Lists and chunked pagination

- A list kind is named `<Kind>List` and uses a **required `items` field**. Any
  kind with `items` is a list kind.
- Pagination is `limit` plus an opaque `continue` token returned in
  `metadata.continue`; pass it back as `?continue=`. An empty token means the
  end.
- `metadata.resourceVersion` stays the **same across every chunk**, so the walk
  is a consistent snapshot rather than a drifting window. This is the thing
  most cursor APIs do not offer, and it is why a `410` matters:
- **An expired continue token is `410 Gone`**, not an empty page and not a
  silent restart. The snapshot it referred to is no longer retained, so the
  client must start over or give up consistency. Saying so is what lets the
  client choose.
- `remainingItemCount` may be returned, and is omitted when selectors are in
  play — an estimate you cannot always give is better omitted than guessed.

### Watch

- `GET /<plural>?watch=true&resourceVersion=<rv>` streams change events rather
  than making clients poll.
- Three start semantics, and the distinction matters:
  - **resourceVersion unset** — a quorum read, then a synthetic `ADDED` for
    every existing object, then changes. "Give me the world, then the delta."
  - **`resourceVersion=0`** — the same, from any cached state, cheaper and
    possibly stale.
  - **resourceVersion set to a real value** — no synthetic events, only changes
    after that version.
- A client asking for a version older than the server retains gets **`410
  Gone`**, and servers "are not required to serve all older resource versions."
- Support `allowWatchBookmarks=true`: periodic no-op events that advance the
  client's resourceVersion so a quiet stream does not expire. Clients
  "shouldn't assume bookmarks are returned at any specific interval."

### Errors

- Return a single `Status` kind from every endpoint on error, carrying
  `status`, `message`, `reason`, `details` and `code`.
- `reason` is "machine-readable, one-word, CamelCase" — `NotFound`,
  `AlreadyExists`, `Conflict`, `Invalid`, `Forbidden`, `Timeout`.
- Distinguish two kinds of bad request, which almost no API does:
  **`Invalid`** means the call could succeed with different data;
  **`BadRequest`** means it can never succeed. The first is the caller's input,
  the second is the caller's code.
- `details.retryAfterSeconds` tells a client when to come back.
- Reject unknown fields on request, configurably: `Ignore`, `Warn` (default,
  via a `Warning` header) or `Strict` (`400`). A typo'd field name that is
  silently dropped is the most expensive class of API bug there is.

### Verbs and apply

- `get`, `list`, `watch`, `create`, `update`, `patch`, `delete`,
  `deletecollection`. **An update is not a patch** — update replaces, patch
  modifies, and the HTTP verb for patch is `PATCH`.
- Select the patch semantics by `Content-Type`:
  `application/json-patch+json` (RFC 6902),
  `application/merge-patch+json` (RFC 7386), and
  `application/apply-patch+yaml` for server-side apply.
- **Server-side apply** "treats the request as a create if the object does not
  yet exist, and a patch otherwise" — one idempotent operation for "make it
  look like this", which is the declarative model's natural write.
- `?dryRun=All` runs admission, defaulting and validation without persisting.
  A client can then validate before committing, which turns a class of runtime
  failure into a pre-flight check.
- Two-phase deletion: a graceful request sets `deletionTimestamp` (not settable
  by a client), finalizers run, and only once the last finalizer is removed is
  the object actually gone.

### Naming

- JSON fields are `camelCase`. Field names are **declarative, not imperative**
  — they describe state, not commands.
- Time fields end in `Time`; durations end in `Seconds`
  (`terminationGracePeriodSeconds`). Never `stamp`.
- References by name are `fooName`; by object, `fooRef`; lists, `fooRefs`.
- Booleans read as adjectives: `fooable`, not `isFooable`.
- Use `int32`, no unsigned integers, avoid floats. An `int64` must stay inside
  ±2^53 or be a string, because JSON numbers are doubles.
- Dates are RFC 3339 strings.
- **Do not use maps of subobjects.** Use a list whose entries carry a `name`:
  `ports: [{name: www, containerPort: 80}]`. A map key cannot be renamed,
  validated or extended; a field can.

---

## Recognisable markers

1. `apiVersion` / `kind` / `metadata` / `spec` / `status` on every object.
2. `resourceVersion` as an opaque update precondition, with `409` on conflict.
3. Conditions keyed by `type`, with `Unknown` as a first-class value.
4. `?watch=true` streaming, and `410 Gone` for a version no longer retained.
5. Server-side apply as the write path, and `?dryRun=All` before it.

---

## Do not copy

- **The ceremony, on a synchronous API.** Spec/status, generations, resource
  versions and finalizers exist because reality lags intent. If your writes
  complete inside the request, all of it is cost with no benefit.
- **Strategic merge patch.** A third, Kubernetes-specific patch semantics on
  top of the two IETF ones. The project's own conventions now say server-side
  apply "has superseded" it, and it never worked with custom resources. Two
  patch types are already one more than most APIs need.
- **A `kind` field inside the body that duplicates the URL.** It earns its keep
  for Kubernetes because objects travel in YAML files and multi-object streams
  detached from any URL. If yours only ever arrive over HTTP at a typed
  endpoint, the URL already said what it is.
- **Namespaces, unless you need them.** A mandatory two-level identity
  (`namespace` + `name`) on every object is real overhead. Adopt it when you
  have genuine multi-tenancy, not for symmetry.
- **`resourceVersion` ordering.** It is documented as opaque, and separately as
  orderable within one resource type on recent versions, with extension servers
  exempt. Reading it as a sequence is the kind of thing that works until it
  does not. Treat it as an opaque token and nothing else.

---

## Sources

[Kubernetes API conventions](https://github.com/kubernetes/community/blob/master/contributors/devel/sig-architecture/api-conventions.md)
and [API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/),
read 2026-12-25.

Read verbatim and quoted above: the object shape and the `kind`/`apiVersion`
requirements, spec/status ownership and level-based behaviour, the conditions
structure, labels versus annotations, `resourceVersion` opacity, the `409`
conflict model, list kinds and `items`, watch start semantics and `410`,
`Invalid` versus `BadRequest`, field validation, the verb and patch-type lists,
server-side apply, dry run, finalizers, and the naming rules.

**Weaker provenance, flagged rather than dropped:** the chunked-pagination
details (`metadata.continue`, `remainingItemCount`, the expired-token `410`),
the `Status` object's field list and the `reason`-to-HTTP-status table, and the
watch event-type names (`ADDED`, `MODIFIED`, `DELETED`, `BOOKMARK`) came from a
summary of a section too long to read in full, not from the verbatim text.
They match the project's published behaviour, but treat them as the least
certain claims on this page and check the source before relying on the exact
mapping.
