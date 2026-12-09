#!/usr/bin/env python3
"""Offline, version-pinned discovery from an official Appwrite OpenAPI document.

This tool reads a local specification file only. It never downloads specs,
contacts an Appwrite instance, resolves credentials, or executes operations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping

_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
_SAFE_CANDIDATE_METHODS = {"get", "head"}
_VERSION = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")


class SpecError(ValueError):
    """The supplied specification is malformed or not the requested version."""


def _platforms(operation: Mapping[str, Any]) -> list[str]:
    """Return declared Appwrite platforms; reject malformed metadata, never guess."""
    if "x-appwrite" not in operation:
        return []
    extension = operation["x-appwrite"]
    if not isinstance(extension, Mapping):
        raise SpecError("operation x-appwrite extension must be an object")
    if "platforms" not in extension:
        raise SpecError("operation x-appwrite.platforms must be an array")
    platforms = extension["platforms"]
    if not isinstance(platforms, list) or any(
        not isinstance(item, str) or not item.strip() for item in platforms
    ):
        raise SpecError("operation x-appwrite.platforms must contain non-empty strings")
    return platforms


def discover_spec(spec: Mapping[str, Any], *, expected_version: str, spec_sha256: str) -> dict[str, Any]:
    """Summarize server-platform operations without asserting runtime availability."""
    if not isinstance(spec, Mapping):
        raise SpecError("OpenAPI document must be a JSON object")
    openapi = spec.get("openapi")
    if not isinstance(openapi, str) or not openapi.startswith(("3.0.", "3.1.")):
        raise SpecError("only OpenAPI 3.0.x and 3.1.x documents are supported")
    info = spec.get("info")
    if not isinstance(info, Mapping):
        raise SpecError("OpenAPI info object is required")
    version = info.get("version")
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise SpecError("spec info.version must be a full semantic version")
    if version != expected_version:
        raise SpecError("spec info.version does not match --expected-version")
    if not re.fullmatch(r"[0-9a-f]{64}", spec_sha256):
        raise SpecError("spec_sha256 must be a lowercase SHA-256 digest")
    paths = spec.get("paths")
    if not isinstance(paths, Mapping):
        raise SpecError("OpenAPI paths object is required")

    services: dict[str, dict[str, Any]] = {}
    operation_count = 0
    safe_candidates = 0
    for path, path_item in sorted(paths.items()):
        if not isinstance(path, str) or not isinstance(path_item, Mapping):
            continue
        for method, operation in sorted(path_item.items()):
            method = str(method).lower()
            if method not in _METHODS or not isinstance(operation, Mapping):
                continue
            if "server" not in _platforms(operation):
                continue
            tags = operation.get("tags", [])
            if not isinstance(tags, list) or any(not isinstance(tag, str) or not tag.strip() for tag in tags):
                tags = []
            # Keep the vendor's exact tag; do not infer a broader service taxonomy.
            service = tags[0].strip() if tags else "untagged"
            bucket = services.setdefault(service, {"operation_count": 0, "operations": []})
            is_candidate = method in _SAFE_CANDIDATE_METHODS
            operation_count += 1
            safe_candidates += int(is_candidate)
            bucket["operation_count"] += 1
            bucket["operations"].append({
                "operation_id": operation.get("operationId") if isinstance(operation.get("operationId"), str) else None,
                "method": method.upper(),
                "path": path,
                "read_only_method_candidate": is_candidate,
                "execution_status": "not_executable",
            })

    return {
        "schema_version": "1.0",
        "provider": "appwrite",
        "discovery": "official_openapi_spec",
        "spec_source": "https://github.com/appwrite/specs",
        "spec_version": version,
        "openapi_version": openapi,
        "spec_sha256": spec_sha256,
        "platform": "server",
        "operation_count": operation_count,
        "read_only_method_candidates": safe_candidates,
        "services": services,
        "runtime_capability_state": "unknown",
        "network_accessed": False,
        "credentials_loaded": False,
        "operations_executed": False,
        "mutations_performed": False,
        "limitations": [
            "inventory describes the pinned specification, not a live instance",
            "server-platform declaration does not prove deployment or plan availability",
            "GET/HEAD are method candidates only and are not authorization to execute",
            "runtime version compatibility and required scopes must be checked separately",
            "Realtime, MCP and non-REST surfaces may not be represented as REST operations",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="local official Appwrite OpenAPI JSON file")
    parser.add_argument("--expected-version", required=True, help="exact info.version expected in the file")
    parser.add_argument("--output", type=Path, help="write discovery report JSON")
    args = parser.parse_args(argv)
    try:
        raw = args.spec.read_bytes()
        spec = json.loads(raw.decode("utf-8"))
        report = discover_spec(
            spec,
            expected_version=args.expected_version,
            spec_sha256=hashlib.sha256(raw).hexdigest(),
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, SpecError) as exc:
        print(f"appwrite-openapi-discovery: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
