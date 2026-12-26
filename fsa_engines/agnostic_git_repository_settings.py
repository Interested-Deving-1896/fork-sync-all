"""Offline-only provider-neutral repository settings evaluator.

No provider clients, credential access, transports, dispatchers, or writers.
"""
from __future__ import annotations
import hashlib, json, re
from datetime import datetime, timezone
from typing import Any, Mapping

VERSION = "1.0.0"
KINDS = {"repository_settings", "capabilities", "observation", "desired_state", "drift_finding", "remediation_plan", "verification_result"}
PROVIDERS = {"github", "gitlab", "gitea", "forgejo", "codeberg", "other"}
IDENTITY = ("provider", "host", "namespace", "immutable_id", "canonical_path")
STATES = {"observed", "unset", "inherited", "inaccessible", "write_only", "unsupported", "conflicting", "unknown"}
CLASSIFICATIONS = {"compliant", "drifted", "unknown", "inaccessible", "unsupported", "inherited", "conflicting", "stale", "not_applicable"}

class ContractError(ValueError):
    """Malformed, ambiguous, or mismatched contract input."""

def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()

def _obj(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping): raise ContractError(f"{name} must be an object")
    return value

def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip(): raise ContractError(f"{name} must be a non-empty string")
    return value

def _time(value: Any, name: str) -> datetime:
    raw = _text(value, name)
    try: result = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc: raise ContractError(f"{name} must be ISO-8601") from exc
    if result.tzinfo is None: raise ContractError(f"{name} must include a timezone")
    return result.astimezone(timezone.utc)

def identity(value: Any) -> dict[str, str]:
    obj = _obj(value, "target")
    result = {k: _text(obj.get(k), f"target.{k}") for k in IDENTITY}
    result["provider"] = result["provider"].lower()
    if result["provider"] not in PROVIDERS: raise ContractError("unknown provider identifier")
    if not re.match(r"^https?://", result["host"], re.I): raise ContractError("target.host must be an http(s) URL")
    return result

def validate(kind: str, value: Any) -> dict[str, Any]:
    if kind not in KINDS: raise ContractError(f"unknown document kind: {kind}")
    doc = dict(_obj(value, kind))
    if doc.get("contract_version") != VERSION: raise ContractError(f"{kind} contract_version must be {VERSION}")
    if kind == "repository_settings":
        identity(doc.get("target"))
        for key, spec in _obj(doc.get("settings"), "settings").items():
            s = _obj(spec, f"settings.{key}")
            _text(key, "setting identifier")
            if s.get("value_type") not in {"boolean", "string", "integer", "number", "array", "object"}:
                raise ContractError(f"{key}.value_type invalid")
            if s.get("scope") not in {"repository", "project", "group", "organization", "enterprise"}:
                raise ContractError(f"{key}.scope invalid")
            if s.get("mutability") not in {"read_write", "read_only", "write_only", "immutable"}:
                raise ContractError(f"{key}.mutability invalid")
            _text(s.get("provider_native_key"), f"{key}.provider_native_key")
            if "constraints" in s: _obj(s["constraints"], f"{key}.constraints")
            if "extensions" in s: _obj(s["extensions"], f"{key}.extensions")
    elif kind == "capabilities":
        identity(doc.get("target"))
        for key, cap in _obj(doc.get("settings"), "settings").items():
            c = _obj(cap, f"settings.{key}")
            if not isinstance(c.get("supported"), bool): raise ContractError(f"{key}.supported must be boolean")
            if c.get("access") not in {"read_write", "read_only", "write_only", "unavailable"}: raise ContractError(f"{key}.access invalid")
            _text(c.get("scope"), f"{key}.scope")
            if c.get("operation") is not None and not isinstance(c["operation"], str): raise ContractError(f"{key}.operation invalid")
    elif kind == "observation":
        identity(doc.get("target")); _time(doc.get("observed_at"), "observed_at")
        for k in ("complete", "pagination_complete"):
            if not isinstance(doc.get(k), bool): raise ContractError(f"{k} must be boolean")
        _text(doc.get("source_api_version"), "source_api_version"); _text(doc.get("collector_version"), "collector_version")
        for key, obs in _obj(doc.get("settings"), "settings").items():
            if _obj(obs, key).get("state") not in STATES: raise ContractError(f"{key}.state invalid")
    elif kind == "desired_state":
        identity(doc.get("target")); _text(doc.get("profile_id"), "profile_id"); _text(doc.get("profile_version"), "profile_version")
        for key, entry in _obj(doc.get("settings"), "settings").items():
            e = _obj(entry, key)
            if e.get("state") not in {"value", "unset"}: raise ContractError(f"{key}.state must be value or unset")
            if e["state"] == "value" and "value" not in e: raise ContractError(f"{key}.value required")
    elif kind == "drift_finding":
        identity(doc.get("target")); _text(doc.get("setting_id"), "setting_id"); _text(doc.get("finding_id"), "finding_id")
        _text(doc.get("rationale"), "rationale")
        if doc.get("classification") not in CLASSIFICATIONS: raise ContractError("invalid classification")
    elif kind == "remediation_plan":
        identity(doc.get("target")); _text(doc.get("plan_digest"), "plan_digest")
        if doc.get("mode") != "plan_only" or doc.get("execution_authorized") is not False: raise ContractError("plan must be non-executable")
        if not isinstance(doc.get("actions"), list): raise ContractError("actions must be an array")
    elif kind == "verification_result":
        identity(doc.get("target")); _text(doc.get("plan_digest"), "plan_digest"); _time(doc.get("verified_at"), "verified_at")
        if doc.get("status") not in {"verified", "failed", "unknown", "partial"}: raise ContractError("invalid verification status")
        if not isinstance(doc.get("results"), list): raise ContractError("results must be an array")
    return doc

