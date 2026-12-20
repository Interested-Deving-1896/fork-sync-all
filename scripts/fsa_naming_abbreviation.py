#!/usr/bin/env python3
"""Offline, read-only alias resolution and glossary projection for the FSA manifest."""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

VALIDATOR_PATH = Path(__file__).with_name("validate-domain-engine-manifest.py")
SPEC = importlib.util.spec_from_file_location("domain_engine_manifest", VALIDATOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load canonical domain-engine manifest validator")
VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)


def normalize_name(value: str) -> str:
    """Case-fold and collapse whitespace without rewriting the stored display spelling."""
    return " ".join(value.split()).casefold()


def _alias_records(entry: dict[str, Any]) -> list[dict[str, Any]]:
    records = list(entry.get("aliases", []))
    for binding in entry.get("workflow_bindings", []):
        if isinstance(binding, dict):
            for alias in binding.get("aliases", []):
                records.append({
                    **alias,
                    "entity_type": "workflow",
                    "entity_ref": binding.get("workflow_file"),
                })
    return records


def validate_input(data: Any) -> list[str]:
    return VALIDATOR.validate_manifest(data)


def build_glossary(data: dict[str, Any]) -> dict[str, Any]:
    errors = validate_input(data)
    if errors:
        raise ValueError("; ".join(errors))
    records: list[dict[str, Any]] = []
    for entry in data["entries"]:
        aliases = []
        for alias in _alias_records(entry):
            aliases.append({
                "value": alias["value"],
                "status": alias["status"],
                "provenance": alias["provenance"],
                "replaced_by": alias.get("replaced_by"),
                "deprecated_at": alias.get("deprecated_at"),
                "entity_type": alias.get("entity_type", entry["kind"]),
                "entity_ref": alias.get("entity_ref", entry["id"]),
            })
        aliases.sort(key=lambda item: (normalize_name(item["value"]), item["status"]))
        records.append({
            "id": entry["id"],
            "kind": entry["kind"],
            "owner": entry["owner"],
            "lifecycle": entry["lifecycle"],
            "aliases": aliases,
        })
    records.sort(key=lambda item: (item["id"], item["kind"]))
    return {"schema_version": 1, "source": "canonical-domain-engine-manifest", "entries": records}


def resolve_name(data: dict[str, Any], query: str) -> dict[str, Any]:
    errors = validate_input(data)
    if errors:
        raise ValueError("; ".join(errors))
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty name")
    for entry in data["entries"]:
        if query == entry["id"]:
            return {
                "status": "canonical",
                "canonical_id": entry["id"],
                "kind": entry["kind"],
                "owner": entry["owner"],
                "matched_name": entry["id"],
            }

    wanted = normalize_name(query)
    proposed: list[dict[str, Any]] = []
    for entry in data["entries"]:
        for alias in _alias_records(entry):
            if normalize_name(alias["value"]) != wanted:
                continue
            record = {
                "canonical_id": entry["id"],
                "kind": alias.get("entity_type", entry["kind"]),
                "owner": entry["owner"],
                "matched_name": alias["value"],
                "provenance": alias["provenance"],
                "entity_ref": alias.get("entity_ref", entry["id"]),
            }
            if alias["status"] == "proposed":
                proposed.append(record)
            elif alias["status"] == "deprecated":
                return {
                    "status": "deprecated_alias",
                    **record,
                    "warning": "This historical alias still resolves to its original canonical owner; do not reassign it.",
                    "replaced_by": alias.get("replaced_by"),
                }
            else:
                return {"status": "active_alias", **record}
    if proposed:
        return {
            "status": "proposed_not_resolvable",
            "matches": sorted(proposed, key=lambda item: (item["canonical_id"], item["matched_name"])),
            "warning": "Proposed aliases are not active names and cannot be used as canonical references.",
        }
    return {"status": "not_found", "query": query}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="caller-supplied canonical manifest snapshot")
    parser.add_argument("--resolve", metavar="NAME", help="resolve one canonical ID or alias")
    parser.add_argument("--glossary", action="store_true", help="emit the deterministic searchable glossary")
    args = parser.parse_args(argv)
    if bool(args.resolve) == bool(args.glossary):
        parser.error("choose exactly one of --resolve NAME or --glossary")
    try:
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
        result = resolve_name(data, args.resolve) if args.resolve else build_glossary(data)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"fsa-naming-abbreviation: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("status") != "not_found" else 1


if __name__ == "__main__":
    raise SystemExit(main())
