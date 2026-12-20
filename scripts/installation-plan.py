#!/usr/bin/env python3
"""Build a deterministic, offline-only installation plan. Never installs anything."""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

INSTALLATION_CLASSES = {"git_release_artifact", "package", "kernel", "os_postinstall", "remote_desktop", "boot_transition", "image_deployment"}
SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")

def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())

def _reject_unknown(value: dict[str, Any], allowed: set[str], path: str, errors: list[str]) -> None:
    extra = set(value) - allowed
    if extra:
        errors.append(f"{path} has unknown properties: " + ", ".join(sorted(extra)))

def _safe_repository_url(value: Any) -> bool:
    if not _nonempty(value): return False
    parsed = urlsplit(value)
    return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None and parsed.password is None and not parsed.query and not parsed.fragment and len(parsed.path.strip("/").split("/")) >= 2

def validate_request(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict): return ["request root must be a JSON object"]
    required = {"schema_version", "operation_id", "source", "target", "adapter", "authorization"}
    errors.extend(f"missing required field '{key}'" for key in sorted(required - data.keys()))
    if data.get("schema_version") != 1: errors.append("schema_version must be integer 1")
    if not _nonempty(data.get("operation_id")) or len(data.get("operation_id", "")) > 128: errors.append("operation_id must be a non-empty string of at most 128 characters")
    source = data.get("source")
    if not isinstance(source, dict): errors.append("source must be an object")
    else:
        _reject_unknown(source, {"repository", "revision", "artifact_sha256", "license_id"}, "source", errors)
        if not _safe_repository_url(source.get("repository")): errors.append("source.repository must be an HTTPS repository URL without credentials, query, or fragment")
        if not isinstance(source.get("revision"), str) or not SHA_RE.fullmatch(source["revision"]): errors.append("source.revision must be a full 40- or 64-character lowercase commit SHA")
        if not isinstance(source.get("artifact_sha256"), str) or not DIGEST_RE.fullmatch(source["artifact_sha256"]): errors.append("source.artifact_sha256 must be a 64-character lowercase SHA-256 digest")
        if not _nonempty(source.get("license_id")): errors.append("source.license_id must be a non-empty license identifier")
    target = data.get("target")
    if not isinstance(target, dict): errors.append("target must be an object")
    else:
        _reject_unknown(target, {"project", "os", "distribution", "version", "architecture", "installation_class"}, "target", errors)
        for field in ("project", "os", "distribution", "version", "architecture"):
            if not _nonempty(target.get(field)): errors.append(f"target.{field} must be a non-empty string")
        if not isinstance(target.get("installation_class"), str) or target["installation_class"] not in INSTALLATION_CLASSES: errors.append("target.installation_class is unsupported")
    adapter = data.get("adapter")
    if not isinstance(adapter, dict): errors.append("adapter must be an object")
    else:
        _reject_unknown(adapter, {"id", "revision", "supported_installation_classes"}, "adapter", errors)
        if not _nonempty(adapter.get("id")): errors.append("adapter.id must be a non-empty string")
        if not isinstance(adapter.get("revision"), str) or not SHA_RE.fullmatch(adapter["revision"]): errors.append("adapter.revision must be a full 40- or 64-character lowercase commit SHA")
        classes = adapter.get("supported_installation_classes")
        if not isinstance(classes, list) or not classes or not all(isinstance(x, str) and x in INSTALLATION_CLASSES for x in classes): errors.append("adapter.supported_installation_classes must be a non-empty array of supported classes")
        if isinstance(target, dict) and isinstance(target.get("installation_class"), str) and target["installation_class"] in INSTALLATION_CLASSES and isinstance(classes, list) and target["installation_class"] not in classes: errors.append("adapter does not declare support for target.installation_class")
    authorization = data.get("authorization")
    if not isinstance(authorization, dict): errors.append("authorization must be an object")
    else:
        _reject_unknown(authorization, {"required", "reference"}, "authorization", errors)
        if authorization.get("required") is not True: errors.append("authorization.required must be true")
        reference = authorization.get("reference")
        if reference is not None and not _nonempty(reference): errors.append("authorization.reference must be null or a non-empty reference")
    if set(data) - required: errors.append("unknown top-level properties: " + ", ".join(sorted(set(data) - required)))
    return errors

def build_plan(request: dict[str, Any]) -> dict[str, Any]:
    canonical = json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    auth_ref = request["authorization"].get("reference")
    blocked = ["executor_not_implemented"]
    if not auth_ref: blocked.append("operation_bound_authorization_reference_missing")
    return {
        "schema_version": 1, "operation_id": request["operation_id"],
        "request_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "source": request["source"], "target": request["target"], "adapter": request["adapter"],
        "authorization": {"required": True, "reference_present": bool(auth_ref)},
        "steps": ["validate_pinned_source_and_license", "verify_artifact_sha256", "check_declared_target_compatibility", "check_adapter_capability_and_revision", "resolve_operation_bound_authorization", "stop_before_mutation_until_executor_is_independently_approved"],
        "status": "blocked", "blocked_reasons": blocked, "execution_enabled": False, "side_effects": "none"
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", help="Path to an installation request JSON file")
    parser.add_argument("--output", help="Optional path for the plan JSON")
    args = parser.parse_args()
    try: request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"installation-plan: cannot read request: {exc}", file=sys.stderr); return 2
    errors = validate_request(request)
    if errors:
        print(f"installation-plan: rejected ({len(errors)} validation error(s))", file=sys.stderr)
        for error in errors: print(f"  - {error}", file=sys.stderr)
        return 1
    rendered = json.dumps(build_plan(request), indent=2, sort_keys=True) + "\n"
    if args.output: Path(args.output).write_text(rendered, encoding="utf-8")
    else: sys.stdout.write(rendered)
    return 0

if __name__ == "__main__": raise SystemExit(main())