def _utc(value: str | datetime) -> datetime:
    result = value if isinstance(value, datetime) else _time(value, "evaluation time")
    if result.tzinfo is None: raise ContractError("evaluation time must include timezone")
    return result.astimezone(timezone.utc)

def evaluate(desired: Mapping[str, Any], observation: Mapping[str, Any], capabilities: Mapping[str, Any],
             *, evaluated_at: str | datetime, max_age_seconds: int = 86400) -> list[dict[str, Any]]:
    d, o, c = validate("desired_state", desired), validate("observation", observation), validate("capabilities", capabilities)
    target = identity(d["target"])
    if target != identity(o["target"]) or target != identity(c["target"]): raise ContractError("all inputs must bind the same exact target")
    if not isinstance(max_age_seconds, int) or max_age_seconds < 0: raise ContractError("max_age_seconds must be non-negative")
    age = (_utc(evaluated_at) - _time(o["observed_at"], "observed_at")).total_seconds()
    findings = []
    for setting in sorted(d["settings"]):
        want, cap, got = d["settings"][setting], c["settings"].get(setting), o["settings"].get(setting)
        status, why = "unknown", "No authoritative observation is available."
        if cap is None or cap.get("supported") is False or cap.get("access") == "unavailable":
            status, why = "unsupported", "Capability evidence reports unsupported or unavailable."
        elif not o["complete"] or not o["pagination_complete"]:
            status, why = "unknown", "Observation coverage is partial."
        elif age < 0 or age > max_age_seconds:
            status, why = "stale", "Observation is outside the freshness window."
        elif got is None:
            status, why = "unknown", "Missing observation is not an explicit unset."
        elif got["state"] == "inaccessible": status, why = "inaccessible", "Setting is inaccessible."
        elif got["state"] == "unsupported": status, why = "unsupported", "Provider reports unsupported."
        elif got["state"] == "inherited": status, why = "inherited", "Observed value is inherited, not directly managed."
        elif got["state"] == "conflicting": status, why = "conflicting", "Provider evidence conflicts."
        elif got["state"] == "write_only" or cap.get("access") == "write_only": status, why = "unknown", "Write-only value cannot be independently observed."
        elif got["state"] == "unknown": status, why = "unknown", "Provider observation is unknown."
        elif got["state"] == "unset":
            status = "compliant" if want["state"] == "unset" else "drifted"
            why = "Explicit unset compared with desired state."
        elif got["state"] == "observed":
            status = "drifted" if want["state"] == "unset" else ("compliant" if canonical_json(got.get("value")) == canonical_json(want.get("value")) else "drifted")
            why = "Observed value compared with explicit desired value."
        finding = {
            "contract_version": VERSION,
            "finding_id": digest({"target": target, "setting_id": setting, "desired": want, "observed": got, "classification": status}),
            "target": target, "setting_id": setting, "classification": status,
            "desired": want, "observed": got, "rationale": why,
            "evidence": {"desired_digest": digest(d), "observation_digest": digest(o), "capabilities_digest": digest(c),
                         "observed_at": o["observed_at"], "age_seconds": age,
                         "coverage_complete": o["complete"] and o["pagination_complete"]},
        }
        validate("drift_finding", finding); findings.append(finding)
    return findings

