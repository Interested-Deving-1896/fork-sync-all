#!/usr/bin/env python3
"""Read-only inventory of explicitly supplied outstanding-work records.

This tool reports work; it never changes issue/PR state, dispatches workflows,
or treats an unverified status claim as completion.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

VALID_STATES = {"proposed", "ready", "in_progress", "blocked", "completed", "deferred"}

def build_report(document: object) -> dict:
    if not isinstance(document, dict) or document.get("schema_version") != "1.0.0":
        raise ValueError("input must be an object with schema_version 1.0.0")
    records = document.get("work_items")
    if not isinstance(records, list):
        raise ValueError("work_items must be an array")
    seen = set()
    normalized = []
    for item in records:
        if not isinstance(item, dict):
            raise ValueError("each work item must be an object")
        item_id, title, state = item.get("id"), item.get("title"), item.get("state")
        if not isinstance(item_id, str) or not item_id.strip() or item_id in seen:
            raise ValueError("work item ids must be non-empty and unique")
        seen.add(item_id)
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{item_id}: title is required")
        if state not in VALID_STATES:
            raise ValueError(f"{item_id}: unsupported state")
        blockers = item.get("blockers", [])
        evidence = item.get("evidence", [])
        if not isinstance(blockers, list) or not all(isinstance(x, str) and x.strip() for x in blockers):
            raise ValueError(f"{item_id}: blockers must be non-empty strings")
        if not isinstance(evidence, list) or not all(isinstance(x, str) and x.strip() for x in evidence):
            raise ValueError(f"{item_id}: evidence must be non-empty strings")
        # A claimed completion without evidence is downgraded, never promoted.
        effective = state
        if state == "completed" and (blockers or not evidence):
            effective = "blocked" if blockers else "in_progress"
        normalized.append({
            "id": item_id, "title": title, "owner": item.get("owner"),
            "reported_state": state, "effective_state": effective,
            "blockers": blockers, "evidence": evidence,
        })
    outstanding = [x for x in normalized if x["effective_state"] not in {"completed", "deferred"}]
    return {
        "report_version": "1.0.0",
        "mode": "read-only",
        "summary": {
            "total": len(normalized),
            "outstanding": len(outstanding),
            "blocked": sum(x["effective_state"] == "blocked" for x in normalized),
            "completed_with_evidence": sum(x["effective_state"] == "completed" for x in normalized),
            "deferred": sum(x["effective_state"] == "deferred" for x in normalized),
        },
        "work_items": normalized,
        "execution": {"provider_reads": False, "provider_writes": False,
                      "workflow_dispatch": False, "authorization_bypass": False},
    }

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        report = build_report(json.loads(args.input.read_text(encoding="utf-8")))
        print(json.dumps(report, sort_keys=True, indent=2))
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"reported": False, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
