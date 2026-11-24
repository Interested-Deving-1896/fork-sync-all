#!/usr/bin/env python3
"""Validate GitLab resolver observations without collapsing errors into empty state.

This module is deliberately read-only. The shell resolver may retry a pipeline
only after both project metadata and pipeline inventory have been validated.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any


class EvidenceError(ValueError):
    """An HTTP response or JSON document is not sufficient evidence."""


def validate_response(kind: str, http_status: str, body: str) -> dict[str, Any]:
    if http_status != "200":
        raise EvidenceError(f"{kind}: expected HTTP 200, received {http_status or 'unknown'}")
    try:
        payload = json.loads(body)
    except (TypeError, json.JSONDecodeError) as exc:
        raise EvidenceError(f"{kind}: response is not valid JSON") from exc

    if kind == "project":
        if not isinstance(payload, dict):
            raise EvidenceError("project: expected a JSON object")
        project_id = payload.get("id")
        path = payload.get("path_with_namespace")
        branch = payload.get("default_branch")
        if isinstance(project_id, bool) or not isinstance(project_id, int) or project_id <= 0:
            raise EvidenceError("project: missing or invalid numeric id")
        if not isinstance(path, str) or not path.strip():
            raise EvidenceError("project: missing path_with_namespace")
        if not isinstance(branch, str) or not branch.strip():
            raise EvidenceError("project: missing default_branch")
        return {
            "complete": True,
            "project_id": project_id,
            "path_with_namespace": path,
            "default_branch": branch,
        }

    if kind == "pipelines":
        if not isinstance(payload, list):
            raise EvidenceError("pipelines: expected a JSON array")
        if not payload:
            return {"complete": True, "pipeline": None}
        latest = payload[0]
        if not isinstance(latest, dict):
            raise EvidenceError("pipelines: latest entry is not an object")
        pipeline_id = latest.get("id")
        status = latest.get("status")
        if isinstance(pipeline_id, bool) or not isinstance(pipeline_id, (int, str)) or not str(pipeline_id):
            raise EvidenceError("pipelines: latest entry has no valid id")
        if not isinstance(status, str) or not status.strip():
            raise EvidenceError("pipelines: latest entry has no valid status")
        return {
            "complete": True,
            "pipeline": {"id": str(pipeline_id), "status": status},
        }

    raise EvidenceError(f"unsupported evidence kind: {kind}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("project", "pipelines"))
    parser.add_argument("--http-status", required=True)
    args = parser.parse_args()
    body = sys.stdin.read()
    try:
        result = validate_response(args.kind, args.http_status, body)
    except EvidenceError as exc:
        print(json.dumps({"complete": False, "error": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
