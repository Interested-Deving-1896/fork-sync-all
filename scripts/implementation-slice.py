#!/usr/bin/env python3
"""Validate proposed FSA implementation slices and emit a deterministic plan.

This tool is deliberately plan-only: it performs no network access, repository
writes, workflow dispatch, scheduling, or execution. It validates a proposed
decomposition supplied by a caller; it does not invent semantic work items.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema" / "implementation-slice.schema.json"
SECRET_KEYS = {"token", "password", "secret", "private_key", "access_token", "api_key"}


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _secret_errors(value: Any, path: str = "$") -> list[str]:
    errors: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in SECRET_KEYS:
                errors.append(f"{path}.{key}: raw credentials are forbidden")
            errors.extend(_secret_errors(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            errors.extend(_secret_errors(child, f"{path}[{i}]"))
    return errors


def validate_input(data: Any) -> list[str]:
    if not isinstance(data, dict):
        return ["input root must be a JSON object"]
    errors = _secret_errors(data)
    allowed_root = {"schema_version", "objective", "slices", "extensions"}
    for field in sorted(set(data) - allowed_root):
        errors.append(f"$.{field}: unknown field")
    if data.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    objective = data.get("objective")
    if not isinstance(objective, dict):
        errors.append("objective must be an object")
        objective = {}
    allowed_objective = {"id", "statement", "source_ref", "constraints", "source_revision", "extensions"}
    for field in sorted(set(objective) - allowed_objective):
        errors.append(f"objective.{field}: unknown field")
    for field in ("id", "statement", "source_ref"):
        if not _text(objective.get(field)):
            errors.append(f"objective.{field} must be a non-empty string")
    if not isinstance(objective.get("constraints"), list) or not all(_text(x) for x in objective.get("constraints", [])):
        errors.append("objective.constraints must be an array of non-empty strings")
    revision = objective.get("source_revision")
    if revision is not None and (not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision)):
        errors.append("objective.source_revision must be a full immutable 40- or 64-character lowercase hex revision")

    slices = data.get("slices")
    if not isinstance(slices, list) or not slices:
        errors.append("slices must be a non-empty array")
        return errors

    keys: list[str] = []
    for i, item in enumerate(slices):
        prefix = f"slices[{i}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix} must be an object")
            continue
        allowed_slice = {"key", "title", "scope", "non_goals", "owner", "depends_on", "outputs", "acceptance", "tests", "evidence", "side_effect", "extensions"}
        for field in sorted(set(item) - allowed_slice):
            errors.append(f"{prefix}.{field}: unknown field")
        key = item.get("key")
        if not _text(key) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,63}", key or ""):
            errors.append(f"{prefix}.key must be a stable lowercase key (2-64 characters)")
        else:
            keys.append(key)
        for field in ("title",):
            if not _text(item.get(field)):
                errors.append(f"{prefix}.{field} must be a non-empty string")
        for field in ("scope", "outputs", "acceptance", "tests", "evidence"):
            value = item.get(field)
            if not isinstance(value, list) or not value or not all(_text(x) for x in value):
                errors.append(f"{prefix}.{field} must be a non-empty array of non-empty strings")
        if not isinstance(item.get("non_goals"), list) or not all(_text(x) for x in item.get("non_goals", [])):
            errors.append(f"{prefix}.non_goals must be an array of strings")
        owner = item.get("owner")
        if not isinstance(owner, dict) or not _text(owner.get("domain")) or not _text(owner.get("repository")):
            errors.append(f"{prefix}.owner requires non-empty domain and repository")
        elif set(owner) - {"domain", "repository", "extensions"}:
            errors.append(f"{prefix}.owner contains unknown fields")
        deps = item.get("depends_on")
        if not isinstance(deps, list) or not all(_text(x) for x in deps):
            errors.append(f"{prefix}.depends_on must be an array of slice keys")
        elif len(deps) != len(set(deps)):
            errors.append(f"{prefix}.depends_on entries must be unique")
        side_effect = item.get("side_effect", "read_only")
        if side_effect not in {"read_only", "local_write", "provider_write", "protected_mutation"}:
            errors.append(f"{prefix}.side_effect is invalid")

    if len(keys) != len(set(keys)):
        errors.append("slice keys must be unique")
    known = set(keys)
    for i, item in enumerate(slices):
        if not isinstance(item, dict) or not isinstance(item.get("depends_on"), list):
            continue
        for dep in item["depends_on"]:
            if dep not in known:
                errors.append(f"slices[{i}] depends on unknown slice '{dep}'")
            if dep == item.get("key"):
                errors.append(f"slices[{i}] cannot depend on itself")

    if keys and len(keys) == len(set(keys)):
        graph = {item["key"]: item.get("depends_on", []) for item in slices if isinstance(item, dict) and item.get("key") in known}
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(node: str) -> None:
            if node in visiting:
                errors.append(f"dependency cycle detected at '{node}'")
                return
            if node in visited:
                return
            visiting.add(node)
            for dep in graph.get(node, []):
                if dep in graph:
                    visit(dep)
            visiting.remove(node)
            visited.add(node)

        for key in graph:
            visit(key)
    return errors


def _stable_id(objective_id: str, key: str) -> str:
    digest = hashlib.sha256(f"{objective_id}:{key}".encode("utf-8")).hexdigest()[:16]
    return f"slice-{digest}"


def build_plan(data: dict[str, Any]) -> dict[str, Any]:
    objective = data["objective"]
    items = []
    for item in sorted(data["slices"], key=lambda x: x["key"]):
        items.append({
            "id": _stable_id(objective["id"], item["key"]),
            "key": item["key"],
            "title": item["title"],
            "scope": item["scope"],
            "non_goals": item["non_goals"],
            "owner": item["owner"],
            "depends_on": sorted(item["depends_on"]),
            "outputs": item["outputs"],
            "acceptance": item["acceptance"],
            "tests": item["tests"],
            "evidence": item["evidence"],
            "side_effect": item.get("side_effect", "read_only"),
            "extensions": item.get("extensions", {}),
            "lifecycle": "proposed",
            "contract_validated": True
        })
    canonical = json.dumps(items, sort_keys=True, separators=(",", ":"))
    return {
        "schema_version": "1.0",
        "objective": {
            "id": objective["id"],
            "statement": objective["statement"],
            "source_ref": objective["source_ref"],
            "source_revision": objective.get("source_revision"),
            "constraints": objective["constraints"],
            "extensions": objective.get("extensions", {})
        },
        "extensions": data.get("extensions", {}),
        "mode": "plan_only",
        "execution_enabled": False,
        "scheduler_enabled": False,
        "dispatch_enabled": False,
        "status": "proposed",
        "slice_count": len(items),
        "slice_set_digest": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "slices": items,
        "handoff": {
            "sequence_owner": "FSA-1324",
            "dependency_graph_owner": "FSA-1029",
            "note": "This plan proposes slices only; it does not sequence, schedule, authorize, dispatch, or execute them."
        }
    }


def evaluate_fixture(plan: dict[str, Any], fixture: Any) -> dict[str, Any]:
    """Evaluate explicitly synthetic handoff/evidence fixtures; never claim live proof."""
    if not isinstance(fixture, dict):
        raise ValueError("fixture must be a JSON object")
    if fixture.get("mode") != "fixture_only":
        raise ValueError("fixture mode must be fixture_only")
    if not plan["objective"].get("source_revision"):
        raise ValueError("fixture verification requires an immutable objective source_revision")
    if fixture.get("plan_digest") != plan["slice_set_digest"]:
        raise ValueError("fixture plan_digest does not match the exact plan")
    by_key = {item["key"]: item for item in plan["slices"]}
    sequence = fixture.get("sequence")
    if not isinstance(sequence, dict) or sequence.get("owner") != "FSA-1324":
        raise ValueError("sequence fixture must identify FSA-1324 as owner")
    ordered = sequence.get("ordered_slice_keys")
    if not isinstance(ordered, list) or len(ordered) != len(by_key) or set(ordered) != set(by_key):
        raise ValueError("sequence fixture must order every slice exactly once")
    positions = {key: index for index, key in enumerate(ordered)}
    for key, item in by_key.items():
        for dependency in item["depends_on"]:
            if positions[dependency] >= positions[key]:
                raise ValueError(f"sequence violates dependency order: {dependency} before {key}")
    graph = fixture.get("dependency_graph")
    if not isinstance(graph, dict) or graph.get("owner") != "FSA-1029":
        raise ValueError("dependency fixture must identify FSA-1029 as owner")
    expected_edges = sorted(
        [{"slice_key": key, "depends_on": item["depends_on"]} for key, item in by_key.items()],
        key=lambda edge: edge["slice_key"]
    )
    actual_edges = graph.get("edges")
    if not isinstance(actual_edges, list) or sorted(actual_edges, key=lambda edge: edge.get("slice_key", "")) != expected_edges:
        raise ValueError("dependency fixture does not match the proposed slice dependencies")
    records = fixture.get("evidence")
    if not isinstance(records, list):
        raise ValueError("evidence must be an array")
    expected = {(item["key"], criterion) for item in plan["slices"] for criterion in item["acceptance"]}
    observed: dict[tuple[str, str], dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("each evidence record must be an object")
        key, criterion = record.get("slice_key"), record.get("criterion")
        pair = (key, criterion)
        if pair not in expected or pair in observed:
            raise ValueError("evidence contains an unknown or duplicate acceptance criterion")
        if record.get("source_revision") != plan["objective"].get("source_revision"):
            raise ValueError(f"evidence for {key} is not bound to the objective source revision")
        if not _text(record.get("source_ref")) or not _text(record.get("verifier")):
            raise ValueError("evidence requires source_ref and verifier")
        if record.get("result") not in {"passed", "failed"}:
            raise ValueError("evidence result must be passed or failed")
        observed[pair] = record
    missing = sorted([{"slice_key": key, "criterion": criterion} for key, criterion in expected - set(observed)], key=lambda item: (item["slice_key"], item["criterion"]))
    failed = sorted([{"slice_key": key, "criterion": criterion} for (key, criterion), record in observed.items() if record["result"] == "failed"], key=lambda x: (x["slice_key"], x["criterion"]))
    status = "fixture_verified" if not missing and not failed else ("fixture_disproven" if failed else "fixture_inconclusive")
    return {
        "report_version": "1.0",
        "mode": "fixture_only",
        "status": status,
        "plan_digest": plan["slice_set_digest"],
        "sequence_owner": "FSA-1324",
        "dependency_graph_owner": "FSA-1029",
        "evidence_count": len(observed),
        "missing_criteria": missing,
        "failed_criteria": failed,
        "limitations": [
            "Sequence, dependency graph, and evidence are synthetic fixtures, not authoritative upstream records.",
            "fixture_verified is not a live implementation, integration, activation, or operational verification claim."
        ]
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Path to an Implementation Slice input JSON file")
    parser.add_argument("--output", help="Optional output path; defaults to stdout")
    parser.add_argument("--fixture-evidence", help="Optional synthetic handoff/evidence fixture JSON; emits a fixture-only verification report")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"implementation-slice: cannot read input: {exc}", file=sys.stderr)
        return 2
    errors = validate_input(data)
    if errors:
        print(f"implementation-slice: rejected ({len(errors)} validation error(s))", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    plan = build_plan(data)
    if args.fixture_evidence:
        try:
            fixture = json.loads(Path(args.fixture_evidence).read_text(encoding="utf-8"))
            rendered_data = evaluate_fixture(plan, fixture)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"implementation-slice: fixture rejected: {exc}", file=sys.stderr)
            return 1
    else:
        rendered_data = plan
    rendered = json.dumps(rendered_data, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
