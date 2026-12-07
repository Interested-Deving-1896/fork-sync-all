#!/usr/bin/env python3
"""Provider-neutral workflow dispatch request contract for FSA.

This module is deliberately side-effect free: it validates a request and emits
an adapter plan. Provider adapters remain responsible for authentication,
transport, dispatch, and run correlation.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

SUPPORTED_PLATFORMS = {"github", "gitlab", "gitea", "forgejo", "codeberg"}
INPUT_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,63}$")
REPOSITORY_SEGMENT = re.compile(r"^[A-Za-z0-9_.-]+$")
REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,254}$")
SCALAR_TYPES = (str, bool, int, float)


class DispatchRequestError(ValueError):
    """Raised when a dispatch request is unsafe or malformed."""


def _validate_ref(ref: str) -> str:
    if not isinstance(ref, str) or not REF_RE.fullmatch(ref):
        raise DispatchRequestError("ref must be a non-empty Git ref without whitespace or option syntax")
    if ref.startswith("/") or ref.endswith("/") or "//" in ref or ".." in ref or "@{" in ref:
        raise DispatchRequestError("ref contains an invalid Git ref sequence")
    if ref.endswith(".") or any(part.startswith(".") or part.endswith(".lock") for part in ref.split("/")):
        raise DispatchRequestError("ref contains a reserved Git ref component")
    return ref


def _validate_workflow(workflow: str) -> str:
    if not isinstance(workflow, str) or not workflow.strip():
        raise DispatchRequestError("workflow is required")
    if workflow != workflow.strip() or any(c in workflow for c in ("\x00", "\n", "\r", "?", "#", "%", "\\")):
        raise DispatchRequestError("workflow must be a trimmed single-line identifier")
    if workflow.startswith("-") or ".." in workflow or workflow.startswith("/") or workflow.endswith("/"):
        raise DispatchRequestError("workflow contains an unsafe path component")
    if any(part in {".", ".."} for part in workflow.split("/")):
        raise DispatchRequestError("workflow path traversal is not allowed")
    return workflow


def _validate_inputs(inputs: Any) -> dict[str, str | bool | int | float]:
    if not isinstance(inputs, dict):
        raise DispatchRequestError("inputs_json must be a JSON object")
    if len(inputs) > 100:
        raise DispatchRequestError("at most 100 workflow inputs are allowed")
    normalized: dict[str, str | bool | int | float] = {}
    for key, value in inputs.items():
        if not isinstance(key, str) or not INPUT_KEY.fullmatch(key):
            raise DispatchRequestError(f"invalid workflow input name: {key!r}")
        if not isinstance(value, SCALAR_TYPES) or value is None:
            raise DispatchRequestError(f"workflow input {key!r} must be a string, boolean, or number")
        if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
            raise DispatchRequestError(f"workflow input {key!r} must be a finite number")
        normalized[key] = value
    encoded = json.dumps(normalized, separators=(",", ":"), ensure_ascii=False)
    if len(encoded.encode("utf-8")) > 65536:
        raise DispatchRequestError("workflow inputs exceed the 64 KiB limit")
    return normalized


def normalize_request(
    platform: str,
    repository: str,
    workflow: str,
    ref: str,
    inputs: Any,
) -> dict[str, Any]:
    """Return a deterministic, credential-free provider dispatch plan."""
    platform = (platform or "").lower()
    if platform not in SUPPORTED_PLATFORMS:
        raise DispatchRequestError(f"unsupported platform: {platform or '(empty)'}")
    if not isinstance(repository, str) or not repository.strip():
        raise DispatchRequestError("repository is required")
    if repository != repository.strip() or repository.startswith("/") or repository.endswith("/"):\n        raise DispatchRequestError("repository must be a trimmed namespace/project path")\n    segments = repository.split("/")
    if len(segments) < 2 or any(not s or s in {".", ".."} for s in segments):
        raise DispatchRequestError("repository must be a namespace/project path")
    if any(not REPOSITORY_SEGMENT.fullmatch(s) or s.startswith(".") or s.endswith(".lock") for s in segments):
        raise DispatchRequestError("repository contains an invalid namespace or project segment")

    workflow = _validate_workflow(workflow)
    ref = _validate_ref(ref)
    inputs = _validate_inputs(inputs)

    if platform == "gitlab":
        if "FSA_DISPATCH_WORKFLOW" in inputs:
            raise DispatchRequestError("FSA_DISPATCH_WORKFLOW is reserved by the dispatch engine")
        variables = [{"key": "FSA_DISPATCH_WORKFLOW", "value": workflow}]
        variables.extend({"key": key, "value": str(value).lower() if isinstance(value, bool) else str(value)}
                         for key, value in sorted(inputs.items()))
        return {
            "engine": "agnostic-workflow-dispatch",
            "platform": platform,
            "adapter": "gitlab-ci-pipeline",
            "method": "POST",
            "endpoint": f"/api/v4/projects/{repository.replace('/', '%2F')}/pipeline",
            "auth_env": "GITLAB_TOKEN",
            "body": {"ref": ref, "variables": variables},
            "correlation": "pipeline-id-from-response",
            "limitations": ["GitLab dispatches a pipeline for a ref; workflow is passed as FSA_DISPATCH_WORKFLOW for CI rules to consume."],
        }

    namespace = "/".join(segments[:-1])
    project = segments[-1]
    workflow_file = workflow if workflow.endswith((".yml", ".yaml")) else f"{workflow}.yml"
    if "/" in workflow_file:
        raise DispatchRequestError("workflow must be a workflow filename, not a path")
    if platform == "github":
        return {
            "engine": "agnostic-workflow-dispatch",
            "platform": platform,
            "adapter": "github-actions-workflow-dispatch",
            "method": "POST",
            "endpoint": f"/repos/{namespace}/{project}/actions/workflows/{workflow_file}/dispatches",
            "auth_env": "GH_TOKEN",
            "body": {"ref": ref, "inputs": inputs},
            "correlation": "workflow-run-id-must-be-correlated-after-204-response",
            "limitations": [],
        }

    api_prefix = "api/v1"
    return {
        "engine": "agnostic-workflow-dispatch",
        "platform": platform,
        "adapter": "forgejo-actions-workflow-dispatch",
        "method": "POST",
        "endpoint": f"/{api_prefix}/repos/{namespace}/{project}/actions/workflows/{workflow_file}/dispatches",
        "auth_env": {"gitea": "GITEA_TOKEN", "forgejo": "FORGEJO_TOKEN", "codeberg": "CODEBERG_TOKEN"}[platform],
        "body": {"ref": ref, "inputs": inputs},
        "correlation": "provider-specific-run-discovery",
        "limitations": ["Requires a Forgejo/Gitea version that exposes the Actions workflow dispatch API."],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--ref", default="main")
    parser.add_argument("--inputs-json", default="{}")
    args = parser.parse_args()
    try:
        inputs = json.loads(args.inputs_json)
        plan = normalize_request(args.platform, args.repository, args.workflow, args.ref, inputs)
    except (json.JSONDecodeError, DispatchRequestError) as exc:
        print(f"workflow-dispatch-engine: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(plan, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
