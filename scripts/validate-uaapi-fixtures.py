#!/usr/bin/env python3
"""Offline FSA-to-UAAPI fixture runner; refuses mutable, incomplete or escaping pins."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
from pathlib import Path
from typing import Any

_SHA = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def resolve_within(root: Path, relative: Any) -> Path | None:
    """Resolve a declared path while rejecting absolute paths and symlink escapes."""
    if not isinstance(relative, str) or not relative:
        return None
    candidate = Path(relative)
    if candidate.is_absolute():
        return None
    resolved_root = root.resolve()
    resolved = (resolved_root / candidate).resolve()
    try:
        resolved.relative_to(resolved_root)
    except ValueError:
        return None
    return resolved


def valid_expected_outcome(value: Any) -> bool:
    return type(value) is bool


def validate_pin(manifest: dict[str, Any], schema_path: Path) -> list[str]:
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


def checkout_revision(root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def load_validator(path: Path, name: str):
    spec = importlib.util.spec_from_file_location("uaapi_pinned_contract_validator", path)
    if spec is None or spec.loader is None:
        raise ImportError("cannot load pinned UAAPI validator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    validator = getattr(module, name, None)
    if not callable(validator):
        raise AttributeError("canonical UAAPI validator is unavailable")
    return validator


def run(manifest_path: Path, upstream_root: Path, fixture_dir: Path) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    upstream = manifest.get("upstream")
    if not isinstance(upstream, dict):
        return {"status": "blocked", "valid": False, "errors": ["manifest upstream section is missing"], "fixtures_checked": 0}

    schema = resolve_within(upstream_root, upstream.get("schema_path"))
    validator_path = resolve_within(upstream_root, upstream.get("validator_path"))
    if schema is None or validator_path is None:
        return {"status": "blocked", "valid": False, "errors": ["upstream schema and validator paths must remain inside the pinned checkout"], "fixtures_checked": 0}

    errors = validate_pin(manifest, schema)
    if errors:
        return {"status": "blocked", "valid": False, "errors": errors, "fixtures_checked": 0}
    try:
        schema_document = json.loads(schema.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "blocked", "valid": False, "errors": ["pinned upstream schema is not valid JSON"], "fixtures_checked": 0}
    if not isinstance(schema_document, dict) or schema_document.get("$id") != upstream.get("contract_id"):
        return {"status": "blocked", "valid": False, "errors": ["pinned schema identity does not match manifest contract_id"], "fixtures_checked": 0}
    if not validator_path.is_file():
        return {"status": "blocked", "valid": False, "errors": ["pinned upstream validator file is unavailable"], "fixtures_checked": 0}

    try:
        actual_revision = checkout_revision(upstream_root)
    except (OSError, subprocess.CalledProcessError):
        return {"status": "blocked", "valid": False, "errors": ["cannot verify UAAPI checkout revision"], "fixtures_checked": 0}
    if actual_revision != upstream["source_revision"]:
        return {"status": "blocked", "valid": False, "errors": ["UAAPI checkout HEAD does not match pinned source_revision"], "fixtures_checked": 0}

    validator = load_validator(validator_path, upstream.get("validator"))
    fixture_root = fixture_dir.resolve()
    index = fixture_root / "manifest.json"
    if not index.is_file():
        return {"status": "blocked", "valid": False, "errors": ["fixture manifest is missing"], "fixtures_checked": 0}
    entries = json.loads(index.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not entries:
        return {"status": "blocked", "valid": False, "errors": ["fixture manifest must be a non-empty array"], "fixtures_checked": 0}

    results = []
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            results.append({"id": "unknown", "valid": False, "errors": ["malformed fixture entry"]})
            continue
        fixture_id, relative = entry.get("id"), entry.get("path")
        expected = entry.get("expected_valid")
        digest = entry.get("sha256")
        if not isinstance(fixture_id, str) or not fixture_id or fixture_id in seen_ids:
            results.append({"id": "unknown", "valid": False, "errors": ["fixture id is missing or duplicated"]})
            continue
        seen_ids.add(fixture_id)
        path = resolve_within(fixture_root, relative)
        if path is None or relative in seen_paths:
            results.append({"id": fixture_id, "valid": False, "errors": ["fixture path is invalid, duplicated or escapes fixture directory"]})
            continue
        seen_paths.add(relative)
        if not valid_expected_outcome(expected) or not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            results.append({"id": fixture_id, "valid": False, "errors": ["fixture expected_valid or SHA-256 metadata is invalid"]})
            continue
        try:
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                results.append({"id": fixture_id, "valid": False, "errors": ["fixture missing or digest mismatch"]})
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
                results.append({"id": fixture_id, "valid": False, "errors": ["fixture payload must contain a records array"]})
                continue
            actual = validator(payload["records"])
            actual_valid = actual.get("valid") if isinstance(actual, dict) else None
            if type(actual_valid) is not bool:
                results.append({"id": fixture_id, "valid": False, "errors": ["canonical validator returned no boolean valid result"]})
                continue
            results.append({
                "id": fixture_id,
                "valid": actual_valid is expected,
                "errors": actual.get("errors", []),
            })
        except (OSError, ValueError, TypeError):
            results.append({"id": fixture_id, "valid": False, "errors": ["fixture could not be read or validated"]})

    failed = [item for item in results if not item["valid"]]
    return {
        "status": "failed" if failed else "passed",
        "valid": not failed,
        "fixtures_checked": len(results),
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--upstream-root", type=Path, required=True)
    parser.add_argument("--fixture-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args.manifest, args.upstream_root, args.fixture_dir)
    except (OSError, ValueError, ImportError, AttributeError, subprocess.SubprocessError):
        result = {"status": "failed", "valid": False, "errors": ["fixture validation could not complete"], "fixtures_checked": 0}
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result.get("status") == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
