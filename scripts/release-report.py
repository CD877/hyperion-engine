#!/usr/bin/env python3
"""Validate sanitized supplied evidence and assess versioned gates; never run providers.

The standard-library validator implements only the keywords used by our owned v1
schema. Unsupported schema keywords fail closed. This is not a general JSON Schema
implementation. Reports assess evidence as of their supplied generated_at_utc.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from datetime import date, datetime
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "docs/releases/report-schema.json"
KEYWORDS = {
    "$schema",
    "$id",
    "$defs",
    "$ref",
    "title",
    "description",
    "type",
    "enum",
    "properties",
    "required",
    "additionalProperties",
    "items",
    "minLength",
    "minimum",
    "pattern",
    "format",
}
DERIVED = {
    "private_release_ready",
    "public_release_ready",
    "acted_on_count",
    "unexpected_acted_on_count",
    "title_group_coverage",
    "validation_errors",
    "gates",
}
PRIVATE_VALUE = re.compile(
    r"(?<![0-9a-f])[0-9]{17,20}(?![0-9a-f])|sk-(?:proj-|ant-)?[A-Za-z0-9_-]{16,}"
)


def utc(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z", value
    ):
        raise ValueError("UTC RFC3339 timestamp with Z required")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _check_schema(node):
    if set(node) - KEYWORDS:
        raise ValueError("unsupported v1 schema keyword")
    if "type" in node:
        types = node["type"] if isinstance(node["type"], list) else [node["type"]]
        if not set(types) <= {
            "object",
            "array",
            "string",
            "integer",
            "boolean",
            "null",
        }:
            raise ValueError("unsupported v1 schema type")
    if node.get("format") not in (None, "date", "date-time"):
        raise ValueError("unsupported v1 schema format")
    if "$ref" in node and node["$ref"] != "#/$defs/proof":
        raise ValueError("unsupported v1 schema reference")
    for child in (
        *node.get("properties", {}).values(),
        *node.get("$defs", {}).values(),
    ):
        _check_schema(child)
    if "items" in node:
        _check_schema(node["items"])


def validate_report(report):
    """Validate owned schema; diagnostics contain schema paths, never input values."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    _check_schema(schema)
    errors = []
    kinds = {
        "object": dict,
        "array": list,
        "string": str,
        "integer": int,
        "boolean": bool,
        "null": type(None),
    }

    def visit(value, node, path):
        if "$ref" in node:
            node = schema["$defs"]["proof"]
        expected = node.get("type")
        types = expected if isinstance(expected, list) else [expected]
        if expected and not any(type(value) is kinds[kind] for kind in types):
            errors.append(f"{path}: invalid type")
            return
        if "enum" in node and value not in node["enum"]:
            errors.append(f"{path}: invalid enum")
        if isinstance(value, dict):
            properties = node.get("properties", {})
            for key in node.get("required", []):
                if key not in value:
                    errors.append(f"{path}.{key}: required")
            if node.get("additionalProperties") is False and set(value) - set(
                properties
            ):
                errors.append(f"{path}: unrecognized field")
            for key in properties.keys() & value.keys():
                visit(value[key], properties[key], f"{path}.{key}")
        elif isinstance(value, list):
            for index, item in enumerate(value):
                visit(item, node["items"], f"{path}[{index}]")
        elif isinstance(value, str):
            if len(value.strip()) < node.get("minLength", 0):
                errors.append(f"{path}: empty value")
            if "pattern" in node and not re.fullmatch(node["pattern"], value):
                errors.append(f"{path}: invalid pattern")
            if PRIVATE_VALUE.search(value):
                errors.append(f"{path}: possible private identifier or credential")
            try:
                if node.get("format") == "date-time":
                    utc(value)
                elif node.get("format") == "date":
                    if date.fromisoformat(value).isoformat() != value:
                        raise ValueError("invalid date")
            except ValueError:
                errors.append(f"{path}: invalid {node['format']}")
        elif type(value) in (int, float):
            # Python integers are finite at arbitrary precision; float conversion can overflow.
            if (type(value) is float and not math.isfinite(value)) or value < node.get(
                "minimum", -math.inf
            ):
                errors.append(f"{path}: invalid number")

    visit(report, schema, "report")
    return sorted(set(errors))


