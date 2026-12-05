#!/usr/bin/env python3
"""Read-only provenance, origin-chain, echo-loop, comparison and reconciliation report.

Consumes a captured JSON snapshot. Performs no network access, credential lookup,
repository writes, provider mutation, or automatic conflict resolution.
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fsa-api" / "uaa"))
from lib.content_digest import verify_digest_record

DIGEST = re.compile(r"^(sha256:)?[a-fA-F0-9]{64}$")


def validate(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["input must be a JSON object"]
    if data.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    observations = data.get("observations")
    if not isinstance(observations, list) or not observations:
        errors.append("observations must be a non-empty array")
        return errors
    for i, item in enumerate(observations):
        prefix = f"observations[{i}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix} must be an object")
            continue
        for key in ("object_id", "provider_id", "canonical_id", "origin_id"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                errors.append(f"{prefix}.{key} must be a non-empty string")
        digest = item.get("digest")
        if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            errors.append(f"{prefix}.digest must be a SHA-256 hex digest")
        if "digest_record" in item:
            record = item["digest_record"]
            normalized_digest = digest.lower().removeprefix("sha256:") if isinstance(digest, str) else ""
            if (
                not isinstance(record, dict)
                or record.get("subject") != item.get("canonical_id")
                or not verify_digest_record(
                    record, normalized_digest, scope=record.get("scope"),
                    subject=item.get("canonical_id"), canonicalization=record.get("canonicalization"),
                )
            ):
                errors.append(f"{prefix}.digest_record must be a valid typed SHA-256 record matching digest")
        for key in ("parent_origin_ids",):
            if key in item and (not isinstance(item[key], list) or
                                not all(isinstance(x, str) and x for x in item[key])):
                errors.append(f"{prefix}.{key} must be an array of non-empty strings")
        for key in ("operation_id", "idempotency_key"):
            if key in item and (not isinstance(item[key], str) or not item[key].strip()):
                errors.append(f"{prefix}.{key} must be a non-empty string when supplied")
    authorities = data.get("authorities", [])
    if not isinstance(authorities, list):
        errors.append("authorities must be an array")
    else:
        for i, item in enumerate(authorities):
            if not isinstance(item, dict) or not all(
                isinstance(item.get(k), str) and item[k].strip()
                for k in ("canonical_id", "provider_id")
            ):
                errors.append(f"authorities[{i}] requires canonical_id and provider_id")
    return errors


def analyze(data: dict[str, Any]) -> dict[str, Any]:
    observations = data["observations"]
    by_canonical: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_origin: dict[str, list[str]] = defaultdict(list)
    by_operation: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_idempotency: dict[str, list[dict[str, Any]]] = defaultdict(list)
    graph: dict[str, set[str]] = defaultdict(set)
    provenance = []
    for item in observations:
        by_canonical[item["canonical_id"]].append(item)
        by_origin[item["origin_id"]].append(item["provider_id"])
        for parent in item.get("parent_origin_ids", []):
            graph[item["origin_id"]].add(parent)
        if item.get("operation_id"):
            by_operation[item["operation_id"]].append(item)
        if item.get("idempotency_key"):
            by_idempotency[item["idempotency_key"]].append(item)
        provenance.append({
            "object_id": item["object_id"], "canonical_id": item["canonical_id"],
            "provider_id": item["provider_id"], "origin_id": item["origin_id"],
            "digest": item["digest"],
            "digest_record": item.get("digest_record"),
            "digest_metadata_state": "typed" if "digest_record" in item else "legacy_untyped_sha256",
            "parent_origin_ids": sorted(item.get("parent_origin_ids", [])),
            "operation_id": item.get("operation_id"),
        })

    cycles: list[list[str]] = []
    visiting: list[str] = []
    visited: set[str] = set()
    def visit(node: str) -> None:
        if node in visiting:
            cycle = visiting[visiting.index(node):] + [node]
            if cycle not in cycles:
                cycles.append(cycle)
            return
        if node in visited:
            return
        visiting.append(node)
        for parent in sorted(graph.get(node, set())):
            visit(parent)
        visiting.pop()
        visited.add(node)
    for node in sorted(graph):
        visit(node)

    echo_findings = []
    for label, groups in (("operation_id", by_operation), ("idempotency_key", by_idempotency)):
        for key, items in sorted(groups.items()):
            providers = sorted({x["provider_id"] for x in items})
            if len(items) > 1 and len(providers) > 1:
                echo_findings.append({"kind": label, "value": key, "providers": providers,
                                      "observation_count": len(items)})
    comparisons = []
    conflicts = []
    authority = {x["canonical_id"]: x["provider_id"] for x in data.get("authorities", [])}
    for canonical_id, items in sorted(by_canonical.items()):
        digests = sorted({x["digest"].lower().removeprefix("sha256:") for x in items})
        providers = sorted({x["provider_id"] for x in items})
        comparisons.append({"canonical_id": canonical_id, "providers": providers,
                             "digests": digests, "identical": len(digests) == 1})
        if len(digests) > 1:
            conflicts.append({
                "canonical_id": canonical_id, "providers": providers, "digests": digests,
                "authoritative_provider": authority.get(canonical_id),
                "status": "needs_review",
                "reason": "provider observations disagree; no automatic winner is selected",
            })
    return {
        "schema_version": "1.0", "run_id": data.get("run_id"),
        "status": "findings" if cycles or echo_findings or conflicts else "clean",
        "execution_enabled": False, "network_accessed": False,
        "provenance": sorted(provenance, key=lambda x: (x["canonical_id"], x["provider_id"], x["object_id"])),
        "origin_chain": {"cycles": cycles, "cycle_count": len(cycles)},
        "echo_loop": {"findings": echo_findings, "finding_count": len(echo_findings)},
        "comparisons": comparisons,
        "reconciliation": {"conflicts": conflicts, "conflict_count": len(conflicts),
                           "automatic_resolution": False},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Captured integrity snapshot JSON")
    parser.add_argument("--output", help="Optional report output path")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"vendor-integrity: cannot read input: {exc}", file=sys.stderr)
        return 2
    errors = validate(data)
    if errors:
        print(f"vendor-integrity: rejected ({len(errors)} validation error(s))", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    rendered = json.dumps(analyze(data), indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
