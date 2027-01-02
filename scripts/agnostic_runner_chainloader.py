"""ARCE offline runner-chain planner; deliberately has no execution adapters."""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

QUAL = {"declared_only": 0, "observed": 1, "smoke_tested": 2,
        "isolated_workload_qualified": 3, "disposable_vm_qualified": 4}
SECRET_PARTS = ("token", "secret", "password", "credential", "private_key", "authorization_header")
ID = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
SHA = re.compile(r"^[0-9a-f]{40,64}$")
MAX_STAGES, MAX_FANOUT, MAX_ATTEMPTS = 64, 16, 3


class PlanError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def reject_secrets(value, path="$"):
    if isinstance(value, dict):
        for key, child in value.items():
            if any(part in str(key).lower() for part in SECRET_PARTS):
                raise PlanError(f"secret-bearing field prohibited at {path}.{key}")
            reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            reject_secrets(child, f"{path}[{i}]")


def timestamp(value, field):
    if not isinstance(value, str):
        raise PlanError(f"{field} must be timezone-aware RFC 3339")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PlanError(f"{field} must be timezone-aware RFC 3339") from exc
    if parsed.tzinfo is None:
        raise PlanError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def require(value, field, pattern=None):
    if not isinstance(value, str) or not value.strip() or (pattern and not pattern.fullmatch(value)):
        raise PlanError(f"{field} is invalid")
    return value


def topological(stages):
    by_id = {}
    for stage in stages:
        if not isinstance(stage, dict):
            raise PlanError("each stage must be an object")
        sid = require(stage.get("id"), "stage.id", ID)
        if sid in by_id:
            raise PlanError(f"duplicate stage id: {sid}")
        by_id[sid] = stage
    degree = {sid: 0 for sid in by_id}
    children = {sid: [] for sid in by_id}
    for sid, stage in by_id.items():
        deps = stage.get("depends_on")
        if not isinstance(deps, list) or any(not isinstance(x, str) for x in deps):
            raise PlanError(f"{sid}.depends_on must be a string array")
        if len(deps) != len(set(deps)):
            raise PlanError(f"{sid} has duplicate dependencies")
        for dep in deps:
            if dep not in by_id:
                raise PlanError(f"{sid} depends on unknown stage {dep}")
            if dep == sid:
                raise PlanError(f"{sid} cannot depend on itself")
            degree[sid] += 1
            children[dep].append(sid)
    if any(len(v) > MAX_FANOUT for v in children.values()):
        raise PlanError(f"stage fan-out exceeds {MAX_FANOUT}")
    ready = sorted(sid for sid, n in degree.items() if n == 0)
    ordered = []
    while ready:
        sid = ready.pop(0)
        ordered.append(by_id[sid])
        for child in sorted(children[sid]):
            degree[child] -= 1
            if degree[child] == 0:
                ready.append(child)
                ready.sort()
    if len(ordered) != len(by_id):
        raise PlanError("dependency cycle detected")
    return ordered


def eligibility(stage, profile, evaluated):
    reasons = []
    if profile.get("evidence_status") != "verified":
        reasons.append("qualification_evidence_not_verified")
    if profile.get("health") != "healthy":
        reasons.append("runner_not_healthy")
    if profile.get("contaminated") is not False:
        reasons.append("runner_contaminated_or_unknown")
    q = profile.get("qualification")
    if not isinstance(q, str) or q not in QUAL:
        reasons.append("qualification_unknown")
    elif QUAL[q] < QUAL[stage["minimum_qualification"]]:
        reasons.append("qualification_below_requirement")
    try:
        observed = timestamp(profile.get("observed_at"), "observed_at")
        until = timestamp(profile.get("valid_until"), "valid_until")
        if observed > evaluated or until < evaluated or until <= observed:
            reasons.append("qualification_evidence_stale_or_out_of_window")
    except PlanError:
        reasons.append("qualification_evidence_timestamp_invalid")
    caps = profile.get("capabilities")
    if (not isinstance(caps, list)
            or any(not isinstance(x, str) for x in caps)
            or not set(stage["required_capabilities"]).issubset(set(caps))):
        reasons.append("required_capability_missing")
    if stage["allowed_profiles"] and profile["profile_id"] not in stage["allowed_profiles"]:
        reasons.append("profile_not_operator_allowlisted")
    workloads = profile.get("workload_classes")
    if (not isinstance(workloads, list)
            or any(not isinstance(x, str) for x in workloads)
            or stage["workload_class"] not in workloads):
        reasons.append("workload_class_not_qualified")
    return sorted(set(reasons))


