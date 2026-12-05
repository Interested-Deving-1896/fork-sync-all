#!/usr/bin/env python3
"""Read-only startup failure analyzer; consumes the shared lifecycle contract."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from typing import Any
from failure_lifecycle import analyze, load_observations

STARTUP_SIGNALS = {
    "initialization_failed": "initialization_failure",
    "dependency_unavailable": "dependency_precondition_failure",
    "configuration_invalid": "configuration_failure",
    "dispatch_rejected": "provider_startup_rejection",
    "runner_unavailable": "runner_acquisition_failure",
}

def analyze_startup(observations: list[Any]) -> dict[str, Any]:
    return analyze(observations, "startup", STARTUP_SIGNALS)

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = analyze_startup(load_observations(args.input))
    except (ValueError, OSError) as exc:
        print(f"startup-failure-analysis: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if report["analysis_status"] == "inconclusive" else 0

if __name__ == "__main__":
    raise SystemExit(main())
