#!/usr/bin/env python3
"""Fail-closed structural evaluator for Full-Pipeline Git-Source promotion candidates.

This tool validates a supplied evidence envelope. It does not fetch or authenticate
GitHub/GitLab evidence, dispatch workflows, promote refs, build artifacts, or publish.
A trusted cycle/evidence collector must create and authenticate the input envelope.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SHA40 = re.compile(r"^[0-9a-fA-F]{40}$")
SHA64 = re.compile(r"^[0-9a-fA-F]{64}$")


def parse_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field}: expected ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field}: invalid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field}: timezone offset is required")
    return parsed.astimezone(timezone.utc)


def evaluate(document: dict[str, Any], now: datetime | None = None,
             max_age: timedelta = timedelta(hours=24)) -> dict[str, Any]:
    reasons: list[str] = []
    if not isinstance(document, dict):
        return {"eligibility": "blocked", "reasons": ["root must be an object"]}

    if document.get("schema_version") != "1.0":
        reasons.append("unsupported schema_version")
    if not isinstance(document.get("promotion_id"), str) or not document["promotion_id"].strip():
        reasons.append("promotion_id is missing")

    cycle = document.get("pipeline_cycle")
    source = document.get("source")
    if not isinstance(cycle, dict):
        cycle = {}
        reasons.append("pipeline_cycle is missing or not an object")
    if not isinstance(source, dict):
        source = {}
        reasons.append("source is missing or not an object")

    if cycle.get("status") != "success":
        reasons.append("Full Pipeline cycle is not successful")
    if cycle.get("coverage_complete") is not True:
        reasons.append("pipeline evidence coverage is incomplete")
    if not isinstance(cycle.get("workflow_run_id"), int) or cycle.get("workflow_run_id", 0) <= 0:
        reasons.append("pipeline workflow_run_id is missing")
    if not isinstance(cycle.get("cycle_id"), str) or not cycle.get("cycle_id"):
        reasons.append("pipeline cycle_id is missing")
    if not SHA40.fullmatch(str(cycle.get("manifest_revision", ""))):
        reasons.append("pipeline manifest_revision must be an immutable 40-character SHA")

    try:
        observed = parse_time(cycle.get("observed_at"), "pipeline_cycle.observed_at")
        current = now or datetime.now(timezone.utc)
        if observed > current + timedelta(minutes=5):
            reasons.append("pipeline evidence timestamp is in the future")
        if current - observed > max_age:
            reasons.append("pipeline evidence is stale")
    except ValueError as exc:
        reasons.append(str(exc))

    required = cycle.get("required_stage_ids")
    evidence = cycle.get("stage_evidence")
    if not isinstance(required, list) or not required or any(not isinstance(x, str) or not x for x in required):
        required = []
        reasons.append("required_stage_ids must be a non-empty string list")
    if len(set(required)) != len(required):
        reasons.append("required_stage_ids contains duplicates")
    if not isinstance(evidence, list):
        evidence = []
        reasons.append("stage_evidence must be a list")

    by_id: dict[str, dict[str, Any]] = {}
    for item in evidence:
        if not isinstance(item, dict):
            reasons.append("stage_evidence contains a non-object entry")
            continue
        stage_id = item.get("stage_id")
        if not isinstance(stage_id, str) or not stage_id:
            reasons.append("stage evidence has a missing stage_id")
            continue
        if stage_id in by_id:
            reasons.append(f"duplicate stage evidence: {stage_id}")
            continue
        by_id[stage_id] = item

    cycle_id = cycle.get("cycle_id")
    commit = source.get("commit_sha")
    tree = source.get("tree_sha")
    if not SHA40.fullmatch(str(commit or "")):
        reasons.append("source.commit_sha must be an immutable 40-character SHA")
    if not SHA40.fullmatch(str(tree or "")):
        reasons.append("source.tree_sha must be an immutable 40-character SHA")
    for stage_id in required:
        item = by_id.get(stage_id)
        if item is None:
            reasons.append(f"required stage evidence is missing: {stage_id}")
            continue
        if item.get("cycle_id") != cycle_id:
            reasons.append(f"{stage_id}: cycle_id mismatch")
        if item.get("conclusion") != "success":
            reasons.append(f"{stage_id}: conclusion is not success")
        if item.get("evidence_status") != "verified":
            reasons.append(f"{stage_id}: evidence is not independently verified")
        if not isinstance(item.get("evidence_refs"), list) or not item.get("evidence_refs"):
            reasons.append(f"{stage_id}: evidence references are missing")
        if item.get("commit_sha") != commit:
            reasons.append(f"{stage_id}: commit SHA does not match promoted source")
        if item.get("tree_sha") != tree:
            reasons.append(f"{stage_id}: tree SHA does not match promoted source")
        try:
            completed = parse_time(item.get("completed_at"), f"{stage_id}.completed_at")
            if 'observed' in locals() and completed > observed + timedelta(minutes=5):
                reasons.append(f"{stage_id}: completion is later than cycle observation")
        except ValueError as exc:
            reasons.append(str(exc))

    if not isinstance(source.get("provider"), str) or not source.get("provider"):
        reasons.append("source.provider is missing")
    if not isinstance(source.get("repository"), str) or not re.fullmatch(r"[^/]+/[^/]+", source.get("repository", "")):
        reasons.append("source.repository must be owner/repository")
    if not isinstance(source.get("repository_id"), int) or source.get("repository_id", 0) <= 0:
        reasons.append("source.repository_id is missing")
    if not isinstance(source.get("ref_observed"), str) or not source.get("ref_observed"):
        reasons.append("source.ref_observed is missing")
    if not SHA64.fullmatch(str(source.get("archive_sha256", ""))):
        reasons.append("source.archive_sha256 must be a SHA-256 digest")
    if source.get("submodules_complete") is not True:
        reasons.append("submodule closure is incomplete or unknown")
    if source.get("lfs_complete") is not True:
        reasons.append("Git LFS closure is incomplete or unknown")
    if source.get("provenance_status") != "verified":
        reasons.append("source provenance is not verified")
    if source.get("license_status") != "reviewed":
        reasons.append("source license review is incomplete")

    return {
        "eligibility": "eligible" if not reasons else "blocked",
        "promotion_id": document.get("promotion_id"),
        "pipeline_cycle_id": cycle.get("cycle_id"),
        "source": {
            "repository": source.get("repository"),
            "commit_sha": commit,
            "tree_sha": tree,
            "archive_sha256": source.get("archive_sha256"),
        },
        "required_stage_count": len(required),
        "verified_stage_count": sum(
            1 for stage_id in required
            if isinstance(by_id.get(stage_id), dict)
            and by_id[stage_id].get("conclusion") == "success"
            and by_id[stage_id].get("evidence_status") == "verified"
            and by_id[stage_id].get("commit_sha") == commit
            and by_id[stage_id].get("tree_sha") == tree
            and by_id[stage_id].get("cycle_id") == cycle_id
            and isinstance(by_id[stage_id].get("evidence_refs"), list)
            and bool(by_id[stage_id].get("evidence_refs"))
        ),
        "reasons": reasons,
        "provider_mutations": False,
        "source_promotion_performed": False
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON source-promotion envelope")
    parser.add_argument("--max-age-hours", type=float, default=24.0)
    args = parser.parse_args()
    if args.max_age_hours <= 0:
        parser.error("--max-age-hours must be positive")
    try:
        document = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = evaluate(document, max_age=timedelta(hours=args.max_age_hours))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"eligibility": "invalid", "reasons": [str(exc)]}, indent=2))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["eligibility"] == "eligible" else 2


if __name__ == "__main__":
    sys.exit(main())