def build_plan(doc):
    if not isinstance(doc, dict):
        raise PlanError("input must be an object")
    reject_secrets(doc)
    top = {"schema_version", "operation_id", "source", "evaluation_time", "stages", "runner_profiles"}
    if set(doc) != top or doc.get("schema_version") != "arce.input.v1":
        raise PlanError("unexpected fields or unsupported schema_version")
    operation = require(doc["operation_id"], "operation_id", ID)
    source = doc["source"]
    if not isinstance(source, dict) or set(source) != {"repository", "commit_sha", "tree_sha"}:
        raise PlanError("source requires repository, commit_sha, tree_sha")
    require(source["repository"], "source.repository")
    require(source["commit_sha"], "source.commit_sha", SHA)
    require(source["tree_sha"], "source.tree_sha", SHA)
    evaluated = timestamp(doc["evaluation_time"], "evaluation_time")
    stages, profiles = doc["stages"], doc["runner_profiles"]
    if not isinstance(stages, list) or not 1 <= len(stages) <= MAX_STAGES:
        raise PlanError(f"stages must contain 1..{MAX_STAGES} entries")
    if not isinstance(profiles, list) or len(profiles) > 256:
        raise PlanError("runner_profiles must contain at most 256 entries")
    profile_fields = {"profile_id", "evidence_status", "health", "contaminated",
                      "qualification", "observed_at", "valid_until", "capabilities",
                      "workload_classes"}
    for p in profiles:
        if not isinstance(p, dict) or set(p) != profile_fields:
            raise PlanError("each runner profile must have exactly the schema-defined fields")
        require(p.get("profile_id"), "profile_id", ID)
        if (not isinstance(p["evidence_status"], str)
                or p["evidence_status"] not in {"declared", "observed", "verified", "stale", "unknown"}):
            raise PlanError("profile evidence_status is invalid")
        if (not isinstance(p["health"], str)
                or p["health"] not in {"healthy", "degraded", "offline", "unknown"}):
            raise PlanError("profile health is invalid")
        if p["contaminated"] is not None and type(p["contaminated"]) is not bool:
            raise PlanError("profile contaminated must be boolean or null")
        if not isinstance(p["qualification"], str) or p["qualification"] not in QUAL:
            raise PlanError("profile qualification is invalid")
        for field in ("capabilities", "workload_classes"):
            values = p[field]
            if (not isinstance(values, list)
                    or any(not isinstance(x, str) for x in values)
                    or len(values) != len(set(values))):
                raise PlanError(f"profile {field} must be a unique string array")
    if len({p["profile_id"] for p in profiles}) != len(profiles):
        raise PlanError("duplicate runner profile id")
    ordered = topological(stages)
    stage_plans = []
    allowed = {"id", "depends_on", "required_capabilities", "minimum_qualification",
               "allowed_profiles", "workload_class", "timeout_seconds", "max_attempts",
               "retry_safe", "idempotency_key"}
    for s in ordered:
        if set(s) != allowed:
            raise PlanError(f"{s['id']} has missing or unexpected fields")
        caps, allow = s["required_capabilities"], s["allowed_profiles"]
        if not isinstance(caps, list) or any(not isinstance(x, str) or not x for x in caps) or len(caps) != len(set(caps)):
            raise PlanError(f"{s['id']}.required_capabilities is invalid")
        if not isinstance(allow, list) or any(not isinstance(x, str) for x in allow) or len(allow) != len(set(allow)):
            raise PlanError(f"{s['id']}.allowed_profiles is invalid")
        if (not isinstance(s["minimum_qualification"], str)
                or s["minimum_qualification"] not in QUAL):
            raise PlanError(f"{s['id']}.minimum_qualification is unsupported")
        require(s["workload_class"], f"{s['id']}.workload_class", ID)
        if type(s["timeout_seconds"]) is not int or not 1 <= s["timeout_seconds"] <= 86400:
            raise PlanError(f"{s['id']}.timeout_seconds must be 1..86400")
        attempts = s["max_attempts"]
        if type(attempts) is not int or not 1 <= attempts <= MAX_ATTEMPTS:
            raise PlanError(f"{s['id']}.max_attempts must be 1..{MAX_ATTEMPTS}")
        if type(s["retry_safe"]) is not bool:
            raise PlanError(f"{s['id']}.retry_safe must be boolean")
        key = s["idempotency_key"]
        if attempts > 1 and (s["retry_safe"] is not True or not isinstance(key, str) or not key.strip()):
            raise PlanError(f"{s['id']} retries require retry_safe and idempotency_key")
        normalized = dict(s)
        normalized["required_capabilities"] = sorted(caps)
        normalized["allowed_profiles"] = sorted(allow)
        eligible, rejected = [], []
        for p in sorted(profiles, key=lambda x: x["profile_id"]):
            reasons = eligibility(normalized, p, evaluated)
            if reasons:
                rejected.append({"profile_id": p["profile_id"], "reasons": reasons})
            else:
                eligible.append(p["profile_id"])
        stage_plans.append({
            "stage_id": s["id"], "depends_on": sorted(s["depends_on"]),
            "eligible_profiles": eligible, "rejected_profiles": rejected,
            "selected_profile": eligible[0] if eligible else None,
            "placement_status": "candidate_available" if eligible else "blocked_no_qualified_runner",
            "authorization_status": "not_evaluated", "execution_status": "not_started",
            "timeout_seconds": s["timeout_seconds"], "max_attempts": attempts})
    core = {
        "schema_version": "arce.plan.v1", "operation_id": operation, "source": source,
        "evaluation_time": doc["evaluation_time"], "execution_enabled": False,
        "provider_calls_enabled": False, "workflow_dispatch_enabled": False,
        "runner_launch_enabled": False, "stages": stage_plans,
        "chain_status": "blocked" if any(x["selected_profile"] is None for x in stage_plans) else "planned",
        "limitations": [
            "Planning only: no runner is invoked and no workflow is dispatched.",
            "Runner-profile claims are supplied input and are not authenticated by this planner.",
            "Authorization is not evaluated; #1011 remains the sole authority.",
            "No live hand-off, checkpoint, artifact transfer, retry, cancellation, or cleanup exists."]}
    return {**core, "plan_digest": hashlib.sha256(canonical(core)).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(build_plan(json.loads(args.input.read_text(encoding="utf-8"))),
                         indent=2, sort_keys=True))
        return 0
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(f"arce: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
