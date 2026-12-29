#!/usr/bin/env python3
"""Offline, deterministic, provider-neutral checkpoint and merge-window planner.

Consumes caller-supplied immutable observations. No provider clients, network,
subprocesses, repository writers, merge APIs, queues, or dispatchers are used.
Eligibility is advisory and never constitutes mutation authorization.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from typing import Any

VERSION = "0.1.0"
CHECKPOINT_TYPES = {"baseline", "pre_window", "mid_window", "milestone_gate", "post_window", "recovery"}
WINDOW_STATES = {"proposed", "planned", "ready", "open", "paused", "closing", "closed", "blocked", "cancelled", "reconciliation_required"}
TRANSITIONS = {
    "proposed": {"planned", "blocked", "cancelled"},
    "planned": {"ready", "blocked", "cancelled"},
    "ready": {"open", "blocked", "cancelled"},
    "open": {"paused", "closing", "blocked", "cancelled"},
    "paused": {"open", "closing", "blocked", "cancelled"},
    "closing": {"closed", "reconciliation_required", "blocked"},
    "reconciliation_required": {"closed", "blocked"},
    "closed": set(), "blocked": set(), "cancelled": set(),
}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} is not a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _schema_timestamp(value: Any, field: str) -> None:
    """Enforce the checkpoint schema's RFC 3339 date-time format."""
    if not isinstance(value, str) or not re.fullmatch(
        r"\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d+)?(?:Z|[+-]\\d{2}:\\d{2})",
        value,
    ):
        raise ValueError(f"{field} must be an RFC 3339 date-time")
    _timestamp(value, field)


