#!/usr/bin/env python3
"""Create a deterministic read-only work plan from a validated project manifest."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import yaml

from validate_project_manifest import validate_manifest


def build_plan(manifest: dict) -> dict:
    project = manifest["project"]
    tasks = []
    for item in sorted(manifest.get("workstreams", []), key=lambda row: row["id"]):
        tasks.append({
            "id": item["id"],
            "name": item["name"],
            "status": item["status"],
            "depends_on": sorted(item.get("depends_on", [])),
            "human_review_required": True,
            "write_enabled": False,
        })
    payload = {
        "plan_version": 1,
        "project": project["name"],
        "repository": project["repository"],
        "visibility": "public",
        "planning_only": True,
        "writes_performed": False,
        "tasks": tasks,
        "execution_blocked": True,
        "blocking_reason": (
            "This planner only structures repository work. Political, legal, financial, "
            "membership, candidate, registration, and public-launch actions require separate "
            "human decisions and qualified review."
        ),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload["plan_sha256"] = hashlib.sha256(canonical).hexdigest()
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--schema", default="schemas/project-assembly-manifest.schema.json")
    args = parser.parse_args()
    try:
        manifest = yaml.safe_load(Path(args.manifest).read_text(encoding="utf-8"))
        schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, yaml.YAMLError) as exc:
        print(f"Unable to read planning inputs: {exc}", file=sys.stderr)
        return 2
    errors = validate_manifest(manifest, schema)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(json.dumps(build_plan(manifest), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