def plan(desired: Mapping[str, Any], observation: Mapping[str, Any], capabilities: Mapping[str, Any],
         findings: list[Mapping[str, Any]]) -> dict[str, Any]:
    d, o, c = validate("desired_state", desired), validate("observation", observation), validate("capabilities", capabilities)
    target = identity(d["target"])
    if target != identity(o["target"]) or target != identity(c["target"]): raise ContractError("plan inputs must bind same target")
    actions = []
    for raw_finding in sorted(findings, key=lambda x: str(x.get("setting_id", ""))):
        finding = validate("drift_finding", raw_finding)
        if identity(finding["target"]) != target: raise ContractError("finding target does not match plan target")
        evidence = _obj(finding.get("evidence"), "finding.evidence")
        if evidence.get("desired_digest") != digest(d) or evidence.get("observation_digest") != digest(o) or evidence.get("capabilities_digest") != digest(c):
            raise ContractError("finding evidence digests do not match the exact plan inputs")
        if evidence.get("coverage_complete") is not True: continue
        age = evidence.get("age_seconds")
        if not isinstance(age, (int, float)) or age < 0 or age > 86400: continue
        if finding.get("classification") != "drifted": continue
        sid = finding.get("setting_id"); cap = c["settings"].get(sid, {}); got = o["settings"].get(sid); want = d["settings"].get(sid)
        if finding.get("desired") != want or finding.get("observed") != got:
            raise ContractError("finding values do not match the exact plan inputs")
        expected_finding_id = digest({"target": target, "setting_id": sid, "desired": want, "observed": got, "classification": finding["classification"]})
        if finding.get("finding_id") != expected_finding_id: raise ContractError("finding identifier does not match its content")
        if cap.get("access") != "read_write" or not cap.get("operation") or not got or got.get("state") != "observed" or want is None: continue
        if want["state"] == "value" and canonical_json(got.get("value")) == canonical_json(want.get("value")): continue
        if want["state"] == "unset" and got.get("state") == "unset": continue
        actions.append({"action_id": digest({"target": target, "setting_id": sid, "desired": want}), "setting_id": sid,
                        "operation": cap["operation"], "expected_prior_value": got.get("value"), "proposed_state": want,
                        "precondition": "exact_target_and_expected_prior_value", "postcondition": "independent_readback_matches_desired_state",
                        "risk_class": cap.get("risk_class", "repository_settings"), "dependencies": [], "source_finding_id": finding.get("finding_id")})
    result = {"contract_version": VERSION, "plan_id": digest({"target": target, "actions": actions}), "target": target,
              "mode": "plan_only", "execution_authorized": False, "desired_state_digest": digest(d),
              "observation_digest": digest(o), "capabilities_digest": digest(c), "actions": actions,
              "limitations": ["Offline proposal only; no provider client or writer exists.",
                              "Future execution requires fresh #1011 authorization and #1240 delegation.",
                              "Unknown, inaccessible, unsupported, inherited, stale, partial, conflicting, and write-only findings are never planned."]}
    result["plan_digest"] = digest(result)
    return validate("remediation_plan", result)

def verify(plan_doc: Mapping[str, Any], observation: Mapping[str, Any], *, verified_at: str | datetime, max_age_seconds: int = 600) -> dict[str, Any]:
    p, o = validate("remediation_plan", plan_doc), validate("observation", observation)
    target = identity(p["target"])
    if target != identity(o["target"]): raise ContractError("verification target mismatch")
    if not isinstance(max_age_seconds, int) or max_age_seconds < 0: raise ContractError("max_age_seconds must be non-negative")
    age = (_utc(verified_at) - _time(o["observed_at"], "observed_at")).total_seconds()
    fresh = 0 <= age <= max_age_seconds
    results = []
    for action in p["actions"]:
        got, want = o["settings"].get(action["setting_id"]), action["proposed_state"]
        if not fresh or not o["complete"] or not o["pagination_complete"] or got is None or got["state"] in {"inaccessible","unknown","write_only","inherited","conflicting"}: state = "unknown"
        elif got["state"] == "unsupported": state = "failed"
        elif want["state"] == "unset": state = "verified" if got["state"] == "unset" else "failed"
        else: state = "verified" if got["state"] == "observed" and canonical_json(got.get("value")) == canonical_json(want.get("value")) else "failed"
        results.append({"action_id": action["action_id"], "setting_id": action["setting_id"], "status": state})
    states = {r["status"] for r in results}
    overall = "verified" if not results or states == {"verified"} else ("failed" if states == {"failed"} else ("unknown" if states == {"unknown"} else "partial"))
    return validate("verification_result", {"contract_version": VERSION, "target": target, "plan_digest": p["plan_digest"],
        "verified_at": _utc(verified_at).isoformat().replace("+00:00","Z"), "status": overall, "results": results,
        "observation_digest": digest(o), "independent_readback": False, "execution_authorized": False})
