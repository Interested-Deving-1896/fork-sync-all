#!/usr/bin/env python3
"""Read-only shutdown/finalization failure analyzer; consumes shared lifecycle contract."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from typing import Any
from failure_lifecycle import analyze, load_observations

SHUTDOWN_SIGNALS = {
    "stop_timeout": "graceful_stop_timeout",
    "cancel_failed": "cancellation_failure",
    "cleanup_failed": "cleanup_failure",
    "resource_drain_failed": "resource_drain_failure",
    "termination_unconfirmed": "termination_unconfirmed",
}

def analyze_shutdown(observations: list[Any]) -> dict[str, Any]:
    return analyze(observations, "shutdown", SHUTDOWN_SIGNALS)

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = analyze_shutdown(load_observations(args.input))
    except (ValueError, OSError) as exc:
        print(f"shutdown-failure-analysis: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if report["analysis_status"] == "inconclusive" else 0

if __name__ == "__main__":
    raise SystemExit(main())
