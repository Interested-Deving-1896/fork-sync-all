#!/usr/bin/env python3
"""Offline-only, provider-neutral quarantine assessment and lifecycle planner.

No network, credential, provider adapter, or writer dependency exists here.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ContractError(ValueError):
    """Input contract is malformed or ambiguous."""


def _canonical_digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ContractError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ContractError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _required_string(obj: dict[str, Any], key: str, prefix: str = "") -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{prefix}{key} is required")
    return value


def _subject_identity(subject: dict[str, Any]) -> dict[str, str]:
    if not isinstance(subject, dict):
        raise ContractError("subject must be an object")
    keys = ("kind", "provider", "host", "namespace", "resource_id", "revision")
    return {key: _required_string(subject, key, "subject.") for key in keys}


def _evidence(subject: dict[str, Any], now: datetime, max_age_seconds: int) -> tuple[list[str], list[str]]:
    evidence = subject.get("evidence")
    blockers: list[str] = []
    digests: list[str] = []
    if not isinstance(evidence, list) or not evidence:
        return [], ["no evidence records supplied"]
    revision = subject["subject"]["revision"]
    for index, item in enumerate(evidence):
        if not isinstance(item, dict):
            blockers.append(f"evidence[{index}] is not an object")
            continue
        for key in ("evidence_id", "digest", "source_revision", "observed_at"):
            if not isinstance(item.get(key), str) or not item[key]:
                blockers.append(f"evidence[{index}] missing {key}")
        digest = item.get("digest")
        valid_digest = isinstance(digest, str) and len(digest) == 64 and all(c in "0123456789abcdefABCDEF" for c in digest)
        if not valid_digest:
            blockers.append(f"evidence[{index}] digest is not a valid SHA-256 string")
        if item.get("verified") is not True:
            blockers.append(f"evidence[{index}] is not independently verified")
        if item.get("source_revision") != revision:
            blockers.append(f"evidence[{index}] does not bind to the exact subject revision")
        try:
            observed = _timestamp(item.get("observed_at"), f"evidence[{index}].observed_at")
            if (now - observed).total_seconds() > max_age_seconds:
                blockers.append(f"evidence[{index}] is stale")
            if observed > now:
                blockers.append(f"evidence[{index}] timestamp is in the future")
        except ContractError as exc:
            blockers.append(str(exc))
        if valid_digest:
            digests.append(digest.lower())
    return sorted(set(digests)), sorted(set(blockers))


def assess(subject: dict[str, Any], *, now: str, max_age_seconds: int = 3600) -> dict[str, Any]:
    """Agnostic Quarantine: deterministic evidence assessment and plan."""
    if not isinstance(subject, dict) or type(subject.get("schema_version")) is not int or subject["schema_version"] != 1:
        raise ContractError("subject schema_version must be integer 1")
    quarantine_id = _required_string(subject, "quarantine_id")
    identity = _subject_identity(subject.get("subject"))
    provider, policy = subject.get("provider"), subject.get("policy")
    if not isinstance(provider, dict) or not isinstance(policy, dict):
        raise ContractError("provider and policy must be objects")
    provider_id = _required_string(provider, "id", "provider.")
    capability_snapshot = _required_string(provider, "capability_snapshot_id", "provider.")
    capabilities, controls = provider.get("isolation_capabilities"), policy.get("required_controls")
    if not isinstance(capabilities, list) or any(not isinstance(x, str) or not x for x in capabilities):
        raise ContractError("provider.isolation_capabilities must be strings")
    if not isinstance(controls, list) or not controls or any(not isinstance(x, str) or not x for x in controls):
        raise ContractError("policy.required_controls must be a non-empty array of strings")
    policy_id, policy_version = _required_string(policy, "policy_id", "policy."), _required_string(policy, "version", "policy.")
    observed_at, now_dt = _timestamp(subject.get("observed_at"), "observed_at"), _timestamp(now, "now")
    if not isinstance(max_age_seconds, int) or isinstance(max_age_seconds, bool) or max_age_seconds < 0:
        raise ContractError("max_age_seconds must be a non-negative integer")
    blockers: list[str] = []
    classification = subject.get("classification")
    if not isinstance(classification, str) or classification not in {"informational", "low", "moderate", "high", "critical"}:
        blockers.append("classification is unknown or unsupported")
    if not isinstance(subject.get("reason"), str) or not subject["reason"].strip():
        blockers.append("reason is missing")
    if observed_at > now_dt:
        blockers.append("subject observation timestamp is in the future")
    if (now_dt - observed_at).total_seconds() > max_age_seconds:
        blockers.append("subject observation is stale")
    missing_controls = sorted(set(controls) - set(capabilities))
    if missing_controls:
        blockers.append("provider does not declare required isolation controls: " + ", ".join(missing_controls))
    digests, evidence_blockers = _evidence(subject, now_dt, max_age_seconds)
    blockers = sorted(set(blockers + evidence_blockers))
    material = {"quarantine_id": quarantine_id, "subject_identity": identity, "provider": provider_id,
                "capability_snapshot_id": capability_snapshot, "policy": {"policy_id": policy_id, "version": policy_version},
                "evidence_digests": digests, "controls": sorted(set(controls)), "blockers": blockers}
    return {
        "schema_version": 1, "engine": "agnostic-quarantine", "plan_id": _canonical_digest(material),
        "quarantine_id": quarantine_id, "subject_identity": identity,
        "provider": {"id": provider_id, "capability_snapshot_id": capability_snapshot},
        "policy": {"policy_id": policy_id, "version": policy_version}, "evidence_digests": digests,
        "controls": sorted(set(controls)), "blockers": blockers,
        "status": "blocked" if blockers else "authorization_required",
        "authorization": {"authority": "#1011", "decision": "not_requested"},
        "execution": "none", "read_only": True, "assessed_at": now_dt.isoformat().replace("+00:00", "Z")
    }


def assess_quarantining(plan: dict[str, Any], authorization: dict[str, Any] | None, *, now: str) -> dict[str, Any]:
    """Agnostic Quarantining: validate external authorization evidence, never execute."""
    if not isinstance(plan, dict) or plan.get("engine") != "agnostic-quarantine" or type(plan.get("schema_version")) is not int or plan.get("schema_version") != 1:
        raise ContractError("a valid version-1 quarantine plan is required")
    plan_id = plan.get("plan_id")
    if not isinstance(plan_id, str) or len(plan_id) != 64 or any(c not in "0123456789abcdef" for c in plan_id):
        raise ContractError("plan_id must be a canonical lowercase SHA-256 digest")
    # Recompute the plan digest from every field used by the planner. A syntactically
    # valid digest is not proof that the supplied plan has not been altered.
    provider, policy = plan.get("provider"), plan.get("policy")
    if not isinstance(provider, dict) or not isinstance(policy, dict):
        raise ContractError("plan provider and policy must be objects")
    provider_id = provider.get("id")
    capability_snapshot_id = provider.get("capability_snapshot_id")
    policy_id, policy_version = policy.get("policy_id"), policy.get("version")
    evidence_digests = plan.get("evidence_digests")
    if (not isinstance(provider_id, str) or not provider_id
            or not isinstance(capability_snapshot_id, str) or not capability_snapshot_id
            or not isinstance(policy_id, str) or not policy_id
            or not isinstance(policy_version, str) or not policy_version
            or not isinstance(evidence_digests, list)
            or any(not isinstance(item, str) or len(item) != 64
                   or any(char not in "0123456789abcdef" for char in item)
                   for item in evidence_digests)):
        raise ContractError("plan provider, policy, or evidence digest fields are malformed")
    identity = plan.get("subject_identity")
    identity_keys = ("kind", "provider", "host", "namespace", "resource_id", "revision")
    if not isinstance(identity, dict) or any(not isinstance(identity.get(key), str) or not identity[key].strip() for key in identity_keys):
        raise ContractError("plan subject_identity must bind every required non-empty identity field")
    controls = plan.get("controls")
    if not isinstance(controls, list) or not controls or any(not isinstance(item, str) or not item for item in controls):
        raise ContractError("plan controls must be a non-empty array of non-empty strings")
    raw_blockers = plan.get("blockers", [])
    if not isinstance(raw_blockers, list) or any(not isinstance(item, str) or not item for item in raw_blockers):
        raise ContractError("plan blockers must be an array of non-empty strings")
    material = {"quarantine_id": plan.get("quarantine_id"), "subject_identity": identity,
                "provider": provider_id, "capability_snapshot_id": capability_snapshot_id,
                "policy": {"policy_id": policy_id, "version": policy_version},
                "evidence_digests": evidence_digests, "controls": sorted(set(controls)),
                "blockers": sorted(set(raw_blockers))}
    if _canonical_digest(material) != plan_id:
        raise ContractError("plan content does not match its canonical plan_id")
    blockers = list(raw_blockers)
    if plan.get("status") != "authorization_required" or blockers:
        blockers.append("plan is not eligible for an authorization handoff")
    if not isinstance(authorization, dict):
        blockers.append("no external #1011 authorization evidence supplied")
    else:
        expected = {"authority": "#1011", "decision": "allow", "plan_id": plan.get("plan_id"),
                    "subject_identity": plan.get("subject_identity"), "operation": "quarantine",
                    "controls": plan.get("controls")}
        for key, value in expected.items():
            if authorization.get(key) != value or value in (None, ""):
                blockers.append(f"authorization binding mismatch or missing: {key}")
        for key in ("credential_class", "operation_id", "expires_at"):
            if not isinstance(authorization.get(key), str) or not authorization[key]:
                blockers.append(f"authorization binding mismatch or missing: {key}")
        if authorization.get("one_time") is not True:
            blockers.append("authorization must be one-time")
        if authorization.get("preconditions_verified") is not True:
            blockers.append("authorization preconditions are not verified")
        try:
            if _timestamp(authorization.get("expires_at"), "authorization.expires_at") <= _timestamp(now, "now"):
                blockers.append("authorization is expired")
        except ContractError as exc:
            blockers.append(str(exc))
    blockers = sorted(set(blockers))
    return {"schema_version": 1, "engine": "agnostic-quarantining", "plan_id": plan.get("plan_id"),
            "status": "blocked" if blockers else "external_executor_handoff_required", "blockers": blockers,
            "authorization_verified_as_input": not blockers, "execution": "not_implemented_no_provider_writer",
            "provider_mutation_performed": False}


def monitor_quarantined(state: dict[str, Any], *, now: str) -> dict[str, Any]:
    """Agnostic Quarantined: monitoring and release proposals only."""
    if not isinstance(state, dict) or type(state.get("schema_version")) is not int or state["schema_version"] != 1:
        raise ContractError("state schema_version must be integer 1")
    quarantine_id, revision = _required_string(state, "quarantine_id"), _required_string(state, "subject_revision")
    observed, now_dt = _timestamp(state.get("observed_at"), "observed_at"), _timestamp(now, "now")
    verified, unverified, required = state.get("verified_controls", []), state.get("unverified_controls", []), state.get("required_controls", [])
    if any(not isinstance(x, list) for x in (verified, unverified, required)):
        raise ContractError("control collections must be arrays")
    if not required or any(not isinstance(item, str) or not item for item in required + verified + unverified):
        raise ContractError("required, verified, and unverified controls must contain non-empty strings; required controls cannot be empty")
    review = state.get("review", {})
    if not isinstance(review, dict):
        raise ContractError("review must be an object")
    blockers: list[str] = []
    missing = sorted(set(required) - set(verified))
    if missing:
        blockers.append("required controls lack verified read-back: " + ", ".join(missing))
    if unverified:
        blockers.append("one or more controls remain unverified")
    if state.get("state") != "quarantined_verified":
        blockers.append("state is not independently verified as quarantined")
    if observed > now_dt:
        blockers.append("state observation timestamp is in the future")
    stale_after = state.get("max_observation_age_seconds", 3600)
    if not isinstance(stale_after, int) or isinstance(stale_after, bool) or stale_after < 0:
        raise ContractError("max_observation_age_seconds must be a non-negative integer")
    if (now_dt - observed).total_seconds() > stale_after:
        blockers.append("quarantine state observation is stale")
    due_at, overdue = review.get("due_at"), False
    if due_at:
        overdue = _timestamp(due_at, "review.due_at") < now_dt
    if overdue:
        blockers.append("review deadline is overdue")
    release_conditions = state.get("release_conditions", [])
    if not isinstance(release_conditions, list):
        raise ContractError("release_conditions must be an array")
    eligible = not blockers and bool(release_conditions) and state.get("release_conditions_verified") is True
    return {"schema_version": 1, "engine": "agnostic-quarantined", "quarantine_id": quarantine_id,
            "subject_revision": revision, "status": "review_required" if overdue or blockers else "monitoring",
            "blockers": sorted(set(blockers)), "review": {"owner": review.get("owner"), "due_at": due_at, "overdue": overdue},
            "release": {"eligible": eligible, "proposal_only": True,
                        "reasons": ["release eligibility is a proposal only; separate #1011 authorization and verified execution are required"]
                        if eligible else ["release conditions are not fully verified or quarantine state is not current and complete"]},
            "execution": "none", "release_performed": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("assess", "quarantining-check", "monitor"))
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--now", required=True, help="timezone-aware ISO-8601 timestamp")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        if args.mode == "assess":
            result = assess(payload, now=args.now)
        elif args.mode == "quarantining-check":
            authorization = json.loads(args.authorization.read_text(encoding="utf-8")) if args.authorization else None
            result = assess_quarantining(payload, authorization, now=args.now)
        else:
            result = monitor_quarantined(payload, now=args.now)
    except (OSError, json.JSONDecodeError, ContractError) as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
