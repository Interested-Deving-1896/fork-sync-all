#!/usr/bin/env python3
"""Validate and deterministically export provider-neutral FSA requirements.

Offline contract only. This module never reads provider credentials, calls a
forge, changes issues, authorizes operations, or executes workflows.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
STATUSES = {"proposed", "accepted", "deferred", "blocked", "superseded", "verified", "failed", "unverifiable"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._:-]{1,127}$")
TRACE_FIELDS = ("design_refs", "contract_refs", "implementation_refs", "test_refs", "evidence_refs")

class RequirementsError(ValueError):
    """Raised when a requirements document violates the contract."""

def _need(ok: bool, message: str) -> None:
    if not ok:
        raise RequirementsError(message)

def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def validate_requirements(document: Any) -> dict[str, Any]:
    """Validate structure, references and evidence without inferring satisfaction."""
    _need(isinstance(document, dict), "document must be an object")
    _need(document.get("schema_version") == SCHEMA_VERSION, "unsupported schema_version")
    _need(isinstance(document.get("source"), dict), "source provenance must be an object")
    source = document["source"]
    for field in ("kind", "reference", "revision"):
        _need(isinstance(source.get(field), str) and source[field].strip(), f"source.{field} is required")
    items = document.get("requirements")
    _need(isinstance(items, list), "requirements must be an array")
    seen: set[str] = set()
    index: dict[str, dict[str, Any]] = {}
    for pos, item in enumerate(items):
        _need(isinstance(item, dict), f"requirements[{pos}] must be an object")
        rid = item.get("id")
        _need(isinstance(rid, str) and ID_RE.fullmatch(rid), f"requirements[{pos}].id is invalid")
        _need(rid not in seen, f"duplicate requirement id: {rid}")
        seen.add(rid); index[rid] = item
        for field in ("statement", "kind", "priority", "owner", "status"):
            _need(isinstance(item.get(field), str) and item[field].strip(), f"{rid}.{field} is required")
        _need(item["status"] in STATUSES, f"{rid}: unsupported status")
        _need(isinstance(item.get("acceptance_criteria"), list), f"{rid}.acceptance_criteria must be an array")
        criteria = item["acceptance_criteria"]
        _need(all(isinstance(x, str) and x.strip() for x in criteria), f"{rid}: acceptance criteria must be non-empty strings")
        _need(bool(criteria) or item["status"] in {"proposed", "deferred", "blocked", "unverifiable"},
              f"{rid}: accepted/verified requirements need acceptance criteria")
        for field in ("dependencies", "conflicts"):
            refs = item.get(field, [])
            _need(isinstance(refs, list) and all(isinstance(x, str) for x in refs), f"{rid}.{field} must be string array")
            _need(len(refs) == len(set(refs)), f"{rid}.{field} contains duplicates")
            _need(rid not in refs, f"{rid}.{field} cannot reference itself")
        for field in TRACE_FIELDS:
            refs = item.get(field, [])
            _need(isinstance(refs, list) and all(isinstance(x, str) and x.strip() for x in refs),
                  f"{rid}.{field} must be a string array")
        evidence = item.get("verification", {})
        _need(isinstance(evidence, dict), f"{rid}.verification must be an object")
        method = evidence.get("method")
        _need(method is None or isinstance(method, str), f"{rid}.verification.method must be a string")
        refs = evidence.get("evidence_refs", [])
        _need(isinstance(refs, list) and all(isinstance(x, str) and x.strip() for x in refs),
              f"{rid}.verification.evidence_refs must be a string array")
        if item["status"] == "verified":
            _need(bool(method) and bool(refs), f"{rid}: verified status requires method and evidence_refs")
    for rid, item in index.items():
        for field in ("dependencies", "conflicts"):
            for ref in item.get(field, []):
                _need(ref in index, f"{rid}: {field} references unknown requirement {ref}")
    visiting: set[str] = set()
    visited: set[str] = set()
    def visit(rid: str) -> None:
        _need(rid not in visiting, f"dependency cycle includes {rid}")
        if rid in visited:
            return
        visiting.add(rid)
        for dependency in sorted(index[rid].get("dependencies", [])):
            visit(dependency)
        visiting.remove(rid)
        visited.add(rid)
    for rid in sorted(index):
        visit(rid)
    for rid, item in index.items():
        for conflict in item.get("conflicts", []):
            _need(rid in index[conflict].get("conflicts", []),
                  f"{rid}: conflict declaration with {conflict} must be reciprocal")
    return {"schema_version": SCHEMA_VERSION, "source": source, "requirements": items}

def export_requirements(document: Any) -> dict[str, Any]:
    """Return a stable export with a digest over validated source data."""
    validated = validate_requirements(document)
    body = {"schema_version": SCHEMA_VERSION, "export_type": "fsa-requirements",
            "source": validated["source"],
            "requirements": sorted(validated["requirements"], key=lambda x: x["id"]),
            "execution": {"mode": "offline-validation", "authorized": False,
                          "issue_mutations": False, "provider_writes": False,
                          "workflow_dispatch": False, "publication": False,
                          "deployment": False, "mirror_propagation": False}}
    digest = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
    return {**body, "content_digest": f"sha256:{digest}"}

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = export_requirements(json.loads(args.input.read_text(encoding="utf-8")))
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output: args.output.write_text(rendered, encoding="utf-8")
        else: sys.stdout.write(rendered)
    except (OSError, json.JSONDecodeError, RequirementsError) as exc:
        print(f"requirements-engine: {exc}", file=sys.stderr); return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