def evaluate_release(report: dict) -> dict:
    """Evaluate supplied evidence without mutation, I/O to services, or inferred passes."""
    errors = validate_report(report)
    empty = {
        "status": "not_assessed",
        "evidence": [],
        "reasons": ["invalid_or_missing_evidence"],
    }
    gates = {
        key: copy.deepcopy(empty)
        for key in (
            "M2_private_technical",
            "M3_personal_efficacy",
            "M4_friend_transfer",
            "public",
        )
    }
    result = {
        "private_release_ready": False,
        "public_release_ready": False,
        "acted_on_count": 0,
        "unexpected_acted_on_count": 0,
        "title_group_coverage": {"annotated": 0, "eligible": 0},
        "validation_errors": errors,
        "gates": gates,
    }
    if errors:
        return result
    revision = report["revision"]
    generated = utc(report["generated_at_utc"])

    def assess(entries, conditions=()):
        reasons, evidence = [], []
        failed = False
        for name, item in entries:
            evidence.extend(item["evidence"])
            if item["status"] == "failed":
                failed = True
                reasons.append(f"{name}:failed")
            elif (
                item["status"] != "passed"
                or not item["evidence"]
                or not item["source_revision"]
                or item["applies_to_revision"] != revision
            ):
                reasons.append(f"{name}:not_assessed_or_inapplicable")
        for name, passed in conditions:
            if not passed:
                reasons.append(name)
        return {
            "status": "failed" if failed else "not_assessed" if reasons else "passed",
            "evidence": sorted(set(evidence)),
            "reasons": sorted(set(reasons)),
        }

    entries = [
        ("runtime", report["environment"]["runtime_evidence"]),
        ("steam", report["steam_operator_proof"]),
        ("restore", report["backup_restore"]),
    ]
    for group in (
        "test_totals",
        "evaluation_artifact",
        "private_network_checks",
        "security_claims",
    ):
        entries.extend(
            (f"{group}.{key}", value) for key, value in report[group].items()
        )
    steam = report["steam_operator_proof"]
    data = report["data_as_of"]
    conditions = [
        ("dirty_source", report["dirty"] is False),
        (
            "runtime_revision_mismatch",
            report["environment"]["runtime_revision"] == revision,
        ),
        (
            "blocking_failure",
            not any(failure["blocking"] for failure in report["known_failures"]),
        ),
        ("missing_versions", all(report["versions"].values())),
        (
            "steam_not_genuine_or_incomplete",
            steam["provider"] == "steam"
            and all(value is True for value in steam["steps"].values()),
        ),
        ("steam_origin_mismatch", steam["origin"] == report["environment"]["origin"]),
        (
            "steam_time_unassessed",
            steam["performed_at_utc"] is not None
            and utc(steam["performed_at_utc"]) <= generated,
        ),
        (
            "data_stale_or_undisclosed",
            data["freshness"] == "current"
            and bool(data["evidence"])
            and data["observed_at_utc"] is not None
            and data["valid_until_utc"] is not None
            and utc(data["observed_at_utc"])
            <= generated
            < utc(data["valid_until_utc"]),
        ),
    ]
    for name, suite in report["test_totals"].items():
        conditions.append(
            (
                f"{name}_tests_incomplete",
                suite["passed"] > 0
                and suite["failed"] == suite["errors"] == suite["skipped"] == 0,
            )
        )
    technical = assess(entries, conditions)
    # Counters are observed failures, not merely absent evidence.
    if any(
        suite["failed"] or suite["errors"] for suite in report["test_totals"].values()
    ):
        technical["status"] = "failed"
    if any(failure["blocking"] for failure in report["known_failures"]):
        technical["status"] = "failed"
    gates["M2_private_technical"] = technical
    for gate, key in (
        ("M3_personal_efficacy", "personal_efficacy"),
        ("M4_friend_transfer", "friend_transfer"),
    ):
        gates[gate] = assess([(key, report["studies"][key])])

    eligible = []
    for outcome in report["product_outcomes"]:
        if (
            outcome["kind"] in ("started", "bought")
            and outcome.get("user_reported") is True
            and all(
                outcome.get(key)
                for key in ("app_id", "run_id", "impression_id", "date", "evidence")
            )
            and "useful" in outcome
            and "new_to_user" in outcome
            and date.fromisoformat(outcome["date"]) <= generated.date()
        ):
            eligible.append(outcome)
    acted_ids = {item["app_id"] for item in eligible}

    def awareness_keys(item):
        keys = (("app", item["app_id"]),)
        return (
            keys + (("title_group", item["title_group"]),)
            if item.get("title_group")
            else keys
        )

    def has_awareness(item):
        return (
            item.get("user_reported") is True
            and item.get("visible_exposure") is True
            and all(
                item.get(key)
                for key in (
                    "app_id",
                    "run_id",
                    "impression_id",
                    "evidence",
                    "shown_at_utc",
                    "awareness_at_utc",
                )
            )
            and utc(item["shown_at_utc"]) <= utc(item["awareness_at_utc"]) <= generated
        )

    # Awareness does not require a later attributed action. An introduction or
    # known testimony can fence a later exposure even when no action followed it.
    history = [item for item in report["product_outcomes"] if has_awareness(item)]
    first_awareness, first_known = {}, {}
    for item in history:
        awareness = utc(item["awareness_at_utc"])
        for key in awareness_keys(item):
            first_awareness[key] = min(first_awareness.get(key, awareness), awareness)
            if item.get("new_to_user") is False:
                first_known[key] = min(first_known.get(key, awareness), awareness)

    def prospective_action(item):
        return (
            has_awareness(item)
            and item.get("action_at_utc") is not None
            and utc(item["awareness_at_utc"]) < utc(item["action_at_utc"]) <= generated
            and utc(item["action_at_utc"]).date() == date.fromisoformat(item["date"])
        )

    chronology_complete = all(prospective_action(item) for item in eligible)
    unexpected = [
        item
        for item in eligible
        if prospective_action(item)
        and item["new_to_user"] is True
        and item["useful"] is True
        and all(
            first_awareness[key] == utc(item["awareness_at_utc"])
            and (
                key not in first_known
                or first_known[key] > utc(item["awareness_at_utc"])
            )
            for key in awareness_keys(item)
        )
    ]
    annotated = {item["app_id"] for item in eligible if item.get("title_group")}
    groups_by_app = {}
    for item in eligible:
        groups_by_app.setdefault(item["app_id"], set()).add(item.get("title_group"))
    complete_groups = all(
        len(groups) == 1 and None not in groups for groups in groups_by_app.values()
    )
    discovery_count = (
        len({item["title_group"] for item in unexpected})
        if complete_groups and chronology_complete
        else None
    )
    result.update(
        {
            "acted_on_count": len(acted_ids),
            "unexpected_acted_on_count": discovery_count,
            "title_group_coverage": {
                "annotated": len(annotated),
                "eligible": len(acted_ids),
            },
        }
    )
    later = list(report["public_checks"].items())
    gates["public"] = assess(
        later,
        [
            (key, gates[key]["status"] == "passed")
            for key in (
                "M2_private_technical",
                "M3_personal_efficacy",
                "M4_friend_transfer",
            )
        ]
        + [
            (
                "three_attributable_unexpected_acted_titles",
                discovery_count is not None and discovery_count >= 3,
            )
        ],
    )
    if any(
        gates[key]["status"] == "failed"
        for key in (
            "M2_private_technical",
            "M3_personal_efficacy",
            "M4_friend_transfer",
        )
    ):
        gates["public"]["status"] = "failed"
    result["private_release_ready"] = technical["status"] == "passed"
    result["public_release_ready"] = gates["public"]["status"] == "passed"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        report = json.loads(args.input.read_text(encoding="utf-8"))
        evaluated = evaluate_release(report)
        if evaluated["validation_errors"]:
            print(
                "Release evidence rejected: "
                + "; ".join(evaluated["validation_errors"]),
                file=sys.stderr,
            )
            return 2
        output = {key: value for key, value in report.items() if key not in DERIVED}
        output.update(evaluated)
        if validate_report(output):
            raise ValueError("evaluated report failed schema validation")
        # Exclusive creation preserves prior evidence, including failures.
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(
                json.dumps(output, indent=2, sort_keys=True, allow_nan=False) + "\n"
            )
    except (OSError, ValueError, TypeError, KeyError):
        print(
            "Release evidence rejected; check input/schema/output path (values withheld).",
            file=sys.stderr,
        )
        return 2
    print(
        f"M2={evaluated['gates']['M2_private_technical']['status']}; "
        f"public={evaluated['gates']['public']['status']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
