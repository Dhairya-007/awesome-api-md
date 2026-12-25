#!/usr/bin/env python3
"""Check an OpenAPI description against the conventions in UNIVERSAL.md.

    python3 scripts/review-openapi.py openapi.yaml
    python3 scripts/review-openapi.py openapi.json --json

Every finding cites the rule it came from, so the output is reviewable rather
than a score. Exits 1 if anything at `error` level is found, 0 otherwise, so it
can gate a pull request.

Needs no dependencies for JSON. YAML needs PyYAML; without it, convert first
with any tool that emits JSON.

This is deliberately a linter and not a judge. It reads structure, not intent,
so it reports what looks wrong and leaves the decision to you. Rules that
cannot be checked from a description alone -- whether your cursors are opaque,
whether writes are really idempotent -- are listed by `--rules` as manual
checks.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter

RULES = {
    "pagination-offset": (
        "error",
        "Offset pagination (`page`/`offset`) skips and duplicates rows whenever "
        "the collection changes between pages. Use a cursor.",
        "UNIVERSAL.md#pagination",
    ),
    "pagination-missing": (
        "warning",
        "A collection endpoint with no pagination parameters. Adding pagination "
        "later is a breaking change, and you will need it later.",
        "UNIVERSAL.md#pagination",
    ),
    "pagination-no-limit": (
        "warning",
        "Pagination with no page-size parameter lets a caller ask for everything.",
        "UNIVERSAL.md#pagination",
    ),
    "total-count": (
        "warning",
        "A total count is an expensive query almost no caller needs, and once it "
        "is in your response shape you can never remove it.",
        "UNIVERSAL.md#pagination",
    ),
    "error-schema-missing": (
        "error",
        "An error response with no schema. Clients cannot branch on a shape that "
        "is not described.",
        "UNIVERSAL.md#errors",
    ),
    "error-no-code": (
        "error",
        "An error schema with no stable machine-readable code field. A client "
        "forced to match on `message` is a client you have broken.",
        "UNIVERSAL.md#errors",
    ),
    "mixed-casing": (
        "error",
        "Property names mix casing conventions. Pick one and use it in requests "
        "and responses alike.",
        "apis/twilio/API.md#do-not-copy",
    ),
    "timestamp-format": (
        "warning",
        "A time field that is not ISO 8601. Unix seconds and RFC 2822 are both "
        "compatibility scars, not designs.",
        "UNIVERSAL.md#naming-and-types",
    ),
    "integer-id": (
        "warning",
        "An integer identifier tells the world how many you have and lets anyone "
        "walk your data by counting. Use an opaque, type-prefixed string.",
        "UNIVERSAL.md#identifiers",
    ),
    "put-for-partial": (
        "warning",
        "`PUT` used where a partial update is meant. Use `PATCH`.",
        "UNIVERSAL.md#writes",
    ),
    "no-429": (
        "warning",
        "No 429 documented on any operation. A client that only learns its "
        "budget by exceeding it cannot be well behaved.",
        "UNIVERSAL.md#operational-honesty",
    ),
    "delete-returns-body": (
        "info",
        "`DELETE` documented with a response body. 204 No Content is the "
        "convention all four reference APIs follow.",
        "UNIVERSAL.md#writes",
    ),
    "verb-in-path": (
        "warning",
        "A verb in the path. Model the action as a resource or a state "
        "transition on a field you already have.",
        "UNIVERSAL.md#part-2-where-they-disagree",
    ),
    "success-flag": (
        "error",
        "A boolean success flag in a 2xx body means failure is reported in the "
        "body. raise_for_status() cannot see it, retry middleware cannot see a "
        "429 inside a 200, and your error-rate graph stays flat through an "
        "outage. Keep the flag if you like, but use real status codes too.",
        "apis/slack/API.md#http-200-for-failures",
    ),
    "error-shapes-differ": (
        "warning",
        "Error responses use several different schemas. A client then needs one "
        "parser per endpoint. Define one error schema and reference it.",
        "UNIVERSAL.md#errors",
    ),
    "path-casing": (
        "warning",
        "Path segments mix casing conventions. Pick one for paths and keep it.",
        "UNIVERSAL.md#naming-and-types",
    ),
    "float-money": (
        "error",
        "A money field typed as a JSON number. JSON numbers are IEEE doubles, "
        "so 0.1 + 0.2 is not 0.3 and cents go missing. Use a string with a "
        "documented decimal format, or an integer of minor units.",
        "apis/shopify/API.md#shape",
    ),
    "map-of-objects": (
        "warning",
        "A map whose values are objects. A map key cannot be renamed, "
        "validated or deprecated. Use a list whose entries carry a `name` "
        "field instead.",
        "apis/kubernetes/API.md#naming",
    ),
    "phase-enum": (
        "warning",
        "A single `phase`-style enum. An object is rarely in exactly one "
        "state. Report a list of conditions keyed by type, each with its own "
        "True/False/Unknown status.",
        "apis/kubernetes/API.md#conditions-not-phases",
    ),
    "problem-media-type": (
        "info",
        "Error responses are typed `application/json`. RFC 9457 defines "
        "`application/problem+json` for exactly this, and a gateway or client "
        "library can recognise it without reading your docs.",
        "apis/rfc9457/API.md#the-media-type",
    ),
}

MANUAL = [
    "Are cursors opaque, or do they leak an offset? (UNIVERSAL.md)",
    "Are writes safe to retry -- idempotency key, or idempotent by construction?",
    "Does an unversioned request get the OLDEST supported version, not the newest?",
    "Do rate-limit headers appear on SUCCESSFUL responses, not only on 429s?",
    "Have you decided 403-vs-404 for forbidden resources, and written down why?",
    "Does a 304 avoid costing the caller rate limit?",
    "Does anything return partial success? It should not.",
]

CASE_PATTERNS = {
    "snake_case": re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$"),
    "camelCase": re.compile(r"^[a-z][a-z0-9]*([A-Z][a-z0-9]*)*$"),
    "PascalCase": re.compile(r"^[A-Z][a-z0-9]*([A-Z][a-z0-9]*)*$"),
    "kebab-case": re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$"),
}

OFFSET_PARAMS = {"page", "offset", "page_number", "pageNumber", "skip", "start"}
CURSOR_PARAMS = {"cursor", "page_token", "pageToken", "starting_after",
                 "ending_before", "after", "before", "next_cursor", "since"}
LIMIT_PARAMS = {"limit", "per_page", "perPage", "page_size", "pageSize",
                "count", "max_results", "maxResults", "PageSize"}
TOTAL_FIELDS = {"total", "total_count", "totalCount", "count", "total_size",
                "totalSize", "total_results", "totalResults", "num_results"}
CODE_FIELDS = {"code", "error_code", "errorCode", "type", "reason", "error",
               "status", "error_type", "errorType", "slug", "id"}
TIME_HINT = re.compile(r"(^|_)(at|time|timestamp|date|created|updated|expires|ts)($|_)", re.I)
SUCCESS_FLAGS = {"success", "ok", "succeeded", "is_success", "isSuccess",
                 "error", "failed"}
MONEY_HINT = re.compile(
    r"(^|_)(price|amount|cost|total|subtotal|balance|fee|salary|revenue|"
    r"discount|tax|refund)($|_)|"
    r"(price|amount|cost|total|balance|fee)([A-Z]|$)", re.I)
PHASE_FIELDS = {"phase", "state", "lifecycle_state", "lifecycleState"}
VERB_SEGMENTS = {"get", "create", "update", "delete", "list", "fetch", "set",
                 "add", "remove", "make", "do", "perform", "execute", "send",
                 "post", "put", "new", "search", "find", "retrieve"}


class Finding:
    __slots__ = ("rule", "where", "detail")

    def __init__(self, rule: str, where: str, detail: str = "") -> None:
        self.rule, self.where, self.detail = rule, where, detail

    @property
    def level(self) -> str:
        return RULES[self.rule][0]

    def as_dict(self) -> dict:
        level, why, ref = RULES[self.rule]
        return {"rule": self.rule, "level": level, "where": self.where,
                "detail": self.detail, "why": why, "reference": ref}


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    try:
        import yaml
    except ImportError:
        sys.exit(f"{path} is not JSON, and PyYAML is not installed to read YAML.\n"
                 "Install it (pip install pyyaml) or convert the file to JSON.")
    loaded = yaml.safe_load(text)
    if not isinstance(loaded, dict):
        sys.exit(f"{path} did not parse as an OpenAPI document.")
    return loaded


def walk_properties(spec, schema, seen=None):
    """Yield (name, subschema) for every property, following nesting and $ref.

    `seen` is keyed on object identity, so a schema that refers to itself
    terminates instead of recursing forever.
    """
    if seen is None:
        seen = set()
    schema = resolve(spec, schema)
    if not schema or id(schema) in seen:
        return
    seen.add(id(schema))
    for name, sub in (schema.get("properties") or {}).items():
        resolved = resolve(spec, sub)
        yield name, resolved
        yield from walk_properties(spec, resolved, seen)
    for key in ("items", "additionalProperties"):
        yield from walk_properties(spec, schema.get(key), seen)
    for key in ("allOf", "anyOf", "oneOf"):
        for sub in schema.get(key) or []:
            yield from walk_properties(spec, sub, seen)


def resolve(spec: dict, node):
    """Follow a local $ref one level. Remote refs are left alone."""
    if isinstance(node, dict) and "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/"):
            return {}
        target = spec
        for part in ref[2:].split("/"):
            if not isinstance(target, dict) or part not in target:
                return {}
            target = target[part]
        return target if isinstance(target, dict) else {}
    return node if isinstance(node, dict) else {}


def check(spec: dict) -> list[Finding]:
    findings: list[Finding] = []
    paths = spec.get("paths") or {}
    casing_tally: Counter = Counter()
    casing_examples: dict[str, str] = {}
    path_casing: Counter = Counter()
    path_examples: dict[str, str] = {}
    error_shapes: set[str] = set()
    json_errors: set[str] = set()
    saw_429 = False

    for path, item in paths.items():
        if not isinstance(item, dict):
            continue
        shared_params = item.get("parameters") or []

        for segment in path.strip("/").split("/"):
            if segment.startswith("{"):
                continue
            if not re.fullmatch(r"v\d+(\.\d+)*", segment):
                for style, pattern in CASE_PATTERNS.items():
                    if pattern.match(segment):
                        path_casing[style] += 1
                        path_examples.setdefault(style, segment)
                        break
            # Split on delimiters and on camelCase humps, so `getUsers`,
            # `get-users` and `get_users` are all caught.
            head = re.split(r"[-_.:]|(?<=[a-z])(?=[A-Z])", segment)[0].lower()
            if head in VERB_SEGMENTS and segment.lower() not in ("search",):
                findings.append(Finding("verb-in-path", path,
                                        f"segment `{segment}`"))
                break

        for method, op in item.items():
            if method.lower() not in {"get", "put", "post", "patch", "delete",
                                      "head", "options"} or not isinstance(op, dict):
                continue
            where = f"{method.upper()} {path}"
            params = [resolve(spec, p) for p in list(shared_params) + (op.get("parameters") or [])]
            names = {p.get("name") for p in params if isinstance(p, dict)}
            responses = op.get("responses") or {}
            if "429" in responses:
                saw_429 = True

            if method.lower() == "get":
                ok = resolve(spec, responses.get("200") or responses.get("default") or {})
                returns_array = False
                for media in (ok.get("content") or {}).values():
                    schema = resolve(spec, (media or {}).get("schema") or {})
                    if schema.get("type") == "array":
                        returns_array = True
                    for name, sub in walk_properties(spec, schema):
                        if (sub or {}).get("type") == "array" and name not in ("errors", "details"):
                            returns_array = True
                        if name in TOTAL_FIELDS and (sub or {}).get("type") in ("integer", "number"):
                            findings.append(Finding("total-count", where, f"field `{name}`"))
                if returns_array:
                    offset = names & OFFSET_PARAMS
                    cursor = names & CURSOR_PARAMS
                    if offset and not cursor:
                        findings.append(Finding("pagination-offset", where,
                                                "parameter " + ", ".join(f"`{n}`" for n in sorted(offset))))
                    elif not offset and not cursor:
                        findings.append(Finding("pagination-missing", where))
                    if (offset or cursor) and not names & LIMIT_PARAMS:
                        findings.append(Finding("pagination-no-limit", where))

            if method.lower() == "put":
                body = resolve(spec, op.get("requestBody") or {})
                for media in (body.get("content") or {}).values():
                    schema = resolve(spec, (media or {}).get("schema") or {})
                    props = list(walk_properties(spec, schema))
                    required = schema.get("required") or []
                    if props and len(required) < len(props) / 2:
                        findings.append(Finding("put-for-partial", where,
                                                f"{len(required)} of {len(props)} properties required"))
                    break

            if method.lower() == "delete":
                for code in ("200", "201"):
                    if (resolve(spec, responses.get(code) or {}) or {}).get("content"):
                        findings.append(Finding("delete-returns-body", where,
                                                f"response {code} has a body"))

            for code, response in responses.items():
                if not str(code).startswith("2"):
                    continue
                ok = resolve(spec, response or {})
                for media in (ok.get("content") or {}).values():
                    schema = resolve(spec, (media or {}).get("schema") or {})
                    for name, sub in walk_properties(spec, schema):
                        if name in SUCCESS_FLAGS and (sub or {}).get("type") == "boolean":
                            findings.append(Finding("success-flag", where,
                                                    f"response {code} carries `{name}`"))
                            break

            for code, response in responses.items():
                if not (str(code).startswith(("4", "5")) or code == "default"):
                    continue
                response = resolve(spec, response or {})
                content = response.get("content") or {}
                if not content:
                    findings.append(Finding("error-schema-missing", where,
                                            f"response {code}"))
                    continue
                for media_type, media in content.items():
                    schema_node = (media or {}).get("schema") or {}
                    # Count the shape by $ref where there is one, so a shared
                    # error schema is recognised as shared.
                    error_shapes.add(schema_node.get("$ref")
                                     or json.dumps(schema_node, sort_keys=True)[:400])
                    if media_type == "application/json":
                        json_errors.add(where)
                    schema = resolve(spec, schema_node)
                    fields = {n for n, _ in walk_properties(spec, schema)}
                    if fields and not fields & CODE_FIELDS:
                        findings.append(Finding("error-no-code", where,
                                                f"response {code} has "
                                                + ", ".join(f"`{f}`" for f in sorted(fields)[:4])))

    for schema_name, schema in (((spec.get("components") or {}).get("schemas")) or {}).items():
        for name, sub in walk_properties(spec, schema):
            sub = sub or {}
            for style, pattern in CASE_PATTERNS.items():
                if pattern.match(name):
                    casing_tally[style] += 1
                    casing_examples.setdefault(style, name)
                    break
            if TIME_HINT.search(name):
                fmt, typ = sub.get("format"), sub.get("type")
                if typ in ("integer", "number"):
                    findings.append(Finding("timestamp-format", f"{schema_name}.{name}",
                                            f"type `{typ}` -- epoch seconds, not ISO 8601"))
                elif typ == "string" and fmt not in ("date-time", "date", None):
                    findings.append(Finding("timestamp-format", f"{schema_name}.{name}",
                                            f"format `{fmt}`"))
            if name == "id" or name.endswith("_id") or name.endswith("Id"):
                if sub.get("type") == "integer":
                    findings.append(Finding("integer-id", f"{schema_name}.{name}",
                                            "type `integer`"))
            if MONEY_HINT.search(name) and sub.get("type") == "number":
                findings.append(Finding("float-money", f"{schema_name}.{name}",
                                        f"type `number`, format `{sub.get('format', 'none')}`"))
            if name in PHASE_FIELDS and sub.get("enum"):
                findings.append(Finding("phase-enum", f"{schema_name}.{name}",
                                        f"{len(sub['enum'])} values"))
            extra = sub.get("additionalProperties")
            if isinstance(extra, dict):
                resolved_extra = resolve(spec, extra)
                if resolved_extra.get("type") == "object" or resolved_extra.get("properties"):
                    findings.append(Finding("map-of-objects", f"{schema_name}.{name}",
                                            "additionalProperties is an object"))

    # snake_case and kebab-case overlap on single words, so only flag a genuine
    # split: two styles each holding a real share of the names.
    ranked = [(style, n) for style, n in casing_tally.most_common() if n]
    if len(ranked) > 1:
        total = sum(n for _, n in ranked)
        runner_up = ranked[1]
        if runner_up[1] >= 2 and runner_up[1] / total >= 0.15:
            findings.append(Finding(
                "mixed-casing", "components.schemas",
                " and ".join(f"{n}x {style} (e.g. `{casing_examples[style]}`)"
                             for style, n in ranked[:3])))

    ranked_paths = [(style, n) for style, n in path_casing.most_common() if n]
    if len(ranked_paths) > 1 and ranked_paths[1][1] >= 2:
        findings.append(Finding(
            "path-casing", "paths",
            " and ".join(f"{n}x {style} (e.g. `{path_examples[style]}`)"
                         for style, n in ranked_paths[:3])))

    if len(error_shapes) > 2:
        findings.append(Finding("error-shapes-differ", "error responses",
                                f"{len(error_shapes)} distinct schemas"))

    if json_errors and not any(f.rule == "problem-media-type" for f in findings):
        findings.append(Finding("problem-media-type", "error responses",
                                f"{len(json_errors)} operations"))

    if paths and not saw_429:
        findings.append(Finding("no-429", "whole document"))

    return findings


ICONS = {"error": "\U0001F6D1", "warning": "\u26A0\uFE0F", "info": "\u2139\uFE0F"}


def render_markdown(spec: str, findings: list[Finding], counts: Counter) -> str:
    """A CI step summary: a table, then the manual checks a spec cannot answer."""
    out = [f"### `{spec}`", ""]
    if not findings:
        out += ["Nothing to report against the automated rules. \u2705", ""]
    else:
        out += ["| | Rule | Places | What it means |", "|---|---|---:|---|"]
        by_rule: dict[str, list[Finding]] = {}
        for finding in findings:
            by_rule.setdefault(finding.rule, []).append(finding)
        order = {"error": 0, "warning": 1, "info": 2}
        for rule in sorted(by_rule, key=lambda r: (order[RULES[r][0]], r)):
            level, why, ref = RULES[rule]
            section = ref.split("#")[-1]
            link = f"[{rule}](https://github.com/Dhairya-007/awesome-api-md/blob/main/{ref.split('#')[0]}#{section})"
            out.append(f"| {ICONS[level]} | {link} | {len(by_rule[rule])} | {why} |")
        out.append("")
        out.append("<details><summary>Where</summary>")
        out.append("")
        for rule in sorted(by_rule, key=lambda r: (order[RULES[r][0]], r)):
            out.append(f"**{rule}**")
            out += [f"- `{f.where}`" + (f" — {f.detail}" if f.detail else "")
                    for f in by_rule[rule]]
            out.append("")
        out.append("</details>")
        out.append("")
        out.append("  ".join(f"{ICONS[lvl]} **{n}** {lvl}" for lvl, n in counts.most_common()))
        out.append("")

    out += ["<details><summary>Checks a description cannot answer — review these by hand</summary>",
            ""]
    out += [f"- {item}" for item in MANUAL]
    out += ["", "</details>"]
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check an OpenAPI description against the conventions in UNIVERSAL.md.")
    parser.add_argument("spec", nargs="?", help="path to an OpenAPI JSON or YAML file")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--markdown", action="store_true",
                        help="markdown output, for a CI step summary or a PR comment")
    parser.add_argument("--rules", action="store_true", help="list the rules and exit")
    parser.add_argument("--strict", action="store_true",
                        help="exit non-zero on warnings as well as errors")
    parser.add_argument("--max-per-rule", type=int, default=5, metavar="N",
                        help="show at most N places per rule in text output, "
                             "then a count (default 5; 0 for no limit)")
    args = parser.parse_args()

    if args.rules:
        for rule, (level, why, ref) in sorted(RULES.items(), key=lambda kv: kv[1][0]):
            print(f"{level:8} {rule}\n         {why}\n         see {ref}\n")
        print("Cannot be checked from a description -- review by hand:")
        for item in MANUAL:
            print(f"  - {item}")
        return 0

    if not args.spec:
        parser.error("give a spec file, or --rules")

    findings = check(load(args.spec))
    counts = Counter(f.level for f in findings)

    if args.json:
        print(json.dumps({"spec": args.spec,
                          "summary": dict(counts),
                          "findings": [f.as_dict() for f in findings],
                          "manual_checks": MANUAL}, indent=2))
    elif args.markdown:
        print(render_markdown(args.spec, findings, counts))
    else:
        order = {"error": 0, "warning": 1, "info": 2}
        print(f"\n{args.spec}\n")
        if not findings:
            print("  Nothing to report against the automated rules.\n")
        # Grouped by rule, because one rule broken in forty places is one thing
        # to fix, and listing it forty times buries the other thirty-nine rules.
        by_rule: dict[str, list[Finding]] = {}
        for finding in findings:
            by_rule.setdefault(finding.rule, []).append(finding)
        for rule in sorted(by_rule, key=lambda r: (order[RULES[r][0]], r)):
            group = by_rule[rule]
            level, why, ref = RULES[rule]
            print(f"  [{level}] {rule} -- {len(group)} "
                  f"{'place' if len(group) == 1 else 'places'}")
            print(f"      {why}")
            print(f"      see {ref}")
            shown = group if args.max_per_rule <= 0 else group[:args.max_per_rule]
            for finding in shown:
                detail = f" -- {finding.detail}" if finding.detail else ""
                print(f"        {finding.where}{detail}")
            if len(group) > len(shown):
                print(f"        ... and {len(group) - len(shown)} more "
                      f"(--max-per-rule 0 to see them)")
            print()
        print("  " + ", ".join(f"{n} {level}" for level, n in counts.most_common())
              if counts else "  clean")
        print("\n  Still to check by hand:")
        for item in MANUAL:
            print(f"    - {item}")
        print()

    failing = counts["error"] + (counts["warning"] if args.strict else 0)
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
