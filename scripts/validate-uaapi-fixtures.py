#!/usr/bin/env python3
"""Offline FSA-to-UAAPI fixture runner; refuses mutable or incomplete upstream pins."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
from pathlib import Path

_SHA = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")

def validate_pin(manifest, schema_path):
    errors = []
    upstream = manifest.get("upstream")
    if not isinstance(upstream, dict):
        return ["manifest upstream section is missing"]
    revision = upstream.get("source_revision")
    if not isinstance(revision, str) or not _SHA.fullmatch(revision):
        errors.append("upstream source_revision must be an immutable 40-character commit SHA")
    expected = upstream.get("schema_sha256")
    if not isinstance(expected, str) or not _SHA256.fullmatch(expected):
        errors.append("upstream schema_sha256 must be a 64-character SHA-256 digest")
    if not schema_path.is_file():
        errors.append("pinned upstream schema file is unavailable")
    elif isinstance(expected, str) and _SHA256.fullmatch(expected):
        if hashlib.sha256(schema_path.read_bytes()).hexdigest() != expected:
            errors.append("upstream schema SHA-256 does not match the manifest")
    return errors

def checkout_revision(root):
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()

def load_validator(path, name):
    spec = importlib.util.spec_from_file_location("uaapi_pinned_contract_validator", path)
    if spec is None or spec.loader is None:
        raise ImportError("cannot load pinned UAAPI validator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    validator = getattr(module, name, None)
    if not callable(validator):
        raise AttributeError("canonical UAAPI validator is unavailable")
    return validator

def run(manifest_path, upstream_root, fixture_dir):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    upstream = manifest.get("upstream", {})
    schema = upstream_root / str(upstream.get("schema_path", ""))
    errors = validate_pin(manifest, schema)
    if errors:
        return {"status": "blocked", "valid": False, "errors": errors, "fixtures_checked": 0}
    try:
        actual_revision = checkout_revision(upstream_root)
    except (OSError, subprocess.CalledProcessError) as exc:
        return {"status": "blocked", "valid": False, "errors": [f"cannot verify UAAPI checkout revision: {exc}"], "fixtures_checked": 0}
    if actual_revision != upstream["source_revision"]:
        return {"status": "blocked", "valid": False, "errors": ["UAAPI checkout HEAD does not match pinned source_revision"], "fixtures_checked": 0}
    validator = load_validator(upstream_root / upstream["validator_path"], upstream["validator"])
    index = fixture_dir / "manifest.json"
    if not index.is_file():
        return {"status": "blocked", "valid": False, "errors": ["fixture manifest is missing"], "fixtures_checked": 0}
    entries = json.loads(index.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not entries:
        return {"status": "blocked", "valid": False, "errors": ["fixture manifest must be a non-empty array"], "fixtures_checked": 0}
    results = []
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            results.append({"id": "unknown", "valid": False, "errors": ["malformed fixture entry"]})
            continue
        path = fixture_dir / entry["path"]
        try:
            path.resolve().relative_to(fixture_dir.resolve())
        except ValueError:
            results.append({"id": entry.get("id", "unknown"), "valid": False, "errors": ["fixture path escapes fixture directory"]})
            continue
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != entry.get("sha256"):
            results.append({"id": entry.get("id", "unknown"), "valid": False, "errors": ["fixture missing or digest mismatch"]})
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        actual = validator(payload.get("records"))
        results.append({"id": entry.get("id", "unknown"), "valid": actual.get("valid") is entry.get("expected_valid"), "errors": actual.get("errors", [])})
    failed = [item for item in results if not item["valid"]]
    return {"status": "failed" if failed else "passed", "valid": not failed, "fixtures_checked": len(results), "results": results}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--upstream-root", type=Path, required=True)
    parser.add_argument("--fixture-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args.manifest, args.upstream_root, args.fixture_dir)
    except (OSError, ValueError, json.JSONDecodeError, ImportError, AttributeError) as exc:
        result = {"status": "failed", "valid": False, "errors": [str(exc)], "fixtures_checked": 0}
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result.get("status") == "passed" else 1

if __name__ == "__main__":
    raise SystemExit(main())
