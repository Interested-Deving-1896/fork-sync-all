#!/usr/bin/env python3
"""Offline deterministic milestone, objective-completion, and trust-envelope evaluators."""
from __future__ import annotations
import argparse, hashlib, json, math, sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

VERSION = "1.0"
STATES = {"pending", "in_progress", "blocked", "failed", "skipped", "waived", "satisfied"}
TRUST = {"observed", "verified", "provider_attested", "owner_approved", "inferred", "stale", "unavailable", "unknown"}

def bounded(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    number = float(value)
    if not math.isfinite(number) or not 0 <= number <= 1:
        raise ValueError(f"{field} must be finite and between 0 and 1")
    return number

def recommend_milestones(candidates: list[Mapping[str, Any]]) -> dict[str, Any]:
    ranked, rejected, seen = [], [], set()
    required = ("title", "dependencies_satisfied", "blockers", "value", "risk", "effort", "readiness", "confidence", "authorization_state")
    for item in candidates:
        if not isinstance(item, Mapping):
            rejected.append({"id": "unknown", "reason": "candidate must be an object"}); continue
        cid = item.get("id")
        if not isinstance(cid, str) or not cid.strip():
            rejected.append({"id": "unknown", "reason": "missing candidate id"}); continue
        if cid in seen:
            rejected.append({"id": cid, "reason": "duplicate candidate id"}); continue
        seen.add(cid)
        missing = [key for key in required if key not in item]
        if missing:
            rejected.append({"id": cid, "reason": "missing fields: " + ", ".join(missing)}); continue
        if not isinstance(item["title"], str) or not item["title"].strip():
            rejected.append({"id": cid, "reason": "title must be non-empty"}); continue
        if item["dependencies_satisfied"] is not True:
            rejected.append({"id": cid, "reason": "dependencies are not verified satisfied"}); continue
        if not isinstance(item["blockers"], list) or item["blockers"]:
            rejected.append({"id": cid, "reason": "blockers are present or invalid"}); continue
        if item["authorization_state"] != "authorized_for_planning":
            rejected.append({"id": cid, "reason": "planning authorization is not explicit"}); continue
        try:
            v, r, e, ready, confidence = [bounded(item[k], k) for k in ("value", "risk", "effort", "readiness", "confidence")]
        except ValueError as exc:
            rejected.append({"id": cid, "reason": str(exc)}); continue
        score = round(.30*v + .25*ready + .20*confidence + .15*(1-r) + .10*(1-e), 6)
        ranked.append({"id": cid, "title": item["title"], "score": score,
                       "score_inputs": {"value":v,"risk":r,"effort":e,"readiness":ready,"confidence":confidence},
                       "recommendation": "next_candidate_for_human_review", "execution_authorized": False})
    ranked.sort(key=lambda x: (-x["score"], x["id"]))
    for rank, item in enumerate(ranked, 1): item["rank"] = rank
    return {"schema_version":VERSION,"engine":"agnostic-next-meaningful-milestone",
            "result":"ranked" if ranked else "no_actionable_candidate",
            "recommendations":ranked,"rejected_candidates":rejected,
            "policy":"deterministic heuristic; human review required; no approval or execution"}

def evaluate_completion(objective: Mapping[str, Any]) -> dict[str, Any]:
    oid, criteria = objective.get("objective_id"), objective.get("criteria")
    if not isinstance(oid, str) or not oid.strip(): raise ValueError("objective_id must be non-empty")
    if not isinstance(criteria, list) or not criteria:
        return {"schema_version":VERSION,"engine":"agnostic-objective-completion","objective_id":oid,
                "verdict":"inconclusive","reason":"explicit acceptance criteria are required","completion_proven":False}
    seen, normalized = set(), []
    for item in criteria:
        if not isinstance(item, Mapping): raise ValueError("each criterion must be an object")
        cid, state = item.get("id"), item.get("state")
        if not isinstance(cid, str) or not cid.strip() or cid in seen: raise ValueError("criterion ids must be unique non-empty strings")
        seen.add(cid)
        if state not in STATES: raise ValueError(f"criterion {cid} has unsupported state")
        required = item.get("required", True)
        if not isinstance(required, bool): raise ValueError(f"criterion {cid} required must be boolean")
        refs = item.get("evidence_refs", [])
        if not isinstance(refs, list) or any(not isinstance(x, str) or not x.strip() for x in refs):
            raise ValueError(f"criterion {cid} evidence_refs must contain non-empty strings")
        normalized.append({"id":cid,"state":state,"required":required,
            "acceptance_verified":item.get("acceptance_verified") is True,
            "independently_verified":item.get("independently_verified") is True,"evidence_refs":refs})
    req = [x for x in normalized if x["required"]]
    if not req: verdict, reason = "inconclusive", "no required acceptance criteria are declared"
    elif any(x["state"]=="failed" for x in req): verdict, reason = "failed", "a required criterion failed"
    elif any(x["state"]=="blocked" for x in req): verdict, reason = "blocked", "a required criterion is blocked"
    elif all(x["state"]=="satisfied" for x in req):
        missing = [x["id"] for x in req if not (x["acceptance_verified"] and x["independently_verified"] and x["evidence_refs"])]
        if missing: verdict, reason = "inconclusive", "acceptance or independent evidence missing for: " + ", ".join(missing)
        else: verdict, reason = "completed", "all required criteria have verified acceptance and independent evidence"
    elif any(x["state"]=="satisfied" for x in req): verdict, reason = "partial", "some required criteria are satisfied"
    else: verdict, reason = "incomplete", "required criteria remain unsatisfied"
    return {"schema_version":VERSION,"engine":"agnostic-objective-completion","objective_id":oid,
            "verdict":verdict,"reason":reason,"completion_proven":verdict=="completed",
            "criteria":normalized,"operation_or_workflow_terminal_state_is_not_acceptance":True}

def assess_trust_evidence(envelope: Mapping[str, Any], now: datetime | None = None, max_age_seconds: int = 86400) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    fields = ("subject","claim","source","issuer","observed_at","expires_at","scope","verifier","provenance","digest","reported_state")
    errors = ["missing required fields: " + ", ".join(k for k in fields if envelope.get(k) in (None,"",[],{}))] if any(envelope.get(k) in (None,"",[],{}) for k in fields) else []
    reported = envelope.get("reported_state","unknown")
    if reported not in TRUST: errors.append("reported_state is unsupported")
    digest = envelope.get("digest")
    if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest.lower()):
        errors.append("digest must be a 64-character SHA-256 hex value")
    stamps = {}
    for key in ("observed_at","expires_at"):
        value = envelope.get(key)
        if isinstance(value,str):
            try:
                stamp = datetime.fromisoformat(value.replace("Z","+00:00"))
                if stamp.tzinfo is None: raise ValueError("timezone required")
                stamps[key] = stamp
            except ValueError: errors.append(key + " must be ISO-8601 with timezone")
    if isinstance(max_age_seconds,bool) or not isinstance(max_age_seconds,int) or max_age_seconds < 0:
        errors.append("max_age_seconds must be a non-negative integer")
    assessment = "incomplete" if errors else "structurally_valid"
    if not errors and len(stamps)==2:
        if stamps["expires_at"] <= now or (now-stamps["observed_at"]).total_seconds() > max_age_seconds: assessment="stale"
        elif stamps["observed_at"] > now: assessment="unknown"; errors.append("observed_at is in the future")
    subject = envelope.get("subject")
    subject_digest = hashlib.sha256(json.dumps(subject,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest() if subject is not None else None
    return {"schema_version":VERSION,"engine":"agnostic-live-trust-evidence","assessment":assessment,
        "reported_state":reported if reported in TRUST else "unknown","reported_state_is_not_authenticated":True,
        "errors":errors,"subject_digest":subject_digest,"live_collection_performed":False,
        "issuer_signature_verified":False,"revocation_checked":False,"authorization_granted":False,
        "limitations":["Shape and freshness only; no live collection.",
        "Issuer, verifier, digest, and reported state are not authenticated by this evaluator.",
        "Provider adapters, trust-root/signature verification, revocation, replay defense, and independent read-back remain unimplemented."]}

def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("mode",choices=("milestones","completion","trust")); parser.add_argument("input"); parser.add_argument("--output")
    args=parser.parse_args()
    try:
        data=json.loads(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("input must be a JSON object")
        if args.mode=="milestones":
            candidates=data.get("candidates")
            if not isinstance(candidates, list):
                raise ValueError("milestones input must contain a candidates array")
            result=recommend_milestones(candidates)
        elif args.mode=="completion":
            result=evaluate_completion(data)
        else:
            result=assess_trust_evidence(data)
        rendered=json.dumps(result,indent=2,sort_keys=True)+"\n"
    except (OSError,json.JSONDecodeError,ValueError,TypeError) as exc:
        print(f"progress-verdicts: rejected: {exc}",file=sys.stderr); return 1
    if args.output: Path(args.output).write_text(rendered,encoding="utf-8")
    else: sys.stdout.write(rendered)
    return 0
if __name__=="__main__": raise SystemExit(main())
