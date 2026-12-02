#!/usr/bin/env python3
"""Fail-closed validator for FSA→BDFS MicroG admission envelopes.

Offline only: no checkout, network, credential access, build, signing, publishing,
namespace promotion, or device activation is performed.
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

SECRET_KEY = re.compile(r"(token|secret|password|authorization_header|private[_-]?key|cookie)", re.I)
SHA = re.compile(r"^[a-fA-F0-9]{40,64}$")

def validate(data: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["request must be a JSON object"]
    required = {"schema_version", "request_id", "correlation_id", "source", "intent",
                "authorization", "target_matrix", "evidence", "execution"}
    missing = sorted(required - data.keys())
    if missing:
        errors.append("missing top-level fields: " + ", ".join(missing))
        return errors
    if data.get("schema_version") != "1.0":
        errors.append("schema_version must be 1.0")
    source = data.get("source")
    if not isinstance(source, dict):
        errors.append("source must be an object")
    else:
        if source.get("provider") not in {"github", "gitlab"}:
            errors.append("source.provider must be github or gitlab")
        if not isinstance(source.get("canonical_repository"), str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", source.get("canonical_repository", "")):
            errors.append("source.canonical_repository must be owner/repository")
        if not isinstance(source.get("immutable_commit"), str) or not SHA.fullmatch(source.get("immutable_commit", "")):
            errors.append("source.immutable_commit must be a full 40-64 character commit SHA")
    intent = data.get("intent")
    if not isinstance(intent, dict):
        errors.append("intent must be an object")
    else:
        if intent.get("capability") != "microg":
            errors.append("intent.capability must be microg")
        if not isinstance(intent.get("release_requested"), bool):
            errors.append("intent.release_requested must be boolean")
        components = intent.get("components")
        if not isinstance(components, list) or not all(isinstance(item, str) and item.strip() for item in components):
            errors.append("intent.components must be an array of non-empty strings")
        elif len(set(components)) != len(components):
            errors.append("intent.components must contain unique values")
        formats = intent.get("output_formats")
        if not isinstance(formats, list) or not formats or not set(formats) <= {"apk", "aab", "deb", "rpm", "oci", "tar", "btrfs-send", "dwarfs"}:
            errors.append("intent.output_formats must be a non-empty array of supported format identifiers")
    auth = data.get("authorization")
    if not isinstance(auth, dict):
        errors.append("authorization must be an object")
    else:
        if auth.get("decision") not in {"approved", "denied", "not_evaluated"}:
            errors.append("authorization.decision is invalid")
        for key in ("policy_version", "actor", "workflow_identity", "evidence_ref"):
            if not isinstance(auth.get(key), str) or not auth[key].strip():
                errors.append(f"authorization.{key} is required")
    targets = data.get("target_matrix")
    if not isinstance(targets, list) or not targets:
        errors.append("target_matrix must be a non-empty array")
    else:
        seen = set()
        for index, target in enumerate(targets):
            if not isinstance(target, dict):
                errors.append(f"target_matrix[{index}] must be an object")
                continue
            for key in ("target_id", "os", "architecture", "runtime_profile"):
                if not isinstance(target.get(key), str) or not target[key].strip():
                    errors.append(f"target_matrix[{index}].{key} is required")
            target_id = target.get("target_id")
            if isinstance(target_id, str) and target_id:
                if target_id in seen:
                    errors.append(f"duplicate target_id: {target_id}")
                seen.add(target_id)
    evidence = data.get("evidence")
    if not isinstance(evidence, dict):
        errors.append("evidence must be an object")
    else:
        for key in ("provenance_ref", "license_ref", "security_review_ref"):
            if not isinstance(evidence.get(key), str) or not evidence[key].strip():
                errors.append(f"evidence.{key} is required")
    execution = data.get("execution")
    expected = {"mode": "dry_run", "checkout": False, "build": False, "sign": False,
                "publish": False, "promote_namespace": False, "activate_device": False}
    if not isinstance(execution, dict):
        errors.append("execution must be an object")
    else:
        for key, value in expected.items():
            if execution.get(key) is not value and execution.get(key) != value:
                errors.append(f"execution.{key} must be {value!r}")
    def scan(value: object, path: str = "$") -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if SECRET_KEY.search(str(key)):
                    errors.append(f"secret-like field is forbidden at {path}.{key}")
                scan(child, f"{path}.{key}")
        elif isinstance(value, list):
            for i, child in enumerate(value):
                scan(child, f"{path}[{i}]")
    scan(data)
    return errors

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.request.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)]}, sort_keys=True))
        return 2
    errors = validate(data)
    print(json.dumps({"valid": not errors, "errors": errors, "mode": "dry_run",
                      "execution_performed": False}, sort_keys=True))
    return 1 if errors else 0

if __name__ == "__main__":
    sys.exit(main())
