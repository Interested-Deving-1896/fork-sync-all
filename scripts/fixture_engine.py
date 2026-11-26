#!/usr/bin/env python3
"""Deterministic, offline fixture catalog and generator for FSA tests."""
from __future__ import annotations
import argparse
import hashlib
import json
import random
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._:-]{1,127}$")
FORBIDDEN_KEYS = {"token", "access_token", "refresh_token", "password", "secret",
                  "authorization", "private_key", "client_secret", "signed_url"}

class FixtureError(ValueError):
    """Raised when a fixture manifest is malformed or unsafe."""

def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical(value)).hexdigest()

def _need(ok: bool, message: str) -> None:
    if not ok: raise FixtureError(message)

def _reject_sensitive_keys(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            _need(isinstance(key, str), f"{path}: object keys must be strings")
            _need(key.lower() not in FORBIDDEN_KEYS, f"{path}.{key}: credential-like fields are forbidden")
            _reject_sensitive_keys(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value): _reject_sensitive_keys(child, f"{path}[{index}]")

def validate_manifest(document: Any) -> dict[str, Any]:
    _need(isinstance(document, dict), "manifest must be an object")
    _need(document.get("schema_version") == SCHEMA_VERSION, "unsupported schema_version")
    _need(isinstance(document.get("generator_version"), str) and document["generator_version"].strip(),
          "generator_version is required")
    fixtures = document.get("fixtures")
    _need(isinstance(fixtures, list), "fixtures must be an array")
    index: dict[str, dict[str, Any]] = {}
    for pos, fixture in enumerate(fixtures):
        _need(isinstance(fixture, dict), f"fixtures[{pos}] must be an object")
        fid = fixture.get("id")
        _need(isinstance(fid, str) and ID_RE.fullmatch(fid), f"fixtures[{pos}].id is invalid")
        _need(fid not in index, f"duplicate fixture id: {fid}")
        _need(isinstance(fixture.get("kind"), str) and fixture["kind"].strip(), f"{fid}.kind is required")
        _need(fixture.get("synthetic") is True, f"{fid}: fixture must be explicitly synthetic")
        _need(isinstance(fixture.get("provenance"), dict), f"{fid}.provenance must be an object")
        provenance = fixture["provenance"]
        for field in ("source", "revision"):
            _need(isinstance(provenance.get(field), str) and provenance[field].strip(),
                  f"{fid}.provenance.{field} is required")
        deps = fixture.get("dependencies", [])
        _need(isinstance(deps, list) and all(isinstance(x, str) for x in deps),
              f"{fid}.dependencies must be a string array")
        _need(len(deps) == len(set(deps)) and fid not in deps, f"{fid}: invalid dependency list")
        payload = fixture.get("payload")
        _need(isinstance(payload, (dict, list, str, int, float, bool)) or payload is None,
              f"{fid}.payload must be JSON data")
        _reject_sensitive_keys(payload, f"fixtures[{pos}].payload")
        index[fid] = fixture
    for fid, fixture in index.items():
        for dep in fixture.get("dependencies", []):
            _need(dep in index, f"{fid}: unknown dependency {dep}")
    visiting: set[str] = set(); visited: set[str] = set()
    def visit(fid: str) -> None:
        _need(fid not in visiting, f"fixture dependency cycle includes {fid}")
        if fid in visited: return
        visiting.add(fid)
        for dep in sorted(index[fid].get("dependencies", [])): visit(dep)
        visiting.remove(fid); visited.add(fid)
    for fid in sorted(index): visit(fid)
    return document

def select_fixtures(document: Any, requested: list[str]) -> dict[str, Any]:
    doc = validate_manifest(document)
    _need(isinstance(requested, list) and requested and all(isinstance(x, str) for x in requested),
          "requested fixture IDs must be a non-empty string array")
    index = {x["id"]: x for x in doc["fixtures"]}
    selected: set[str] = set()
    def include(fid: str) -> None:
        _need(fid in index, f"unknown fixture: {fid}")
        if fid in selected: return
        selected.add(fid)
        for dep in index[fid].get("dependencies", []): include(dep)
    for fid in requested: include(fid)
    records = []
    for fid in sorted(selected):
        item = index[fid]
        records.append({**item, "content_digest": digest(item["payload"])})
    body = {"schema_version": SCHEMA_VERSION, "generator_version": doc["generator_version"],
            "selection": sorted(requested), "fixtures": records,
            "execution": {"mode": "offline-fixture-data", "provider_writes": False,
                          "credentials_available": False, "workflow_dispatch": False,
                          "publication": False, "deployment": False, "mirror_propagation": False}}
    body["catalog_digest"] = digest(body)
    return body

def generate_variant(fixture: dict[str, Any], seed: int) -> dict[str, Any]:
    """Produce reproducible synthetic metadata; never generates provider credentials."""
    _need(isinstance(fixture, dict) and fixture.get("synthetic") is True, "only synthetic fixtures may be varied")
    _need(isinstance(seed, int) and not isinstance(seed, bool), "seed must be an integer")
    rng = random.Random(seed)
    result = json.loads(json.dumps(fixture, sort_keys=True))
    result["variation"] = {"seed": seed, "sample": rng.randrange(0, 2**31)}
    result["variant_digest"] = digest(result)
    return result

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--select", required=True, help="comma-separated fixture IDs")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        doc = json.loads(args.manifest.read_text(encoding="utf-8"))
        result = select_fixtures(doc, [x.strip() for x in args.select.split(",") if x.strip()])
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output: args.output.write_text(rendered, encoding="utf-8")
        else: sys.stdout.write(rendered)
    except (OSError, json.JSONDecodeError, FixtureError) as exc:
        print(f"fixture-engine: {exc}", file=sys.stderr); return 2
    return 0

if __name__ == "__main__": raise SystemExit(main())
