# API.md — GraphQL style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a schema, not a set of endpoints.
>
> **Pick this style when** clients need different shapes of the same data and
> you would rather let them ask than ship an endpoint per screen.
>
> **Do not pick it when** your consumers are a handful of services you control,
> or when caching, rate limiting and HTTP semantics matter more than query
> flexibility. You are giving all three up, and this file is explicit about
> that.

## Identity in one line

One endpoint, a typed schema, cursor connections, partial responses, and no
versioning.

---

## Rules

### Transport

- **One endpoint**, usually `/graphql`. "All GraphQL requests for a given
  service should be directed to this endpoint", and entities "are not
  identified by URLs."
- **`POST` is required** for queries and mutations; `GET` may be accepted for
  queries only. Never for mutations.
- `Content-Type: application/json`, body `{ query, operationName, variables,
  extensions }`. A missing content type "should" get a `4xx`.
- Clients should send `Accept: application/graphql-response+json`.
- Put GraphQL **after** authentication middleware, and do authorisation in
  resolvers — which is what makes a partial response possible when one field is
  forbidden.

### Status codes: the nuance everyone gets wrong

GraphQL is widely described as "always 200". That is not what the guidance says.

> "If a response contains a `data` key and its value is not `null`, then the
> server should respond with a `2xx` status code … This is the case even if the
> response includes errors, since HTTP does not yet have a status code
> representing 'partial success.'"

So:

- **Partial success → `2xx`.** Some fields resolved, some errored. There is
  genuinely no HTTP status for this, and inventing one is worse.
- **Validation errors that prevent execution → "typically a `400`".** Nothing
  ran, so nothing is partial.
- With `application/graphql-response+json`, "the server will reply with a `4xx`
  or `5xx` status code if a valid GraphQL request fails to execute."
- With legacy `application/json`, a `2xx` "should be used".

The media type you negotiate decides whether a failed execution is `200` or
`4xx`. That is the actual rule, and it is a better position than the folklore —
but note it still means a client cannot rely on the status alone.

### The response

Three top-level keys: `data`, `errors`, `extensions`.

- At least one of `data` or `errors` is present. Both together is "a partial
  response".
- Request errors (syntax, validation) happen before execution, so `data` is
  absent entirely.
- Field errors let execution continue, so `data` appears **alongside** `errors`.
- **"If no errors were returned, the `errors` field must not be present"** —
  not an empty array.
- `extensions` is implementation-defined and must be an object. It is where
  rate-limit or telemetry information goes.

### Connections, for pagination

The Relay Cursor Connections shape, which has become the de facto standard:

```graphql
friends(first: 10, after: "opaqueCursor") {
  edges { cursor node { id name } }
  pageInfo { hasNextPage hasPreviousPage startCursor endCursor }
}
```

- Any type whose name ends in `Connection` is one. Its `edges` returns a list of
  an edge type; its `pageInfo` **must** be a non-null `PageInfo`.
- An edge **must** have `node` (which cannot be a list) and `cursor` (serialised
  as a String, **opaque to the client**).
- `PageInfo` **must** have non-null `hasPreviousPage` and `hasNextPage`.
  `startCursor` and `endCursor` may be null when there are no results.
- Forward args `first`/`after`, backward args `last`/`before`. A connection
  field must include one direction or both. Negative `first` or `last` throws.
- **Using `first` and `last` together is "strongly discouraged"** — not
  forbidden, which is a standard declining to decide.
- **Edge ordering is the same either direction.** `last`/`before` does not
  reverse the list.
- `hasNextPage` must be accurate with `first`/`after`; with `last`/`before` it
  may be answered only "if it can do so efficiently".

**Why `cursor` lives on the edge, not the node:** "We wouldn't want the cursor
to live on the `User` type; it's a property of the connection, not of the
object." The edge is also where relationship-specific data goes — when a
friendship began, not when the user signed up. That is the real argument for the
extra layer, and it is a good one.

Offsets are rejected for the usual reason: "if new records are added to the
database after the user has made a request for a page of results, then offset
calculations for subsequent pages may become ambiguous."

### Nullability

- **Every field is nullable by default**, because "a database could go down, an
  asynchronous action could fail".
- Non-null is a *guarantee to clients*, and the cost is that an error in a
  non-null field makes "the previous parent field … `null` instead". A null
  propagates up to the nearest nullable ancestor, taking its siblings with it.
- So use non-null "occasionally", where null is genuinely not a valid value.
  Over-applying it converts a partial response into an empty one.

### No versioning

> "GraphQL takes a strong opinion on avoiding versioning by providing the tools
> for the continuous evolution of a GraphQL schema."

