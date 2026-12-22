#!/usr/bin/env python3
"""Offline-only Agnostic Environment Engine; no network, credentials, or writers."""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

class EnvironmentError(ValueError):
    """Invalid, incomplete, or unsafe environment evidence."""

SECRET_KEY = re.compile(r"(?:^|[_-])(authorization|credential|password|passwd|secret|token|api[_-]?key|private[_-]?key)(?:$|[_-])", re.I)
PROVIDERS = {"github", "gitlab", "other"}
EXECUTION_CLASSES = {"hosted_runner", "self_hosted_runner", "container", "vm", "bare_metal", "remote_execution", "other"}
EVIDENCE_CLASSES = {"declared", "observed", "verified", "inferred"}
LIFECYCLE = {"unknown", "discovered", "validating", "ready", "degraded", "blocked", "draining", "offline", "retired"}
TRANSITIONS = {
 "unknown":{"unknown","discovered","blocked","offline","retired"},
 "discovered":{"discovered","validating","blocked","offline","retired"},
 "validating":{"validating","ready","degraded","blocked","draining","offline","retired"},
 "ready":{"ready","validating","degraded","blocked","draining","offline","retired"},
 "degraded":{"degraded","validating","ready","blocked","draining","offline","retired"},
 "blocked":{"blocked","validating","offline","retired"},
 "draining":{"draining","ready","blocked","offline","retired"},
 "offline":{"offline","discovered","validating","retired"},
 "retired":{"retired"}
}

