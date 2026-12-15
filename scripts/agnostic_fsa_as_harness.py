#!/usr/bin/env python3
"""Run FSA's trusted validation harness against the exact current FSA checkout."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from scripts.agnostic_harness import HarnessError, run_harness

SCHEMA_ID = "org.fsa.agnostic-fsa-as-harness"
FSA_REPOSITORY = "Interested-Deving-1896/fork-sync-all"


class FSAHarnessError(ValueError):
    pass


def validate_fsa_manifest(document: object) -> dict:
    if not isinstance(document, dict) or document.get("schema_id") != SCHEMA_ID or document.get("schema_version") != "1.0.0":
        raise FSAHarnessError("unsupported FSA-as-Harness manifest")
    revision = document.get("fsa_revision")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise FSAHarnessError("fsa_revision must be an immutable 40-character commit SHA")
    harness = document.get("harness")
    if not isinstance(harness, dict):
        raise FSAHarnessError("harness must be an embedded Agnostic Harness manifest")
    component = harness.get("component")
    if not isinstance(component, dict):
        raise FSAHarnessError("embedded harness component is required")
    if component.get("repository") != FSA_REPOSITORY:
        raise FSAHarnessError("FSA-as-Harness may only target the canonical FSA repository")
    if component.get("revision") != revision:
        raise FSAHarnessError("embedded harness revision must equal fsa_revision")
    normalized = dict(harness)
    normalized["harness_id"] = "fsa-" + str(normalized.get("harness_id", ""))
    try:
        from scripts.agnostic_harness import validate_manifest
        validate_manifest(normalized)
    except HarnessError as exc:
        raise FSAHarnessError(str(exc)) from exc
    return {"fsa_revision": revision, "harness": normalized}


def verify_fsa_checkout(root: Path, expected_revision: str) -> str:
    """Prove the supplied local checkout HEAD equals the manifest's FSA pin."""
    if not root.exists() or not root.is_dir():
        raise FSAHarnessError("FSA harness root must be an existing directory")
    try:
        result = subprocess.run(
            ["git", "-C", str(root.resolve()), "rev-parse", "--verify", "HEAD^{commit}"],
            capture_output=True, text=True, check=False, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FSAHarnessError(f"unable to verify local FSA checkout: {exc}") from exc
    actual = result.stdout.strip().lower()
    if result.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", actual):
        raise FSAHarnessError("root must be inside a Git checkout with a verifiable HEAD commit")
    if actual != expected_revision:
        raise FSAHarnessError(
            f"local FSA checkout HEAD {actual} does not match manifest fsa_revision {expected_revision}"
        )
    return actual


def run_fsa_harness(document: object, root: Path, execute: bool = False) -> dict:
    spec = validate_fsa_manifest(document)
    verified_revision = verify_fsa_checkout(root, spec["fsa_revision"])
    report = run_harness(spec["harness"], root, execute=execute)
    failed = report["summary"]["failed"] > 0 or report["summary"]["timed_out"] > 0
    return {
        "report_version": "1.0.0",
        "engine": "agnostic-fsa-as-harness",
        "mode": report["mode"],
        "target": {
            "repository": FSA_REPOSITORY,
            "revision": spec["fsa_revision"],
            "verified_checkout_head": verified_revision,
            "checkout_revision_verified": True,
        },
        "harness_report": report,
        "status": "planned" if not execute else ("failed" if failed else "passed"),
        "execution": {
            "provider_reads": False,
            "provider_writes": False,
            "workflow_dispatch": False,
            "registry_registration": False,
            "authorization_bypass": False,
            "self_mutation": False,
            "network_fetch": False,
        },
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--execute", action="store_true", help="execute trusted local FSA tests; default is plan-only")
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.manifest.read_text(encoding="utf-8"))
        report = run_fsa_harness(document, args.root, execute=args.execute)
        print(json.dumps(report, sort_keys=True, indent=2))
        return 1 if report["status"] == "failed" else 0
    except (OSError, json.JSONDecodeError, HarnessError, FSAHarnessError) as exc:
        print(json.dumps({"reported": False, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