Because "GraphQL only returns the data that's explicitly requested, so new
capabilities can be added via new types or new fields on existing types without
creating a breaking change." The result is "a common practice of always
avoiding breaking changes and serving a versionless API."

This is the same conclusion [Zalando reaches for
REST](../zalando/API.md#versioning-which-they-would-rather-you-didnt) (#113),
arrived at from the type system rather than from governance. GraphQL just has a
stronger mechanism for it: a client that never asked for a field cannot be
broken by its absence.

### Mutations

- One input argument, always named `input`: `MUTATION_NAME(input: {…})`.
  Convention is `MutationNameInput` and `MutationNamePayload`.
- **Errors-as-data for domain failures.** The payload carries both the result
  and a typed error list:

  ```graphql
  createUser(input: CreateUserInput!): CreateUserPayload!
  # CreateUserPayload { user: User, userErrors: [UserError!]! }
  # UserError { message: String!, field: [String!], code: UserErrorCode! }
  ```

- The split that matters: **top-level `errors` for exceptional failures**
  (infrastructure, invalid GraphQL, missing auth), **`userErrors` for business
  rules and validation**. A failed password policy is data, not an exception —
  it is expected, typed, and the client must render it.

### Global object identification

- `interface Node { id: ID! }`. The server "must provide an interface called
  `Node`" with "exactly one field, called `id` that returns a non-null `ID`".
- A root `node(id: ID!): Node` field, so any object can be refetched from its
  id alone. Refetching something gone returns `null`.
- "If two objects appear in a query, both implementing `Node` with identical
  IDs, then the two objects must be equal."
- This is what makes normalised client caches work. Without stable global ids a
  cache cannot tell that the user in one query is the user in another.

---

## Recognisable markers

1. A single `/graphql` endpoint, `POST`, with a `query` in a JSON body.
2. `data` and `errors` coexisting as a partial response.
3. `edges`/`node`/`cursor` plus `pageInfo` connections.
4. `input:` as the sole mutation argument, with `userErrors` in the payload.
5. A `Node` interface and a `node(id:)` root field.

---

## Do not copy

- **Giving up HTTP, then missing it.** One endpoint and `POST` means no URL
  caching, no `ETag`, no `304`, no CDN, and no per-route rate limits. Every
  one of those has to be rebuilt in your resolver layer. Go in knowing.
- **`200` for everything.** Widely practised and **not** what the guidance says.
  A request that failed validation and never executed should be `400`. Only
  genuine partial success earns a `2xx` with errors.
- **An empty `errors: []`.** The guidance is explicit: if there were no errors,
  the field must not be present. Clients check presence.
- **Non-null everywhere.** It reads like rigour and it converts recoverable
  field errors into whole-response nulls. Null bubbles.
- **`first` and `last` in one query.** "Strongly discouraged" rather than
  banned, which means someone will do it. Reject it in your schema.
- **Connections for short, bounded lists.** `edges { node { … } }` on a
  three-element list is ceremony. A plain list is fine when a list is fine.
- **Versionlessness as an excuse not to deprecate.** "Never break anything"
  works only if you also remove nothing, which eventually means a schema no one
  can read.

---

## Sources

Read 2026-12-25:
[serving over HTTP](https://graphql.org/learn/serving-over-http/) ·
[pagination](https://graphql.org/learn/pagination/) ·
[schema design](https://graphql.org/learn/schema-design/) ·
[response format](https://graphql.org/learn/response/) ·
[error handling](https://graphql.org/learn/error-handling/) ·
[global object identification](https://graphql.org/learn/global-object-identification/) ·
[Relay Cursor Connections](https://relay.dev/graphql/connections.htm) ·
[GitHub: forming calls with GraphQL](https://docs.github.com/en/graphql/guides/forming-calls-with-graphql)

Quoted above: the single-endpoint and method rules, the status-code guidance
including the "partial success" sentence, the three top-level response keys and
their coexistence rules, the full Relay connection structure and argument rules,
the offset critique, default nullability and null propagation, the versioning
position, the mutation `input` convention and the `userErrors` pattern, and the
`Node` interface requirements.

A caveat the source itself offers, worth passing on: graphql.org's
best-practices section says its articles "should not be taken as gospel, and in
some cases may rightfully be ignored in favor of some other approach."

Not verified: the `@deprecated` directive is **not** mentioned on the
schema-design page — the schema-change-management page was not read, so it is
not described here. GitHub's GraphQL rate limiting, query cost, node limits and
the `rateLimit` query field were not read, so this file makes no claim about
them; `extensions` is noted only as the place such information conventionally
goes. The GraphQL specification itself (spec.graphql.org) was not fetched, so
every statement above rests on graphql.org's rendering of it.
