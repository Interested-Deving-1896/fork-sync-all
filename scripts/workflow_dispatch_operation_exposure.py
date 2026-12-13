#!/usr/bin/env python3
"""Read-only catalog and immutable preview contract for FSA workflow operations.

This module reads checked-out workflow definitions only. It has no provider
transport, credential access, network client, or dispatch implementation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any
from datetime import datetime

import yaml


SCHEMA_VERSION = "1.0"
PROVIDER = "github-actions"


class ExposureError(ValueError):
    """Raised when a catalog or plan-preview request is invalid."""


def _workflow_trigger_map(document: dict[str, Any]) -> dict[str, Any]:
    # PyYAML's YAML 1.1 resolver may parse the unquoted key \`on\` as True.
    value = document.get("on", document.get(True, {}))
    return value if isinstance(value, dict) else {}


def _input_declarations(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, dict):
        raise ExposureError("workflow_dispatch.inputs must be an object")
    result = []
    for name, definition in sorted(raw.items()):
        if not isinstance(name, str) or not name:
            raise ExposureError("workflow input names must be non-empty strings")
        definition = definition or {}
        if not isinstance(definition, dict):
            raise ExposureError(f"input {name!r} declaration must be an object")
        input_type = definition.get("type", "string")
        if input_type not in {"string", "choice", "boolean", "number", "environment"}:
            raise ExposureError(f"input {name!r} has unsupported type {input_type!r}")
        item: dict[str, Any] = {
            "name": name,
            "type": input_type,
            "required": bool(definition.get("required", False)),
            "description": str(definition.get("description", "")),
        }
        if "default" in definition:
            item["default"] = definition["default"]
        if input_type == "choice":
            options = definition.get("options", [])
            if not isinstance(options, list) or not options or not all(isinstance(v, str) for v in options):
                raise ExposureError(f"choice input {name!r} must declare a non-empty string options list")
            item["options"] = options
        result.append(item)
    return result


def catalog_workflows(repository_root: str | Path, repository: str) -> dict[str, Any]:
    """Return a deterministic, source-derived catalog; never queries a provider."""
    root = Path(repository_root).resolve()
    workflows_dir = root / ".github" / "workflows"
    if not workflows_dir.is_dir():
        raise ExposureError(f"workflow directory not found: {workflows_dir}")
    if not isinstance(repository, str) or repository.count("/") < 1 or repository.strip() != repository:
        raise ExposureError("repository must be a canonical owner/repository coordinate")

    entries = []
    for path in sorted((*workflows_dir.glob("*.yml"), *workflows_dir.glob("*.yaml"))):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise ExposureError(f"cannot safely read workflow {path.name}: {exc}") from exc
        if not isinstance(document, dict):
            continue
        triggers = _workflow_trigger_map(document)
        dispatch = triggers.get("workflow_dispatch")
        dispatch_declared = "workflow_dispatch" in triggers
        inputs = _input_declarations(dispatch.get("inputs", {}) if isinstance(dispatch, dict) else {})
        entries.append({
            "provider": PROVIDER,
            "repository": repository,
            "workflow": path.name,
            "name": str(document.get("name") or path.name),
            "description": str(document.get("description") or ""),
            "source_path": f".github/workflows/{path.name}",
            "triggers": sorted(str(key) for key in triggers),
            "dispatch": {
                "available_from_source": dispatch_declared,
                "trigger": "workflow_dispatch" if dispatch_declared else None,
                "inputs": inputs if dispatch_declared else [],
            },
            "provider_capability": {
                "provider": PROVIDER,
                "source_declared": dispatch_declared,
                "runtime_verified": False,
                "credentialed_access_verified": False,
            },
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "read_only_catalog",
        "repository": repository,
        "provider": PROVIDER,
        "count": len(entries),
        "items": entries,
    }


def _coerce_input(value: Any, declaration: dict[str, Any]) -> Any:
    input_type = declaration["type"]
    name = declaration["name"]
    if input_type in {"string", "environment"}:
        if not isinstance(value, str):
            raise ExposureError(f"input {name!r} must be a string")
        return value
    if input_type == "choice":
        if not isinstance(value, str) or value not in declaration["options"]:
            raise ExposureError(f"input {name!r} must be one of the declared choices")
        return value
    if input_type == "boolean":
        if not isinstance(value, bool):
            raise ExposureError(f"input {name!r} must be a boolean")
        return value
    if input_type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ExposureError(f"input {name!r} must be a number")
        if isinstance(value, float) and not math.isfinite(value):
            raise ExposureError(f"input {name!r} must be finite")
        return value
    raise ExposureError(f"unsupported input type for {name!r}")


def validate_declared_inputs(
    declarations: list[dict[str, Any]], supplied: dict[str, Any]
) -> dict[str, Any]:
    if not isinstance(supplied, dict):
        raise ExposureError("inputs must be a JSON object")
    by_name = {item["name"]: item for item in declarations}
    if not all(isinstance(key, str) for key in supplied):
        raise ExposureError("workflow input names must be strings")
    unknown = sorted(set(supplied) - set(by_name))
    if unknown:
        raise ExposureError(f"undeclared workflow inputs: {', '.join(unknown)}")
    normalized: dict[str, Any] = {}
    for name, declaration in by_name.items():
        if name in supplied:
            normalized[name] = _coerce_input(supplied[name], declaration)
        elif "default" in declaration:
            normalized[name] = _coerce_input(declaration["default"], declaration)
        elif declaration["required"]:
            raise ExposureError(f"required workflow input missing: {name}")
    return normalized


def build_plan_preview(
    catalog_entry: dict[str, Any],
    *,
    ref: str,
    inputs: dict[str, Any],
    requesting_principal: str,
    credential_class_reference: str,
    mutation_class: str,
    expected_preconditions: list[dict[str, Any]],
    idempotency_identity: str,
    expires_at: str,
    operation_id: str,
) -> dict[str, Any]:
    """Build a deterministic, non-authorizing preview bound to exact request data."""
    dispatch = catalog_entry.get("dispatch", {})
    if not dispatch.get("available_from_source"):
        raise ExposureError("workflow does not declare workflow_dispatch")
    if not isinstance(ref, str) or not ref or ref.strip() != ref or any(c.isspace() for c in ref):
        raise ExposureError("ref must be a non-empty, trimmed ref without whitespace")
    for label, value in (
        ("requesting_principal", requesting_principal),
        ("credential_class_reference", credential_class_reference),
        ("idempotency_identity", idempotency_identity),
        ("operation_id", operation_id),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ExposureError(f"{label} is required")
    if mutation_class != "workflow_dispatch":
        raise ExposureError("mutation_class must be workflow_dispatch")
    if not isinstance(expected_preconditions, list) or not all(isinstance(x, dict) for x in expected_preconditions):
        raise ExposureError("expected_preconditions must be a list of objects")
    try:
        expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise ExposureError("expires_at must be an ISO-8601 timestamp") from exc
    if expiry.tzinfo is None:
        raise ExposureError("expires_at must include a timezone")

    normalized_inputs = validate_declared_inputs(dispatch.get("inputs", []), inputs)
    target = {
        "provider": catalog_entry["provider"],
        "repository": catalog_entry["repository"],
        "workflow": catalog_entry["workflow"],
        "ref": ref,
    }
    bound = {
        "schema_version": SCHEMA_VERSION,
        "operation_id": operation_id,
        "target": target,
        "normalized_inputs": normalized_inputs,
        "requesting_principal": requesting_principal,
        "credential_class_reference": credential_class_reference,
        "mutation_class": mutation_class,
        "expected_preconditions": expected_preconditions,
        "idempotency_identity": idempotency_identity,
        "expires_at": expires_at,
    }
    preview = {
        **bound,
        "inputs_sha256": hashlib.sha256(
            json.dumps(normalized_inputs, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest(),
        "mode": "dry_run_preview_only",
        "execution_authorized": False,
        "authorization": {
            "authority": "FSA-1011",
            "decision": "not_requested",
            "fresh_plan_digest_bound_decision_required": True,
            "final_writer_revalidation_required": True,
        },
    }
    canonical = json.dumps(preview, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    preview["plan_sha256"] = hashlib.sha256(canonical.encode()).hexdigest()
    return preview


def verify_plan_preview(preview: dict[str, Any]) -> bool:
    """Detect any change to a preview, including attempts to mark it authorized."""
    if not isinstance(preview, dict) or preview.get("mode") != "dry_run_preview_only":
        return False
    if preview.get("execution_authorized") is not False:
        return False
    authorization = preview.get("authorization", {})
    if authorization != {
        "authority": "FSA-1011",
        "decision": "not_requested",
        "fresh_plan_digest_bound_decision_required": True,
        "final_writer_revalidation_required": True,
    }:
        return False
    digest = preview.get("plan_sha256")
    if not isinstance(digest, str):
        return False
    unsigned = dict(preview)
    unsigned.pop("plan_sha256", None)
    canonical = json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest() == digest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--repository", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(catalog_workflows(args.root, args.repository), indent=2, sort_keys=True))
    except ExposureError as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