def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def sha256(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def reject_secrets(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            raw_key = str(key)
            normalized_key = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", raw_key)
            normalized_key = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", normalized_key).lower()
            if SECRET_KEY.search(normalized_key):
                raise EnvironmentError(f"secret-bearing field prohibited at {path}.{key}")
            reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            reject_secrets(child, f"{path}[{i}]")

def only_keys(value: dict[str, Any], allowed: set[str], field: str) -> None:
    extra = set(value) - allowed
    if extra:
        raise EnvironmentError(f"{field} contains unsupported fields: {', '.join(sorted(extra))}")

def text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise EnvironmentError(f"{field} must be a non-empty trimmed string")
    return value

def timestamp(value: Any, field: str) -> datetime:
    raw = text(value, field)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EnvironmentError(f"{field} must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise EnvironmentError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)

def normalize_identity(identity: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(identity, dict):
        raise EnvironmentError("identity must be an object")
    reject_secrets(identity)
    provider = identity.get("provider")
    if not isinstance(provider, dict):
        raise EnvironmentError("identity.provider must be an object")
    kind = text(provider.get("kind"), "provider.kind").lower()
    if kind not in PROVIDERS:
        raise EnvironmentError("unsupported provider kind")
    host = text(provider.get("host"), "provider.host").lower().rstrip(".")
    if "://" in host or "/" in host or "@" in host or any(c.isspace() for c in host) or any(c in host for c in "?#"):
        raise EnvironmentError("provider.host must be a hostname, not a URL")
    stable_provider = text(provider.get("stable_id"), "provider.stable_id")
    object_kind = text(identity.get("object_kind"), "object_kind").lower()
    object_id = text(identity.get("stable_object_id"), "stable_object_id")
    execution = text(identity.get("execution_class"), "execution_class").lower()
    if execution not in EXECUTION_CLASSES:
        raise EnvironmentError("unsupported execution_class")
    scope = text(identity.get("scope", "default"), "scope")
    stable = {"provider":{"kind":kind,"host":host,"stable_id":stable_provider},
              "object_kind":object_kind,"stable_object_id":object_id,
              "execution_class":execution,"scope":scope}
    return {**stable, "environment_id":"env-sha256:"+sha256(stable)}

def validate_observation(observation: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(observation, dict):
        raise EnvironmentError("observation must be an object")
    reject_secrets(observation)
    only_keys(observation, {"schema_version","verifier_version","identity","observed_at","source","evidence_refs","coverage","capabilities"}, "observation")
    if type(observation.get("schema_version")) is not int or observation["schema_version"] != 1:
        raise EnvironmentError("schema_version must be integer 1")
    raw_identity = observation.get("identity")
    if not isinstance(raw_identity, dict):
        raise EnvironmentError("identity must be an object")
    only_keys(raw_identity, {"provider","object_kind","stable_object_id","execution_class","scope"}, "identity")
    raw_provider = raw_identity.get("provider")
    if not isinstance(raw_provider, dict):
        raise EnvironmentError("identity.provider must be an object")
    only_keys(raw_provider, {"kind","host","stable_id"}, "identity.provider")
    if raw_provider.get("kind") not in PROVIDERS:
        raise EnvironmentError("identity.provider.kind must use its schema enum spelling")
    if raw_identity.get("execution_class") not in EXECUTION_CLASSES:
        raise EnvironmentError("identity.execution_class must use its schema enum spelling")
    identity = normalize_identity(raw_identity)
    observed_dt = timestamp(observation.get("observed_at"), "observed_at")
    observed_at = observed_dt.isoformat().replace("+00:00","Z")
    verifier_version = text(observation.get("verifier_version"),"verifier_version")
    source = observation.get("source")
    if not isinstance(source, dict):
        raise EnvironmentError("source must be an object")
    only_keys(source, {"kind","stable_ref","revision"}, "source")
    source_norm = {k:text(source.get(k),f"source.{k}") for k in ("kind","stable_ref","revision")}
    evidence_refs = observation.get("evidence_refs")
    if not isinstance(evidence_refs,list) or not evidence_refs or any(not isinstance(x,str) or not x.strip() for x in evidence_refs):
        raise EnvironmentError("evidence_refs must be a non-empty array of stable references")
    if len(evidence_refs) != len(set(evidence_refs)) or any(x != x.strip() for x in evidence_refs):
        raise EnvironmentError("evidence_refs must be unique trimmed references")
    evidence_refs = sorted(evidence_refs)
    coverage = observation.get("coverage")
    if not isinstance(coverage, dict) or type(coverage.get("complete")) is not bool:
        raise EnvironmentError("coverage.complete must be explicit boolean")
    only_keys(coverage, {"complete","gaps"}, "coverage")
    if "gaps" not in coverage:
        raise EnvironmentError("coverage.gaps must be explicit")
    gaps = coverage["gaps"]
    if not isinstance(gaps,list) or any(not isinstance(x,str) or not x for x in gaps):
        raise EnvironmentError("coverage.gaps must be an array of non-empty strings")
    if len(gaps) != len(set(gaps)) or any(x != x.strip() for x in gaps):
        raise EnvironmentError("coverage.gaps must contain unique trimmed strings")
    if coverage["complete"] and gaps:
        raise EnvironmentError("complete coverage cannot report gaps")
    if not coverage["complete"] and not gaps:
        raise EnvironmentError("incomplete coverage must explain at least one gap")
    caps = observation.get("capabilities")
    if not isinstance(caps,dict):
        raise EnvironmentError("capabilities must be an object")
    normalized_caps = {}
    for name, record in sorted(caps.items()):
        if not isinstance(name,str) or not name.strip() or not isinstance(record,dict):
            raise EnvironmentError("capability entries must be named objects")
        only_keys(record, {"value","evidence_class","source_ref","observed_at"}, f"capabilities.{name}")
        if "value" not in record:
            raise EnvironmentError(f"{name}: value is required")
        evidence = record.get("evidence_class")
        if evidence not in EVIDENCE_CLASSES:
            raise EnvironmentError(f"{name}: invalid evidence_class")
        cap_dt = timestamp(record.get("observed_at"),f"{name}.observed_at")
        if cap_dt > observed_dt:
            raise EnvironmentError(f"{name}: capability evidence is newer than its containing observation")
        cap_ref = text(record.get("source_ref"),f"{name}.source_ref")
        if cap_ref not in evidence_refs:
            raise EnvironmentError(f"{name}: source_ref is not bound to observation evidence_refs")
        normalized_caps[name] = {"value":record.get("value"),"evidence_class":evidence,
            "source_ref":cap_ref,"observed_at":cap_dt.isoformat().replace("+00:00","Z")}
    result = {"schema_version":1,"verifier_version":verifier_version,"identity":identity,
        "observed_at":observed_at,"source":source_norm,"evidence_refs":evidence_refs,
        "coverage":{"complete":coverage["complete"],"gaps":sorted(set(gaps))},"capabilities":normalized_caps}
    result["evidence_digest"] = sha256(result)
    return result

def fresh(observed_at: str, now: datetime, max_age_seconds: int) -> bool:
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise EnvironmentError("now must be a timezone-aware datetime")
    if type(max_age_seconds) is not int or max_age_seconds <= 0:
        raise EnvironmentError("max_age_seconds must be positive")
    age = (now.astimezone(timezone.utc)-timestamp(observed_at,"observed_at")).total_seconds()
    return 0 <= age <= max_age_seconds

def evaluate_compatibility(observation: dict[str,Any], requirements: dict[str,Any], *,
                           now: datetime|None=None, max_age_seconds: int=86400,
                           require_verified: bool=False) -> dict[str,Any]:
    obs = validate_observation(observation)
    if not isinstance(requirements,dict) or type(requirements.get("schema_version")) is not int or requirements["schema_version"] != 1:
        raise EnvironmentError("requirements schema_version 1 is required")
    only_keys(requirements, {"schema_version","capabilities"}, "requirements")
    required = requirements.get("capabilities")
    if not isinstance(required,dict) or not required:
        raise EnvironmentError("requirements.capabilities must be a non-empty object")
    if type(max_age_seconds) is not int or max_age_seconds <= 0:
        raise EnvironmentError("max_age_seconds must be positive")
    now = now or datetime.now(timezone.utc)
    details, reasons, stale_caps = [], [], []
    for name, expected in sorted(required.items()):
        actual = obs["capabilities"].get(name)
        status, reason = "match", "capability satisfies requirement"
        if actual is None:
            status, reason = "unknown", "required capability is absent"
        elif not fresh(actual["observed_at"],now,max_age_seconds):
            status, reason = "stale", "capability evidence is stale or future-dated"
            stale_caps.append(name)
        elif actual["evidence_class"] == "inferred" or (require_verified and actual["evidence_class"] != "verified"):
            status, reason = "unknown", "required evidence strength is unavailable"
        elif isinstance(expected,dict):
            if set(expected) == {"minimum"}:
                value, minimum = actual["value"], expected["minimum"]
                if not isinstance(value,(int,float)) or isinstance(value,bool) or not isinstance(minimum,(int,float)) or isinstance(minimum,bool):
                    status, reason = "unknown", "numeric minimum cannot be evaluated"
                elif value < minimum:
                    status, reason = "mismatch", f"value is below minimum {minimum}"
            elif set(expected) == {"equals"}:
                if actual["value"] != expected["equals"]:
                    status, reason = "mismatch", "observed value does not equal requirement"
            else:
                raise EnvironmentError(f"{name}: requirement must be a literal, equals, or minimum predicate")
        elif actual["value"] != expected:
            status, reason = "mismatch", "observed value does not equal requirement"
        details.append({"capability":name,"status":status,"reason":reason})
        if status != "match": reasons.append(f"{name}: {reason}")
    if not fresh(obs["observed_at"],now,max_age_seconds) or stale_caps:
        state="stale"; reasons.append("observation or required capability evidence is stale/future-dated")
    elif not obs["coverage"]["complete"]:
        state="partial"; reasons.append("observation coverage is incomplete")
    elif any(x["status"]=="mismatch" for x in details):
        state="ineligible"
    elif any(x["status"]=="unknown" for x in details):
        state="unknown"
    else:
        state="eligible"
    return {"schema_version":1,"verifier_version":obs["verifier_version"],
        "environment_id":obs["identity"]["environment_id"],"observation_digest":obs["evidence_digest"],
        "status":state,"capabilities":details,"reasons":sorted(set(reasons)),
        "execution_authorized":False,"dispatch_permitted":False,"writer_invoked":False}

def detect_drift(previous:dict[str,Any], current:dict[str,Any]) -> dict[str,Any]:
    old,new=validate_observation(previous),validate_observation(current)
    if old["identity"]["environment_id"] != new["identity"]["environment_id"]:
        raise EnvironmentError("cannot compare different environment identities")
    changes=[]
    for name in sorted(set(old["capabilities"])|set(new["capabilities"])):
        before,after=old["capabilities"].get(name),new["capabilities"].get(name)
        if before != after:
            changes.append({"capability":name,"previous":before,"current":after,
                "classification":"added" if before is None else "removed" if after is None else "changed"})
    return {"schema_version":1,"verifier_version":new["verifier_version"],
        "environment_id":old["identity"]["environment_id"],"previous_digest":old["evidence_digest"],
        "current_digest":new["evidence_digest"],"changes":changes,"repair_authorized":False,"writer_invoked":False}

def transition_lifecycle(current_state:str, requested_state:str, *, observation:dict[str,Any]|None=None,
                         now:datetime|None=None, max_age_seconds:int=86400)->dict[str,Any]:
    if current_state not in LIFECYCLE or requested_state not in LIFECYCLE:
        raise EnvironmentError("unknown lifecycle state")
    accepted=requested_state in TRANSITIONS[current_state]
    reasons=[]; obs=None
    if not accepted: reasons.append(f"transition from {current_state} to {requested_state} is not allowed")
    if observation is not None:
        obs=validate_observation(observation)
    if requested_state=="ready" and accepted:
        if obs is None:
            accepted=False; reasons.append("ready requires validated observation")
        else:
            clock=now or datetime.now(timezone.utc)
            is_fresh=fresh(obs["observed_at"],clock,max_age_seconds)
            verified=[c for c in obs["capabilities"].values() if c["evidence_class"]=="verified"]
            verified_fresh=any(fresh(c["observed_at"],clock,max_age_seconds) for c in verified)
            accepted=is_fresh and obs["coverage"]["complete"] and verified_fresh
            if not is_fresh: reasons.append("observation is stale or future-dated")
            if not obs["coverage"]["complete"]: reasons.append("coverage is incomplete")
            if not verified_fresh: reasons.append("no fresh independently verified capability evidence")
    result={"schema_version":1,"from":current_state,"requested":requested_state,
        "state":requested_state if accepted else current_state,"accepted":accepted,
        "reasons":sorted(reasons),"execution_authorized":False,"writer_invoked":False}
    if obs is not None:
        result.update({"verifier_version":obs["verifier_version"],
            "environment_id":obs["identity"]["environment_id"],"observation_digest":obs["evidence_digest"]})
    return result

def main()->int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observation",required=True); parser.add_argument("--requirements")
    parser.add_argument("--max-age-seconds",type=int,default=86400); args=parser.parse_args()
    try:
        obs=json.loads(Path(args.observation).read_text(encoding="utf-8"))
        result=(evaluate_compatibility(obs,json.loads(Path(args.requirements).read_text(encoding="utf-8")),
            max_age_seconds=args.max_age_seconds) if args.requirements else validate_observation(obs))
    except (OSError,json.JSONDecodeError,EnvironmentError) as exc:
        print(f"agnostic-environment-engine: {exc}",file=sys.stderr); return 2
    sys.stdout.write(json.dumps(result,indent=2,sort_keys=True)+"\n"); return 0

if __name__=="__main__":
    raise SystemExit(main())
