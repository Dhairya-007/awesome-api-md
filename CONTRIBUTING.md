# Contributing

The sourcing is the product. A rule without a source will not be merged, however
true it is.

## Adding an API.md

Copy the shape of an existing file in [`apis/`](apis). Four parts, in order:

1. **Front matter** — what the file is, when to pick this style, when not to,
   and the style's identity in one line.
2. **Rules** — written as directives an agent can follow, not as a summary of
   someone's docs. "Prefix every ID with its type", not "Stripe prefixes IDs".
   Include the real field names, header names and status codes.
3. **Recognisable markers** — the five things that make an API look like this
   one, most distinctive first.
4. **Do not copy** — the parts that exist for backward compatibility rather than
   because they are good, and what to do instead. A file without this section
   is incomplete; every mature API has scars.
5. **Sources** — a link per documentation page you read, with the date, and an
   explicit list of what you could **not** verify.

## Sourcing rules

- Link the specific page, not the docs homepage.
- Date every source. These APIs change.
- If a claim came from the live API rather than the docs, add a script to
  [`scripts/verify/`](scripts/verify) and a section to
  [VERIFICATION.md](VERIFICATION.md) with the question, the method, the raw
  output and the date.
- **Write down what you could not establish.** A gap marked as a gap is useful.
  The same gap filled with a confident guess is how these files become wrong.

## Writing a verification script

Two rules, both learned by getting it wrong — the story is at the end of
[VERIFICATION.md](VERIFICATION.md):

- **Print enough context to catch your own confounds.** Status line, quota
  headers, full body. A bare status code is how you publish a rate-limit error
  as a finding.
- **Fail loudly when the measurement is meaningless.** If the rate-limit bucket
  is empty, abort with a message. Do not emit numbers that look like data.

Scripts should need nothing but `curl` and `bash`, read only public data, and
run without credentials where possible. If a token is needed, read it from an
environment variable and say which scopes it needs — never commit one, and never
require more scope than reading public data.

## Adding a reviewer rule

[`scripts/review-openapi.py`](scripts/review-openapi.py) turns the prose into
checks. A new rule needs three things:

1. An entry in `RULES` with a level, the reason in one or two sentences, and a
   link to the section of a file that argues for it. A rule with no reference
   is an opinion.
2. A case added to `scripts/fixtures/bad.json` that makes it fire, and nothing
   in `scripts/fixtures/good.json` that makes it fire by accident.
3. Its name added to the expected set in
   `.github/workflows/review-openapi.yml`, so CI fails if the rule silently
   stops working.

If a rule cannot be checked from a description — anything about intent, or
runtime behaviour — add it to `MANUAL` instead, so the tool reports it as
something to review by hand rather than quietly ignoring it.

Levels: `error` for something that will bite a client, `warning` for a decision
that is usually wrong, `info` for a convention worth knowing about. Only
`error` fails a run by default.

## Corrections

Worth more than new files. If something here is wrong, say what it should be and
where you checked. If you have a script, even better.

## Scope

In scope: how an HTTP or RPC API names, shapes, paginates, versions and fails.

Out of scope: client libraries, API gateways, framework tutorials, and links to
other lists. This is a set of files you commit, not a directory of tools.
