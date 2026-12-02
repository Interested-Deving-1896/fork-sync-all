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


RESPONSE_STATUSES = {"supported", "partial", "adapter-required", "unsupported", "blocked"}
RESPONSE_FIELDS = {"schema_version", "request_id", "correlation_id", "overall_status", "targets", "execution"}
RESPONSE_TARGET_FIELDS = {"target_id", "status", "limitations", "evidence_refs", "plan_ref", "build_ref", "verification_ref", "artifact_ref"}
RESPONSE_EXECUTION = {
    "mode": "dry_run", "checkout_performed": False, "build_performed": False,
    "sign_performed": False, "publish_performed": False,
    "namespace_promotion_performed": False, "device_activation_performed": False,
}

def validate_response(data: object, request: object | None = None) -> list[str]:
    """Validate a BDFS response and, when supplied, bind it to its exact request.

    This is an offline contract check, not proof that evidence references are genuine.
    """
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["response must be a JSON object"]
    unknown = set(data) - RESPONSE_FIELDS
    missing = RESPONSE_FIELDS - set(data)
    if unknown:
        errors.append("unknown response fields: " + ", ".join(sorted(unknown)))
    if missing:
        errors.append("missing response fields: " + ", ".join(sorted(missing)))
    if data.get("schema_version") != "1.0":
        errors.append("response.schema_version must be 1.0")
    for key in ("request_id", "correlation_id"):
        value = data.get(key)
        if not isinstance(value, str) or not 8 <= len(value) <= 128:
            errors.append(f"response.{key} must be a string of 8-128 characters")
    if data.get("overall_status") not in RESPONSE_STATUSES:
        errors.append("response.overall_status is invalid")
    targets = data.get("targets")
    target_ids: list[str] = []
    target_statuses: list[str] = []
    if not isinstance(targets, list) or not targets:
        errors.append("response.targets must be a non-empty array")
    else:
        for index, target in enumerate(targets):
            prefix = f"response.targets[{index}]"
            if not isinstance(target, dict):
                errors.append(f"{prefix} must be an object")
                continue
            unknown_target = set(target) - RESPONSE_TARGET_FIELDS
            if unknown_target:
                errors.append(f"{prefix} has unknown fields: " + ", ".join(sorted(unknown_target)))
            for key in ("target_id", "status", "limitations", "evidence_refs"):
                if key not in target:
                    errors.append(f"{prefix}.{key} is required")
            target_id = target.get("target_id")
            if not isinstance(target_id, str) or not target_id.strip():
                errors.append(f"{prefix}.target_id must be a non-empty string")
            else:
                target_ids.append(target_id)
            status = target.get("status")
            if status not in RESPONSE_STATUSES:
                errors.append(f"{prefix}.status is invalid")
            else:
                target_statuses.append(status)
            limitations = target.get("limitations")
            if not isinstance(limitations, list) or not all(isinstance(item, str) for item in limitations):
                errors.append(f"{prefix}.limitations must be an array of strings")
            evidence_refs = target.get("evidence_refs")
            if not isinstance(evidence_refs, list) or not evidence_refs or not all(isinstance(item, str) and item.strip() for item in evidence_refs):
                errors.append(f"{prefix}.evidence_refs must be a non-empty array of non-empty strings")
            elif len(set(evidence_refs)) != len(evidence_refs):
                errors.append(f"{prefix}.evidence_refs must be unique")
            for key in ("plan_ref", "build_ref", "verification_ref", "artifact_ref"):
                if key in target and (not isinstance(target[key], str) or not target[key].strip()):
                    errors.append(f"{prefix}.{key} must be a non-empty string when present")
            # A dry-run response cannot claim outputs produced by a build it explicitly says did not run.
            if target.get("build_ref") or target.get("artifact_ref"):
                errors.append(f"{prefix} cannot claim build_ref or artifact_ref in a dry-run response")
        if len(target_ids) != len(set(target_ids)):
            errors.append("response.targets contains duplicate target_id values")
    execution = data.get("execution")
    if not isinstance(execution, dict):
        errors.append("response.execution must be an object")
    else:
        unknown_execution = set(execution) - set(RESPONSE_EXECUTION)
        if unknown_execution:
            errors.append("response.execution has unknown fields: " + ", ".join(sorted(unknown_execution)))
        for key, expected in RESPONSE_EXECUTION.items():
            if execution.get(key) is not expected and execution.get(key) != expected:
                errors.append(f"response.execution.{key} must be {expected!r}")
    # Overall status must not overstate the least-qualified target.
    if target_statuses and data.get("overall_status") in RESPONSE_STATUSES:
        if data["overall_status"] == "supported" and any(s != "supported" for s in target_statuses):
            errors.append("response.overall_status cannot be supported when any target is not supported")
        if data["overall_status"] == "blocked" and any(s != "blocked" for s in target_statuses):
            errors.append("response.overall_status blocked requires every target to be blocked")
    if request is not None:
        if not isinstance(request, dict):
            errors.append("request context must be a JSON object")
        else:
            for key in ("request_id", "correlation_id"):
                if data.get(key) != request.get(key):
                    errors.append(f"response.{key} does not match request")
            expected_ids = []
            request_targets = request.get("target_matrix")
            if isinstance(request_targets, list):
                expected_ids = [t.get("target_id") for t in request_targets if isinstance(t, dict) and isinstance(t.get("target_id"), str)]
            if set(target_ids) != set(expected_ids) or len(target_ids) != len(expected_ids):
                errors.append("response target_id set must exactly match request target_matrix")
    def scan(value: object, path: str = "$") -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if SECRET_KEY.search(str(key)):
                    errors.append(f"secret-like field is forbidden at {path}.{key}")
                scan(child, f"{path}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                scan(child, f"{path}[{index}]")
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
