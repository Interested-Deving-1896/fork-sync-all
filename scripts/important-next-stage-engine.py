#!/usr/bin/env python3
"""Provider-neutral, advisory-only FSA next-stage selector."""
import argparse
import json
import sys
from pathlib import Path

STATUSES = {"pending", "in_progress", "completed", "blocked", "skipped"}
RISKS = {"low", "medium", "high", "critical"}


def evaluate(payload):
    errors = []
    operation_id = payload.get("operation_id")
    stages = payload.get("stages")
    if not isinstance(operation_id, str) or not operation_id.strip():
        errors.append("operation_id_missing")
    if not isinstance(stages, list) or not stages:
        errors.append("stages_missing_or_empty")
        stages = []

    by_id = {}
    for index, stage in enumerate(stages):
        if not isinstance(stage, dict):
            errors.append(f"stage_{index}_not_object")
            continue
        sid = stage.get("id")
        if not isinstance(sid, str) or not sid.strip():
            errors.append(f"stage_{index}_id_missing")
            continue
        if sid in by_id:
            errors.append(f"duplicate_stage_id:{sid}")
            continue
        by_id[sid] = (index, stage)
        if stage.get("status") not in STATUSES:
            errors.append(f"invalid_status:{sid}")
        if isinstance(stage.get("priority"), bool) or not isinstance(stage.get("priority"), int) or not 0 <= stage["priority"] <= 100:
            errors.append(f"invalid_priority:{sid}")
        if stage.get("risk") not in RISKS:
            errors.append(f"invalid_risk:{sid}")
        if not isinstance(stage.get("depends_on", []), list):
            errors.append(f"invalid_dependencies:{sid}")

    for sid, (_, stage) in by_id.items():
        for dep in stage.get("depends_on", []):
            if dep not in by_id:
                errors.append(f"unknown_dependency:{sid}:{dep}")

    # Detect cycles independently of input ordering.
    visiting, visited = set(), set()
    def visit(sid):
        if sid in visiting:
            errors.append(f"dependency_cycle:{sid}")
            return
        if sid in visited or sid not in by_id:
            return
        visiting.add(sid)
        for dep in by_id[sid][1].get("depends_on", []):
            if dep in by_id:
                visit(dep)
        visiting.remove(sid)
        visited.add(sid)
    for sid in by_id:
        visit(sid)

    if errors:
        return {
            "status": "not_ready", "operation_id": operation_id,
            "recommended_next_stage": None, "errors": sorted(set(errors)),
            "execution_performed": False, "authorization_granted": False
        }

    completed = {sid for sid, (_, s) in by_id.items() if s["status"] == "completed"}
    blocked = []
    candidates = []
    for sid, (index, stage) in by_id.items():
        if stage["status"] != "pending":
            continue
        missing = [dep for dep in stage.get("depends_on", []) if dep not in completed]
        if missing:
            blocked.append({"stage_id": sid, "reason": "dependencies_not_completed", "dependencies": sorted(missing)})
        elif stage.get("evidence_required", True) and not stage.get("evidence_refs"):
            blocked.append({"stage_id": sid, "reason": "required_evidence_missing", "dependencies": []})
        else:
            candidates.append((stage["priority"], index, sid, stage))

    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    if not candidates:
        status = "no_actionable_next_stage"
        recommendation = None
        reasoning = "No pending stage currently satisfies dependency and evidence requirements."
        handoff = []
    else:
        _, _, sid, stage = candidates[0]
        recommendation = {"id": sid, "title": stage.get("title", sid), "priority": stage["priority"], "risk": stage["risk"]}
        reasoning = (
            "Selected as the highest-priority pending stage whose dependencies are completed "
            "and whose required evidence references are present."
        )
        handoff = ["revalidate current state immediately before hand-off", "obtain a fresh operation-bound FSA #1011 authorization decision before any execution"]
        if stage["risk"] in {"high", "critical"} or stage.get("human_review_required", False):
            handoff.insert(0, "obtain human review and approval")
        decision = payload.get("authorization_decision") or {}
        if decision.get("decision") == "allow" and decision.get("operation_id") == operation_id and decision.get("stage_id") == sid:
            auth_state = "operation_and_stage_bound_allow_observed_not_granted_by_this_engine"
        else:
            auth_state = "authorization_required_or_unverified"
        status = "recommendation_ready"
        if auth_state != "operation_and_stage_bound_allow_observed_not_granted_by_this_engine":
            handoff.append("authorization is not established by this recommendation")
    return {
        "status": status, "operation_id": operation_id,
        "recommended_next_stage": recommendation, "reasoning": reasoning,
        "blocked_stages": sorted(blocked, key=lambda item: item["stage_id"]),
        "authorization_state": auth_state if recommendation else "not_applicable",
        "handoff_requirements": handoff,
        "execution_performed": False, "authorization_granted": False,
        "provider_mutations_performed": False
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON input file; defaults to stdin")
    args = parser.parse_args()
    try:
        raw = Path(args.input).read_text(encoding="utf-8") if args.input else sys.stdin.read()
        result = evaluate(json.loads(raw))
    except (OSError, json.JSONDecodeError) as exc:
        result = {"status": "not_ready", "recommended_next_stage": None, "errors": [str(exc)],
                  "execution_performed": False, "authorization_granted": False}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] in {"recommendation_ready", "no_actionable_next_stage"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
