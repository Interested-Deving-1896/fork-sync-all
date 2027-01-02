#!/usr/bin/env python3
"""Schema-bound AVPAE request execution boundary.

The #1011 authorization decision is verified by an injected trusted adapter;
this module deliberately contains no authorization authority of its own.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
from typing import Any, Callable

from agnostic_verified_patch_application_engine import (
    PatchAdmissionError,
    apply_patch_sequence,
    read_verified_artifact,
    safe_relative_path,
)

_SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "agnostic-verified-patch-application-request.schema.json"


class RequestBoundaryError(ValueError):
    """A request failed schema, binding, or policy validation."""


def canonical_operation_digest(request: dict[str, Any]) -> str:
    """Hash the exact operation while excluding its attached authorization envelope."""
    unsigned = {key: value for key, value in request.items() if key != "authorization"}
    encoded = json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _validate_schema(request: dict[str, Any]) -> None:
    try:
        import jsonschema
    except ImportError as exc:
        raise RequestBoundaryError("jsonschema is required; request validation fails closed") from exc
    try:
        schema = json.loads(_SCHEMA.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(request),
                        key=lambda error: list(map(str, error.absolute_path)))
    except (OSError, json.JSONDecodeError, jsonschema.SchemaError) as exc:
        raise RequestBoundaryError(f"request schema unavailable or invalid: {exc}") from exc
    if errors:
        first = errors[0]
        path = ".".join(str(part) for part in first.absolute_path) or "<root>"
        raise RequestBoundaryError(f"request schema rejected {path}: {first.message}")


def _validate_result(result: dict[str, Any]) -> None:
    try:
        import jsonschema
    except ImportError as exc:
        raise RequestBoundaryError("jsonschema is required; result validation fails closed") from exc
    try:
        schema_path = _SCHEMA.with_name("agnostic-verified-patch-application-result.schema.json")
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        errors = list(jsonschema.Draft202012Validator(schema).iter_errors(result))
    except (ImportError, OSError, json.JSONDecodeError, jsonschema.SchemaError) as exc:
        raise RequestBoundaryError(f"result schema unavailable or invalid: {exc}") from exc
    if errors:
        raise RequestBoundaryError(f"result schema rejected engine output: {errors[0].message}")


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "--no-replace-objects", "-C", str(repo), *args],
        check=False, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=15,
        env={"PATH": "/usr/bin:/bin", "GIT_TERMINAL_PROMPT": "0",
             "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"},
    )
    if result.returncode:
        raise RequestBoundaryError(f"Git binding check failed: {result.stderr[-1000:]}")
    return result.stdout.strip()


def _patch_paths(source: Path, payload: bytes, timeout_seconds: int) -> list[str]:
    """Parse changed paths with Git's read-only numstat parser; reject rename records."""
    try:
        result = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(source), "apply", "--numstat"],
            input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout_seconds, check=False,
            env={"PATH": "/usr/bin:/bin", "GIT_TERMINAL_PROMPT": "0",
                 "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RequestBoundaryError(f"read-only patch path inspection failed: {exc}") from exc
    if result.returncode:
        raise RequestBoundaryError(f"patch is not parseable by Git: {result.stderr.decode(errors='replace')[-1000:]}")
    records = result.stdout.splitlines()
    paths: list[str] = []
    for record in records:
        if not record:
            continue
        fields = record.split(b"\\t", 2)
        if len(fields) != 3 or not fields[2] or fields[2].startswith(b'"'):
            raise RequestBoundaryError("quoted, rename/copy, or malformed patch path records are unsupported")
        try:
            path = fields[2].decode("utf-8", errors="strict")
            safe_relative_path(path)
        except (UnicodeDecodeError, PatchAdmissionError) as exc:
            raise RequestBoundaryError(f"patch contains an unsafe or non-UTF-8 path: {exc}") from exc
        paths.append(path)
    return paths


def _repository_identity(source: Path) -> str:
    remotes = _git(source, "remote", "-v").splitlines()
    origin = next((line.split()[1] for line in remotes if line.split() and line.split()[0] == "origin"), None)
    if not origin:
        raise RequestBoundaryError("source repository has no origin remote; repository identity cannot be bound")
    value = re.sub(r"^(?:https?://|ssh://git@)", "", origin.strip())
    value = re.sub(r"^git@([^:]+):", r"\1/", value)
    value = value.removesuffix(".git").rstrip("/").lower()
    if value.startswith("github.com/"):
        value = value[len("github.com/"):]
    return value


def _validate_authorization(request: dict[str, Any], verifier: Callable[[dict[str, Any], str, dict[str, Any]], bool] | None) -> None:
    envelope = request.get("authorization")
    if not isinstance(envelope, dict) or verifier is None:
        raise RequestBoundaryError("apply_local requires an injected trusted #1011 decision verifier")
    try:
        expires = datetime.fromisoformat(envelope["expires_at"].replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError) as exc:
        raise RequestBoundaryError("authorization expiry is invalid") from exc
    if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
        raise RequestBoundaryError("authorization decision is expired or has no timezone")
    digest = canonical_operation_digest(request)
    if envelope.get("operation_digest_sha256") != digest:
        raise RequestBoundaryError("authorization operation digest does not match the canonical request")
    context = {
        "operation_id": request["operation_id"],
        "repository_identity": request["workspace"]["repository_identity"],
        "base_commit_oid": request["base"]["commit_oid"],
        "base_tree_oid": request["base"]["tree_oid"],
        "mode": request["mode"],
    }
    try:
        accepted = verifier(envelope, digest, context)
    except Exception as exc:
        raise RequestBoundaryError(f"#1011 authorization verifier failed closed: {exc}") from exc
    if accepted is not True:
        raise RequestBoundaryError("#1011 did not positively authorize this exact operation digest")


def execute_request(
    request: dict[str, Any],
    source_repository: Path,
    artifact_root: Path,
    authorization_verifier: Callable[[dict[str, Any], str, dict[str, Any]], bool] | None = None,
) -> dict[str, Any]:
    """Validate and execute one request; never performs provider-side operations.

    inspect is read-only. dry_run is deliberately blocked until a sequential,
    instrumented zero-write proof exists. apply_local requires #1011 verification.
    """
    _validate_schema(request)
    source = Path(source_repository).resolve(strict=True)
    artifacts = Path(artifact_root).resolve(strict=True)
    if _repository_identity(source) != request["workspace"]["repository_identity"].lower():
        raise RequestBoundaryError("declared repository identity does not match the local origin")
    base = request["base"]
    actual_commit = _git(source, "rev-parse", "--verify", "HEAD")
    actual_tree = _git(source, "rev-parse", "HEAD^{tree}")
    object_format = _git(source, "rev-parse", "--show-object-format")
    if actual_commit != base["commit_oid"] or actual_tree != base["tree_oid"]:
        raise RequestBoundaryError("source HEAD commit/tree does not match the pinned request base")
    if object_format != base["object_format"] or len(actual_tree) != (40 if object_format == "sha1" else 64):
        raise RequestBoundaryError("Git object format does not match the pinned request")

    descriptors = request["patches"]
    if request["resource_limits"]["timeout_seconds"] > 600:
        raise RequestBoundaryError("timeout_seconds above the local executor ceiling of 600 is unsupported")
    if [item["sequence"] for item in descriptors] != list(range(len(descriptors))):
        raise RequestBoundaryError("patch sequence must be contiguous and ordered from zero")
    if any(item["format"] != "git-unified-diff" for item in descriptors):
        raise RequestBoundaryError("only git-unified-diff artifacts are currently supported")
    max_patch = request["resource_limits"]["max_patch_bytes"]
    max_total = request["resource_limits"]["max_total_bytes"]
    if any(type(item["byte_length"]) is not int or item["byte_length"] > max_patch for item in descriptors):
        raise RequestBoundaryError("a patch exceeds max_patch_bytes")
    if sum(item["byte_length"] for item in descriptors) > max_total:
        raise RequestBoundaryError("patch set exceeds max_total_bytes")

    patch_inputs = []
    admitted = []
    verified_payloads: list[bytes] = []
    declared_file_count = 0
    for item in descriptors:
        artifact_path = safe_relative_path(item["artifact_id"])
        metadata, payload = read_verified_artifact(
            artifacts, artifact_path, item["sha256"], item["byte_length"], max_patch
        )
        verified_payloads.append(payload)
        patch_inputs.append({"path": artifact_path, "sha256": item["sha256"],
                             "byte_length": item["byte_length"]})
        admitted.append({"sequence": item["sequence"], "artifact_id": item["artifact_id"],
                         "sha256": metadata["sha256"], "byte_length": metadata["byte_length"],
                         "status": "digest_verified"})

    mode = request["mode"]
    if mode == "inspect":
        response = {
            "schema_version": "agnostic-verified-patch-application-result/v1",
            "operation_id": request["operation_id"], "outcome": "blocked",
            "base": {"commit_oid": actual_commit, "tree_oid": actual_tree},
            "patch_results": [{"sequence": item["sequence"], "artifact_id": item["artifact_id"],
                               "sha256": item["sha256"], "status": "checked"} for item in admitted],
            "source_repository_unchanged": "verified", "provider_mutations": 0,
            "cleanup": {"status": "not_required"}, "evidence_complete": False,
            "limitations": ["inspect verifies request bindings and artifact digests only; it does not apply patches"],
        }
        _validate_result(response)
        return response
    if mode == "dry_run":
        response = {
            "schema_version": "agnostic-verified-patch-application-result/v1",
            "operation_id": request["operation_id"], "outcome": "blocked",
            "base": {"commit_oid": actual_commit, "tree_oid": actual_tree},
            "patch_results": [{"sequence": item["sequence"], "artifact_id": item["artifact_id"],
                               "sha256": item["sha256"], "status": "not_attempted"} for item in admitted],
            "source_repository_unchanged": "verified", "provider_mutations": 0,
            "cleanup": {"status": "not_required"}, "evidence_complete": False,
            "limitations": ["sequential dry_run is unavailable until instrumented zero-write applicability is qualified"],
        }
        _validate_result(response)
        return response

    _validate_authorization(request, authorization_verifier)
    allow = [safe_relative_path(path) for path in request["path_scope"]["allow"]]
    deny = [safe_relative_path(path) for path in request["path_scope"]["deny"]]
    if not allow:
        raise RequestBoundaryError("apply_local requires a non-empty path allowlist")
    declared_paths: list[str] = []
    for payload in verified_payloads:
        declared_paths.extend(_patch_paths(source, payload, min(request["resource_limits"]["timeout_seconds"], 600)))
    if len(declared_paths) > request["resource_limits"]["max_files"]:
        raise RequestBoundaryError("patch set exceeds max_files before application")
    for path in declared_paths:
        if any(path == prefix or path.startswith(prefix.rstrip("/") + "/") for prefix in deny):
            raise RequestBoundaryError(f"patch targets denied path before application: {path}")
        if not any(path == prefix or path.startswith(prefix.rstrip("/") + "/") for prefix in allow):
            raise RequestBoundaryError(f"patch targets path outside allowlist before application: {path}")
    expected_trees = [item["value"] for item in request["postconditions"] if item["kind"] == "expected-tree-oid"]
    if len(expected_trees) != 1:
        raise RequestBoundaryError("apply_local requires exactly one expected-tree-oid postcondition")
    unsupported = [item["kind"] for item in request["postconditions"]
                   if item["kind"] not in ("expected-tree-oid", "no-unexpected-paths")]
    if unsupported:
        raise RequestBoundaryError(f"unsupported postconditions: {', '.join(sorted(set(unsupported)))}")
    no_unexpected = [item["value"] for item in request["postconditions"] if item["kind"] == "no-unexpected-paths"]
    if no_unexpected and no_unexpected != [True]:
        raise RequestBoundaryError("no-unexpected-paths must be true")
    if request["workspace"]["workspace_kind"] not in ("isolated-copy", "isolated-worktree"):
        raise RequestBoundaryError("unsupported disposable workspace kind")

    result = apply_patch_sequence(
        source, artifacts, patch_inputs, actual_commit, allow,
        max_artifact_bytes=max_patch,
        timeout_seconds=min(request["resource_limits"]["timeout_seconds"], 600),
        expected_tree=expected_trees[0],
    )
    changed = result["changed_paths"]
    if len(changed) > request["resource_limits"]["max_files"]:
        result["outcome"] = "blocked"
        result["error"] = "result exceeds max_files"
    denied = [path for path in changed if any(path == prefix or path.startswith(prefix.rstrip("/") + "/")
                                                for prefix in deny)]
    if denied:
        result["outcome"] = "blocked"
        result["error"] = "result contains denied paths: " + ", ".join(denied)
    if any(not any(path == prefix or path.startswith(prefix.rstrip("/") + "/") for prefix in allow)
           for path in changed):
        result["outcome"] = "blocked"
        result["error"] = "result contains paths outside allowlist"
    successful = result["outcome"] == "applied_verified"
    response = {
        "schema_version": "agnostic-verified-patch-application-result/v1",
        "operation_id": request["operation_id"],
        "outcome": "applied_verified" if successful else result["outcome"],
        "base": {"commit_oid": actual_commit, "tree_oid": actual_tree},
        "patch_results": [
            {"sequence": item["sequence"], "artifact_id": item["artifact_id"],
             "sha256": item["sha256"],
             "status": "applied" if index < len(result["patches_applied"]) else "not_attempted"}
            for index, item in enumerate(admitted)
        ],
        "resulting_tree_oid": result["resulting_tree"],
        "changed_paths": changed,
        "source_repository_unchanged": "verified" if result["source_repository_unchanged"] else "failed",
        "provider_mutations": 0,
        "cleanup": {"status": result["cleanup"]},
        "evidence_complete": successful and result["cleanup"] == "complete",
        "limitations": [result["qualification"]] + ([result["error"]] if result["error"] else []),
    }
    if result["resulting_tree"] is None:
        response.pop("resulting_tree_oid")
    _validate_result(response)
    return response
