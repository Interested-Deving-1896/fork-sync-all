#!/usr/bin/env python3
"""Read-only, deterministic next-step recommendations from supplied work state."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Mapping


def recommend(document: Mapping[str, Any]) -> dict[str, Any]:
    actions = document.get("candidate_actions", [])
    if not isinstance(actions, list):
        raise ValueError("candidate_actions must be an array")
    ranked: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(actions):
        if not isinstance(item, dict):
            raise ValueError(f"candidate_actions[{index}] must be an object")
        action_id = item.get("id")
        if not isinstance(action_id, str) or not action_id.strip():
            raise ValueError(f"candidate_actions[{index}].id is required")
        if action_id in seen:
            raise ValueError(f"duplicate candidate action id: {action_id}")
        seen.add(action_id)
        blockers = item.get("blockers", [])
        prerequisites = item.get("prerequisites", [])
        if not isinstance(blockers, list) or not isinstance(prerequisites, list):
            raise ValueError(f"{action_id}: blockers and prerequisites must be arrays")
        state = item.get("state", "unknown")
        evidence = item.get("evidence_state", "unknown")
        protected = item.get("protected") is True
        if state in {"completed", "cancelled"}:
            category, reason = "not_recommended", f"Action state is {state}."
        elif blockers:
            category, reason = "blocked", "One or more explicit blockers remain."
        elif prerequisites:
            category, reason = "blocked", "Prerequisite entries are present; this offline evaluator cannot verify they are satisfied."
        elif protected:
            # Never trust authorization fields in this caller-controlled snapshot.
            # #1011 must be consulted by the actual protected writer boundary.
            category, reason = "human_authorization_required", "Protected actions always require the canonical #1011 decision; snapshot authorization claims are ignored."
        elif evidence in {"missing", "stale", "partial", "conflicting", "unknown"}:
            category, reason = "evidence_first", "Evidence is missing, stale, partial, conflicting, or unknown."
        elif state not in {"ready", "planned"}:
            category, reason = "review_required", "Lifecycle state is not explicitly ready or planned."
        else:
            category, reason = "candidate_next_step", "Declared state and evidence are suitable for advisory prioritization only."
        priority = item.get("priority", 100)
        if not isinstance(priority, int) or priority < 0:
            priority = 100
        ranked.append({
            "id": action_id,
            "title": str(item.get("title", action_id)),
            "category": category,
            "priority": priority,
            "reason": reason,
            "source_revision": item.get("source_revision"),
            "evidence_refs": item.get("evidence_refs", []),
            "protected": protected,
            "authorization_decision": "not_evaluated",
            "execution_performed": False,
        })
    order = {"candidate_next_step": 0, "evidence_first": 1,
             "human_authorization_required": 2, "review_required": 3,
             "blocked": 4, "not_recommended": 5}
    ranked.sort(key=lambda x: (order[x["category"]], x["priority"], x["id"]))
    return {
        "schema_version": "1.0",
        "recommendations": ranked,
        "recommendation_count": len(ranked),
        "execution_performed": False,
        "authorization_granted": False,
        "scheduler_invoked": False,
        "dispatcher_invoked": False,
        "limitations": [
            "Recommendations are based only on the supplied snapshot.",
            "This evaluator does not verify evidence freshness, prerequisite truth, blockers, or lifecycle state.",
            "Caller-supplied authorization claims are ignored; protected actions require the canonical #1011 decision at the actual writer boundary.",
            "This output is advisory and does not replace #1324 sequencing or #1153 workstream records."
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("--output")
    args = parser.parse_args()
    try:
        source = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = recommend(source)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"recommended-continuation: rejected: {exc}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
