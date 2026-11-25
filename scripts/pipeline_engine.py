"""Provider-neutral, plan-only pipeline DAG validation and admission helpers."""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime
from typing import Any

from fail_closed_engine import evaluate_transition


def plan_pipeline(pipeline: dict[str, Any]) -> dict[str, Any]:
    """Validate a pipeline and return deterministic topological order; never execute stages."""
    if not isinstance(pipeline, dict) or not isinstance(pipeline.get("stages"), list) or not pipeline["stages"]:
        return {"status": "blocked", "order": [], "findings": [{"code": "invalid_pipeline"}]}
    stages = pipeline["stages"]
    by_id: dict[str, dict[str, Any]] = {}
    findings: list[dict[str, str]] = []
    for stage in stages:
        if not isinstance(stage, dict):
            findings.append({"code": "invalid_stage", "detail": "Every stage must be a mapping."})
            continue
        stage_id = stage.get("id")
        if not isinstance(stage_id, str) or not stage_id.strip() or stage_id != stage_id.strip():
            findings.append({"code": "invalid_stage_id", "detail": "Every stage needs a non-empty id."})
            continue
        if stage_id in by_id:
            findings.append({"code": "duplicate_stage_id", "detail": f"Duplicate stage id: {stage_id}"})
        else:
            by_id[stage_id] = stage
    edges: dict[str, set[str]] = defaultdict(set)
    indegree = {key: 0 for key in by_id}
    for stage_id, stage in by_id.items():
        dependencies = stage.get("depends_on", [])
        if (not isinstance(dependencies, list) or any(not isinstance(x, str) or not x or x != x.strip() for x in dependencies)
                or len(set(dependencies)) != len(dependencies)):
            findings.append({"code": "invalid_dependencies", "detail": f"Stage {stage_id} has invalid depends_on."})
            continue
        for dependency in sorted(set(dependencies)):
            if dependency not in by_id:
                findings.append({"code": "unknown_dependency", "detail": f"Stage {stage_id} depends on unknown stage {dependency}."})
            elif stage_id not in edges[dependency]:
                edges[dependency].add(stage_id)
                indegree[stage_id] += 1
    ready = deque(sorted(key for key, degree in indegree.items() if degree == 0))
    order: list[str] = []
    while ready:
        current = ready.popleft()
        order.append(current)
        for child in sorted(edges[current]):
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
        ready = deque(sorted(ready))
    if len(order) != len(by_id):
        findings.append({"code": "dependency_cycle", "detail": "Pipeline dependencies contain a cycle."})
    status = "blocked" if findings else "planned"
    return {"status": status, "order": order if status == "planned" else [], "findings": findings,
            "execution": "none_plan_only", "stage_count": len(by_id)}


def admit_stage(policy: dict[str, Any], evidence: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    """Return an admission decision for one consequential stage transition."""
    return evaluate_transition(policy, evidence, now=now)