def capture_checkpoint(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Validate the complete Draft 2020-12 checkpoint contract and digest it."""
    if not isinstance(snapshot, dict):
        raise ValueError("checkpoint snapshot must be an object")

    allowed = {
        "schema_version", "checkpoint_id", "checkpoint_type", "scope",
        "captured_at", "source_revision", "source_revisions", "evidence_refs",
        "completeness", "checkpoint_digest", "engine_version", "read_only",
    }
    extra = sorted(set(snapshot) - allowed)
    if extra:
        raise ValueError("checkpoint contains unsupported properties: " + ",".join(extra))

    required = (
        "schema_version", "checkpoint_id", "checkpoint_type", "scope",
        "captured_at", "source_revision", "source_revisions", "evidence_refs",
        "completeness",
    )
    missing = [key for key in required if key not in snapshot]
    if missing:
        raise ValueError("checkpoint missing: " + ",".join(missing))
    if snapshot["schema_version"] != "1.0":
        raise ValueError("unsupported checkpoint schema_version")
    checkpoint_id = snapshot["checkpoint_id"]
    if not _nonempty(checkpoint_id) or len(checkpoint_id) > 200:
        raise ValueError("checkpoint_id must contain 1 to 200 non-whitespace characters")
    if snapshot["checkpoint_type"] not in CHECKPOINT_TYPES:
        raise ValueError("unsupported checkpoint_type")
    if not isinstance(snapshot["scope"], dict) or not snapshot["scope"]:
        raise ValueError("scope must be a non-empty object")
    _schema_timestamp(snapshot["captured_at"], "captured_at")
    if not _nonempty(snapshot["source_revision"]):
        raise ValueError("source_revision must be non-empty")

    source_revisions = snapshot["source_revisions"]
    if not isinstance(source_revisions, list) or not source_revisions:
        raise ValueError("source_revisions must be a non-empty array")
    for index, item in enumerate(source_revisions):
        field = f"source_revisions[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{field} must be an object")
        if set(item) - {"source_id", "revision", "observed_at"}:
            raise ValueError(f"{field} contains unsupported properties")
        if not _nonempty(item.get("source_id")) or not _nonempty(item.get("revision")):
            raise ValueError(f"{field} requires non-empty source_id and revision")
        if "observed_at" in item:
            _schema_timestamp(item["observed_at"], f"{field}.observed_at")

    evidence_refs = snapshot["evidence_refs"]
    if not isinstance(evidence_refs, list) or not evidence_refs:
        raise ValueError("evidence_refs must be a non-empty array")
    for index, item in enumerate(evidence_refs):
        field = f"evidence_refs[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{field} must be an object")
        if set(item) - {"evidence_id", "owner", "revision", "digest"}:
            raise ValueError(f"{field} contains unsupported properties")
        if not all(_nonempty(item.get(key)) for key in ("evidence_id", "owner", "revision")):
            raise ValueError(f"{field} requires non-empty evidence_id, owner, and revision")
        if "digest" in item and not _valid_sha256(item["digest"]):
            raise ValueError(f"{field}.digest must be a sha256 digest")

    if snapshot["completeness"] not in ("complete", "partial", "unknown"):
        raise ValueError("unsupported checkpoint completeness")
    if snapshot["completeness"] != "complete":
        raise ValueError("checkpoint evidence is incomplete; fail closed")
    if "checkpoint_digest" in snapshot and not _valid_sha256(snapshot["checkpoint_digest"]):
        raise ValueError("checkpoint_digest must match ^sha256:[a-f0-9]{64}$")
    if "engine_version" in snapshot and not isinstance(snapshot["engine_version"], str):
        raise ValueError("engine_version must be a string")
    if "read_only" in snapshot and snapshot["read_only"] is not True:
        raise ValueError("read_only must be true")

    payload = dict(snapshot)
    supplied = payload.pop("checkpoint_digest", None)
    payload.pop("engine_version", None)
    payload.pop("read_only", None)
    calculated = digest(payload)
    if supplied is not None and supplied != calculated:
        raise ValueError("checkpoint digest mismatch; snapshot is not immutable")
    payload["checkpoint_digest"] = calculated
    payload["engine_version"] = VERSION
    payload["read_only"] = True
    return payload

def _candidate_reasons(candidate: dict[str, Any], request: dict[str, Any], evaluation_time: datetime) -> tuple[str, list[str]]:
    blockers: list[str] = []
    unknowns: list[str] = []
    required = ("candidate_id", "provider_id", "repository_id", "change_id", "head_sha", "base_sha", "target_ref", "admitted_at", "observed_at", "evidence_revision", "checks_status", "review_status", "mergeability", "dependency_status", "policy_status", "milestone_status", "milestone_evidence_revision")
    for field in required:
        if candidate.get(field) is None or candidate.get(field) == "":
            unknowns.append("missing:" + field)
    for field in ("admitted_at", "observed_at"):
        if candidate.get(field):
            try:
                _timestamp(candidate[field], field)
            except ValueError:
                unknowns.append("invalid:" + field)
    if unknowns:
        return "unknown", sorted(set(unknowns))
    observed = _timestamp(candidate["observed_at"], "observed_at")
    age = (evaluation_time - observed).total_seconds()
    max_age = request.get("policy", {}).get("max_evidence_age_seconds", 3600)
    if not isinstance(max_age, int) or isinstance(max_age, bool) or max_age < 0:
        return "unknown", ["invalid:max_evidence_age_seconds"]
    if age < 0 or age > max_age:
        return "stale", ["evidence_stale"]
    window = request["window"]
    if _timestamp(candidate["admitted_at"], "admitted_at") > _timestamp(window["admission_cutoff"], "admission_cutoff"):
        return "deferred", ["after_admission_cutoff"]
    if candidate["checks_status"] != "success":
        blockers.append("required_checks_not_success")
    if candidate["review_status"] != "approved":
        blockers.append("required_review_not_approved")
    if candidate["mergeability"] != "mergeable":
        blockers.append("mergeability_not_confirmed")
    if candidate["dependency_status"] != "satisfied":
        blockers.append("dependencies_not_satisfied")
    if candidate["policy_status"] != "clear":
        blockers.append("policy_not_clear")
    if blockers:
        return "blocked", sorted(blockers)
    if candidate.get("milestone_status") == "conditional":
        return "conditionally_eligible", ["milestone_evidence_conditional"]
    if candidate.get("milestone_status") != "satisfied":
        return "blocked", ["milestone_criteria_not_satisfied"]
    return "eligible", []


def _topological_order(candidates: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    by_id = {item["candidate_id"]: item for item in candidates}
    if len(by_id) != len(candidates):
        raise ValueError("candidate_id values must be unique")
    indegree = {key: 0 for key in by_id}
    children = {key: [] for key in by_id}
    unknown: list[str] = []
    for key, item in by_id.items():
        deps = item.get("depends_on", [])
        if not isinstance(deps, list):
            unknown.append("invalid_dependencies:" + key)
            continue
        for dep in deps:
            if not _nonempty(dep):
                unknown.append("invalid_dependency:" + key)
                continue
            if dep not in by_id:
                unknown.append("missing_dependency:" + key + ":" + str(dep))
                continue
            indegree[key] += 1
            children[dep].append(key)
    ready = sorted(key for key, degree in indegree.items() if degree == 0)
    order: list[str] = []
    while ready:
        current = ready.pop(0)
        order.append(current)
        for child in sorted(children[current]):
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
                ready.sort()
    if len(order) != len(by_id):
        unknown.append("dependency_cycle")
    return order, sorted(set(unknown))


def plan_window(request: dict[str, Any]) -> dict[str, Any]:
    """Build a deterministic, advisory-only plan from a supplied evidence bundle."""
    if not isinstance(request, dict):
        raise ValueError("request must be an object")
    for field in ("plan_id", "policy", "window", "checkpoint", "candidates", "evaluation_time", "source_revision"):
        if field not in request:
            raise ValueError("request missing: " + field)
    checkpoint = request["checkpoint"]
    if not isinstance(checkpoint, dict) or not _nonempty(checkpoint.get("checkpoint_digest")):
        raise ValueError("a captured checkpoint with digest is required")
    if not isinstance(request["window"], dict):
        raise ValueError("window must be an object")
    window = request["window"]
    for field in ("window_id", "admission_cutoff", "capacity", "start_condition", "end_condition", "stop_conditions", "milestone_refs"):
        if field not in window:
            raise ValueError("window missing: " + field)
    if not _nonempty(window["start_condition"]) or not _nonempty(window["end_condition"]):
        raise ValueError("window start_condition and end_condition must be explicit")
    if not isinstance(window["stop_conditions"], list) or not window["stop_conditions"] or any(not _nonempty(x) for x in window["stop_conditions"]):
        raise ValueError("window stop_conditions must be a non-empty list")
    milestones = window["milestone_refs"]
    if not isinstance(milestones, list) or not milestones:
        raise ValueError("window must reference at least one canonical milestone")
    for milestone in milestones:
        if not isinstance(milestone, dict) or not all(_nonempty(milestone.get(key)) for key in ("milestone_id", "milestone_revision", "criteria_revision")):
            raise ValueError("each milestone reference must bind canonical milestone and criteria revisions")
    if not _nonempty(request["plan_id"]) or not _nonempty(window["window_id"]):
        raise ValueError("plan and window IDs must be non-empty")
    if not _nonempty(request["source_revision"]):
        raise ValueError("source_revision must identify the exact planning source revision")
    if not isinstance(request["policy"], dict) or not _nonempty(request["policy"].get("version")):
        raise ValueError("policy.version must be non-empty")
    checkpoint_digest = checkpoint["checkpoint_digest"]
    if not isinstance(checkpoint_digest, str) or not checkpoint_digest.startswith("sha256:") or len(checkpoint_digest) != 71:
        raise ValueError("checkpoint_digest must be a SHA-256 digest")
    _timestamp(window["admission_cutoff"], "admission_cutoff")
    evaluation_time = _timestamp(request["evaluation_time"], "evaluation_time")
    capacity = window["capacity"]
    if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity < 0:
        raise ValueError("capacity must be a non-negative integer")
    candidates = request["candidates"]
    if not isinstance(candidates, list) or any(not isinstance(x, dict) or not _nonempty(x.get("candidate_id")) for x in candidates):
        raise ValueError("candidates must be an array of objects with candidate_id")
    order, graph_unknowns = _topological_order(candidates)
    evaluations = []
    for item in candidates:
        status, reasons = _candidate_reasons(item, request, evaluation_time)
        evaluations.append({
            "candidate_id": item["candidate_id"], "status": status, "reasons": reasons,
            "identity": {"provider_id": item.get("provider_id"), "repository_id": item.get("repository_id"),
                         "change_id": item.get("change_id"), "head_sha": item.get("head_sha"),
                         "base_sha": item.get("base_sha"), "target_ref": item.get("target_ref"),
                         "evidence_revision": item.get("evidence_revision"),
                         "admitted_at": item.get("admitted_at"), "observed_at": item.get("observed_at"),
                         "depends_on": item.get("depends_on", []),
                         "evidence_digest": digest(item)},
        })
    by_eval = {item["candidate_id"]: item for item in evaluations}
    for finding in graph_unknowns:
        parts = finding.split(":")
        if len(parts) > 1 and parts[1] in by_eval:
            by_eval[parts[1]]["status"] = "blocked"
            by_eval[parts[1]]["reasons"] = sorted(set(by_eval[parts[1]]["reasons"] + [finding]))
        elif finding == "dependency_cycle":
            for item in evaluations:
                if item["status"] in ("eligible", "conditionally_eligible"):
                    item["status"] = "blocked"
                    item["reasons"] = ["dependency_cycle"]
    # A candidate cannot be admitted while one of its in-plan dependencies is blocked.
    by_candidate = {item["candidate_id"]: item for item in candidates}
    for key in order:
        for dep in by_candidate[key].get("depends_on", []):
            if dep in by_eval and by_eval[dep]["status"] not in ("eligible", "conditionally_eligible"):
                by_eval[key]["status"] = "blocked"
                by_eval[key]["reasons"] = sorted(set(by_eval[key]["reasons"] + ["dependency_candidate_not_eligible:" + dep]))
    eligible_order = [key for key in order if by_eval[key]["status"] in ("eligible", "conditionally_eligible")]
    admitted: list[str] = []
    for key in eligible_order:
        if len(admitted) < capacity:
            admitted.append(key)
        else:
            by_eval[key]["status"] = "deferred"
            by_eval[key]["reasons"] = ["window_capacity_exceeded"]
    admitted_set = set(admitted)
    payload = {
        "schema_version": "1.0", "engine_version": VERSION, "plan_id": request["plan_id"],
        "window": dict(window), "checkpoint_digest": checkpoint["checkpoint_digest"],
        "source_revision": request.get("source_revision"), "policy_version": request["policy"].get("version"),
        "evaluation_time": request["evaluation_time"], "dependency_order": order,
        "admitted_candidate_ids": [key for key in order if key in admitted_set],
        "candidate_evaluations": sorted(evaluations, key=lambda x: x["candidate_id"]),
        "findings": graph_unknowns, "read_only": True, "authorization_granted": False,
        "merge_execution_enabled": False, "dispatch_enabled": False,
    }
    payload["plan_digest"] = digest(payload)
    return payload


def transition_window(current: str, target: str, reason: str | None = None) -> dict[str, Any]:
    """Validate one lifecycle transition; this records no event or external state."""
    if current not in WINDOW_STATES or target not in WINDOW_STATES:
        raise ValueError("unknown window state")
    if target not in TRANSITIONS[current]:
        raise ValueError(f"invalid window transition: {current}->{target}")
    if target in ("blocked", "cancelled", "reconciliation_required") and not _nonempty(reason):
        raise ValueError("a reason is required for terminal/safety transitions")
    return {"schema_version": "1.0", "from_state": current, "to_state": target, "reason": reason,
            "read_only": True, "authorization_granted": False}


def _valid_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 71
        and value.startswith("sha256:")
        and all(char in "0123456789abcdef" for char in value[7:])
    )


def _observation_matches_identity(item: dict[str, Any], identity: dict[str, Any]) -> bool:
    """Require independent evidence to identify the exact planned change and refs."""
    expected_fields = {
        "provider_id": "provider_id",
        "repository_id": "repository_id",
        "change_id": "change_id",
        "candidate_head_sha": "head_sha",
        "base_sha": "base_sha",
        "target_ref": "target_ref",
    }
    return all(
        _nonempty(identity.get(expected))
        and _nonempty(item.get(observed))
        and item.get(observed) == identity.get(expected)
        for observed, expected in expected_fields.items()
    )


def reconcile_window(plan: dict[str, Any], post_checkpoint: dict[str, Any], observations: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify observations only when checkpoint and exact candidate identity verify."""
    if not isinstance(plan, dict) or not _nonempty(plan.get("plan_digest")):
        raise ValueError("a digested plan is required")
    plan_payload = dict(plan)
    supplied_plan_digest = plan_payload.pop("plan_digest", None)
    if digest(plan_payload) != supplied_plan_digest:
        raise ValueError("plan digest mismatch; reconciliation input is not the planned revision")

    if not isinstance(post_checkpoint, dict):
        raise ValueError("a complete post-window checkpoint object is required")
    supplied_checkpoint_digest = post_checkpoint.get("checkpoint_digest")
    if not _valid_sha256(supplied_checkpoint_digest):
        raise ValueError("post-window checkpoint requires a valid sha256 checkpoint_digest")
    try:
        verified_checkpoint = capture_checkpoint(post_checkpoint)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"post-window checkpoint is invalid: {exc}") from exc
    if verified_checkpoint.get("checkpoint_type") != "post_window":
        raise ValueError("reconciliation requires checkpoint_type post_window")
    if verified_checkpoint["checkpoint_digest"] != supplied_checkpoint_digest:
        raise ValueError("post-window checkpoint digest mismatch")

    if not isinstance(observations, list):
        raise ValueError("observations must be an array")
    by_id: dict[str, dict[str, Any]] = {}
    for item in observations:
        if not isinstance(item, dict) or not _nonempty(item.get("candidate_id")):
            raise ValueError("each observation requires candidate_id")
        if item["candidate_id"] in by_id:
            raise ValueError("duplicate reconciliation observation")
        by_id[item["candidate_id"]] = item

    evaluations = plan.get("candidate_evaluations")
    admitted = plan.get("admitted_candidate_ids")
    if not isinstance(evaluations, list) or not isinstance(admitted, list):
        raise ValueError("plan requires candidate evaluations and admitted candidate IDs")
    expected: dict[str, dict[str, Any]] = {}
    for evaluation in evaluations:
        if not isinstance(evaluation, dict) or not _nonempty(evaluation.get("candidate_id")) or not isinstance(evaluation.get("identity"), dict):
            raise ValueError("plan candidate evaluation lacks exact identity")
        expected[evaluation["candidate_id"]] = evaluation["identity"]

    results = []
    for candidate_id in admitted:
        if not _nonempty(candidate_id):
            raise ValueError("admitted candidate IDs must be non-empty")
        item = by_id.get(candidate_id)
        identity = expected.get(candidate_id)
        if item is None:
            status, reasons = "ambiguous", ["post_window_observation_missing"]
        elif identity is None or not _observation_matches_identity(item, identity):
            status, reasons = "ambiguous", ["planned_candidate_identity_missing_or_mismatched"]
        elif item.get("independently_verified") is not True:
            status, reasons = "ambiguous", ["candidate_identity_not_independently_verified"]
        elif sum((
            item.get("merge_observed") is True,
            item.get("merge_observed") is False,
            item.get("partial_application") is True,
            item.get("failed") is True,
            item.get("external_change") is True,
            item.get("unverifiable") is True,
        )) != 1:
            status, reasons = "ambiguous", ["reconciliation_outcome_missing_or_contradictory"]
        elif item.get("merge_observed") is True:
            resulting_head = item.get("resulting_head_sha")
            if not (
                isinstance(resulting_head, str)
                and len(resulting_head) in (40, 64)
                and all(char in "0123456789abcdef" for char in resulting_head)
            ):
                status, reasons = "ambiguous", ["resulting_head_sha_missing_or_invalid"]
            else:
                status, reasons = "merged_verified", []
        elif item.get("partial_application") is True:
            status, reasons = "partially_applied", ["partial_application_independently_verified"]
        elif item.get("failed") is True:
            status, reasons = "failed", ["failure_independently_verified"]
        elif item.get("merge_observed") is False:
            status, reasons = "not_merged_verified", []
        elif item.get("external_change") is True:
            status, reasons = "externally_changed", ["external_writer_independently_verified"]
        elif item.get("unverifiable") is True:
            status, reasons = "unverifiable", ["outcome_unverifiable_identity_verified"]
        else:
            status, reasons = "ambiguous", ["merge_outcome_not_independently_verified"]
        results.append({"candidate_id": candidate_id, "status": status, "reasons": reasons})
    return {
        "schema_version": "1.0", "engine_version": VERSION, "plan_digest": plan["plan_digest"],
        "pre_checkpoint_digest": plan["checkpoint_digest"], "post_checkpoint_digest": verified_checkpoint["checkpoint_digest"],
        "candidate_results": results, "milestone_completion_asserted": False, "read_only": True,
        "authorization_granted": False, "merge_execution_enabled": False, "dispatch_enabled": False,
    }

def analyze(payload: dict[str, Any]) -> dict[str, Any]:
    """CLI dispatcher for deterministic offline operations."""
    operation = payload.get("operation")
    if operation == "capture_checkpoint":
        return capture_checkpoint(payload.get("snapshot"))
    if operation == "plan_window":
        return plan_window(payload.get("request"))
    if operation == "transition_window":
        return transition_window(payload.get("current"), payload.get("target"), payload.get("reason"))
    if operation == "reconcile_window":
        return reconcile_window(payload.get("plan"), payload.get("post_checkpoint"), payload.get("observations"))
    raise ValueError("operation must be capture_checkpoint, plan_window, transition_window, or reconcile_window")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        print(json.dumps(analyze(payload), indent=2, sort_keys=True))
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc), "read_only": True}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
