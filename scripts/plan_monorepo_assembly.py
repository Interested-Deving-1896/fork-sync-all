#!/usr/bin/env python3
"""Build a deterministic, read-only plan for approved monorepo source imports.

This tool never clones a source, creates a branch, writes to GitHub, or mutates
a destination repository. Its JSON output is a review artifact only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import yaml

from validate_monorepo_manifest import validate_manifest


def build_plan(manifest: dict) -> dict:
    project = manifest["project"]
    approved = []
    for source in manifest.get("individual_sources", []):
        if source.get("status") != "approved":
            continue
        approved.append({
            "repository": source["repository"],
            "source_url": f"https://github.com/{source['repository']}.git",
            "source_commit": source["source_commit"],
            "destination": source["destination"],
            "license": source["license"],
            "evidence": sorted(source["evidence"]),
            "approval": source["approval"],
            "operation": "history-preserving-subtree-import",
        })
    approved.sort(key=lambda item: (item["destination"].casefold(), item["repository"].casefold()))
    payload = {
        "plan_version": 1,
        "project": project["name"],
        "destination": project["destination"],
        "required_visibility": "public",
        "dry_run": True,
        "writes_performed": False,
        "sources_approved": len(approved),
        "sources": approved,
        "execution_blocked": True,
        "blocking_reason": (
            "This planner is read-only. A separately reviewed executor, "
            "destination preflight, explicit approval, and independent readback are required."
        ),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload["plan_sha256"] = hashlib.sha256(canonical).hexdigest()
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--schema", default="schemas/monorepo-manifest.schema.json")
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
