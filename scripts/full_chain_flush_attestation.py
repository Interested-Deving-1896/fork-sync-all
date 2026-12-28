#!/usr/bin/env python3
"""Create a machine-readable attestation for a successful FSA Full Chain Flush."""
from __future__ import annotations
import argparse, json, os, re, sys
from pathlib import Path
from typing import Any

REQUIRED_PHASES = (
    "source_phase", "content_phase", "readme_finish_phase", "enrichment_phase",
    "source_mirror_phase", "mirror_phase", "gitlab_mirror_phase", "reconcile_phase",
    "post_reconcile_phase", "publish_phase", "deploy_phase",
)

def build_attestation(needs: dict[str, Any], metadata: dict[str, Any]) -> dict[str, Any]:
    phases = {name: (needs.get(name) or {}).get("result", "missing") for name in REQUIRED_PHASES}
    phases["finalize"] = (needs.get("finalize") or {}).get("result", "missing")
    complete = all(value == "success" for value in phases.values())
    return {
        "schema_version": 1,
        "workflow_name": "Full Chain Flush",
        "run_id": str(metadata.get("run_id", "")),
        "run_attempt": str(metadata.get("run_attempt", "1")),
        "conclusion": "success" if complete else "failure",
        "execution_mode": metadata.get("execution_mode"),
        "repository": {
            "provider": "github",
            "canonical_url": f"https://github.com/{metadata.get('repository', '')}",
        },
        "source_revision": metadata.get("source_revision"),
        "phase_inventory_complete": complete,
        "phase_results": phases,
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        needs = json.loads(os.environ["FLUSH_NEEDS_JSON"])
        metadata = {
            "run_id": os.environ["FLUSH_RUN_ID"],
            "run_attempt": os.environ.get("FLUSH_RUN_ATTEMPT", "1"),
            "execution_mode": os.environ["FLUSH_EXECUTION_MODE"],
            "repository": os.environ["FLUSH_REPOSITORY"],
            "source_revision": os.environ["FLUSH_SOURCE_SHA"],
        }
        if not isinstance(needs, dict):
            raise ValueError("FLUSH_NEEDS_JSON must be an object")
        attestation = build_attestation(needs, metadata)
        if attestation["conclusion"] != "success" or metadata["execution_mode"] != "live":
            raise ValueError("only a complete successful live Full Chain Flush can emit release evidence")
        if not re.fullmatch(r"[0-9a-fA-F]{40}", metadata["source_revision"]):
            raise ValueError("Full Chain Flush source revision must be a full commit SHA")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(attestation, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": attestation["conclusion"], "run_id": attestation["run_id"],
                          "source_revision": attestation["source_revision"]}))
        return 0
    except (KeyError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
