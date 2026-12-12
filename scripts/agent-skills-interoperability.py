#!/usr/bin/env python3
"""Read-only CLI for normalized Agent Skills interoperability projections."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from agent_skills_interoperability import (
    InteroperabilityError,
    evaluate_compatibility,
    normalize_skill_record,
)


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = ROOT / "scripts/agent-skills.py"


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InteroperabilityError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise InteroperabilityError(f"JSON input must be an object: {path}")
    return value


def discover(args: argparse.Namespace) -> list[dict[str, Any]]:
    command = [
        sys.executable, str(DISCOVERY),
        "--config", str(args.config),
        "--workspace-root", str(args.workspace_root),
        "list", "--provider", args.provider,
    ]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode:
        raise InteroperabilityError(result.stderr.strip() or result.stdout.strip() or "skill discovery failed")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise InteroperabilityError("skill discovery returned invalid JSON") from exc
    if not payload.get("ok") or not isinstance(payload.get("items"), list):
        raise InteroperabilityError("skill discovery did not return a valid item list")
    return payload["items"]


def emit(payload: dict[str, Any], exit_code: int = 0) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))
    raise SystemExit(exit_code)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config/agent-skills.yml")
    parser.add_argument("--workspace-root", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="discover validated skills as normalized descriptors")
    listing.add_argument("--provider", default="all")
    listing.add_argument("--source-id", default="fsa-agent-skills")
    listing.add_argument("--source-type", default="workspace")
    listing.add_argument("--revision")
    listing.add_argument("--observed-at", required=True, help="timezone-aware ISO-8601 timestamp")
    evaluation = commands.add_parser("evaluate", help="evaluate a descriptor against an explicit agent profile")
    evaluation.add_argument("--descriptor", type=Path, required=True)
    evaluation.add_argument("--profile", type=Path, required=True)
    evaluation.add_argument("--evaluated-at", required=True, help="timezone-aware ISO-8601 timestamp")
    evaluation.add_argument("--max-profile-age-seconds", type=int, default=86400)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    try:
        if args.command == "list":
            records = discover(args)
            items = []
            rejected = 0
            for record in records:
                if not record.get("ok"):
                    rejected += 1
                    continue
                items.append(normalize_skill_record(
                    record,
                    source_id=args.source_id,
                    source_type=args.source_type,
                    revision=args.revision,
                    observed_at=args.observed_at,
                ))
            emit({
                "ok": True,
                "mode": "read_only",
                "count": len(items),
                "rejected_count": rejected,
                "items": items,
                "execution": "none",
                "dispatch": "not_dispatched",
            })
        if args.command == "evaluate":
            report = evaluate_compatibility(
                read_json(args.descriptor),
                read_json(args.profile),
                evaluated_at=args.evaluated_at,
                max_profile_age_seconds=args.max_profile_age_seconds,
            )
            emit({"ok": True, "mode": "read_only", "report": report, "execution": "none", "dispatch": "not_dispatched"})
    except (InteroperabilityError, OSError) as exc:
        emit({"ok": False, "error": str(exc)}, 1)


if __name__ == "__main__":
    main()
