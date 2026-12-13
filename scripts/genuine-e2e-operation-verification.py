#!/usr/bin/env python3
"""Fail-closed evaluator for complete operation evidence; performs no provider actions."""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from datetime import datetime

REQUIRED_STAGES = ("request", "authorization", "preflight", "execution", "postcondition", "evidence_seal")
HEX64 = re.compile(r"^[a-f0-9]{64}$")

def _time(value):
    if not isinstance(value, str) or not value: raise ValueError("missing timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None: raise ValueError("timezone required")
    return parsed

def evaluate(envelope):
    failures = []
    for key in ("operation_id","repository","operation","requested_by","authorization_decision_id","execution_id"):
        if not isinstance(envelope.get(key), str) or not envelope[key].strip(): failures.append("missing:" + key)
    if envelope.get("dry_run") is True: failures.append("dry_run_cannot_be_verified")
    if envelope.get("status") != "completed": failures.append("operation_not_completed")
    try:
        if _time(envelope.get("completed_at")) < _time(envelope.get("started_at")): failures.append("completion_precedes_start")
    except (TypeError, ValueError): failures.append("invalid_operation_timestamps")
    auth = envelope.get("authorization", {})
    if not isinstance(auth,dict) or auth.get("authority")!="FSA-1011" or auth.get("decision")!="allow" or auth.get("operation_id")!=envelope.get("operation_id") or not auth.get("decision_id") or auth.get("decision_id")!=envelope.get("authorization_decision_id"):
        failures.append("operation_bound_1011_authorization_missing")
    stages = envelope.get("stage_results", {})
    if not isinstance(stages,dict): stages={}
    for stage in REQUIRED_STAGES:
        item=stages.get(stage)
        if not isinstance(item,dict) or item.get("status")!="success" or not item.get("evidence_ref"):
            failures.append("stage_not_verified:"+stage)
    artifacts=envelope.get("artifact_digests",[])
    if not isinstance(artifacts,list) or not artifacts: failures.append("artifact_digests_missing")
    elif any(not isinstance(x,dict) or not isinstance(x.get("sha256"),str) or not HEX64.fullmatch(x["sha256"]) for x in artifacts):
        failures.append("invalid_artifact_digest")
    att=envelope.get("trusted_verifier_attestation",{})
    if not isinstance(att,dict) or att.get("status")!="verified" or not att.get("verifier_id") or not att.get("attestation_ref") or att.get("operation_id")!=envelope.get("operation_id"):
        failures.append("trusted_verifier_attestation_missing_or_unbound")
    verified=not failures
    return {"schema_version":"1.0","engine_id":"fsa.agnostic.genuine_e2e_operation_verified",
      "operation_id":envelope.get("operation_id"),"repository":envelope.get("repository"),"operation":envelope.get("operation"),
      "status":"verified" if verified else "not_verified","verification":"complete" if verified else "incomplete",
      "failures":sorted(set(failures)),"authorization_decision_id":envelope.get("authorization_decision_id"),
      "execution_id":envelope.get("execution_id"),
      "evidence_envelope_sha256":hashlib.sha256(json.dumps(envelope,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
      "verified_record_issued":verified,"provider_mutation_performed_by_evaluator":False,
      "trust_changed":False,"authorization_granted_by_evaluator":False}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("evidence",help="JSON path or - for stdin"); a=p.parse_args()
    try:
        raw=sys.stdin.read() if a.evidence=="-" else open(a.evidence,encoding="utf-8").read()
        data=json.loads(raw)
        if not isinstance(data,dict): raise ValueError("evidence must be a JSON object")
        result=evaluate(data)
    except (OSError,ValueError,json.JSONDecodeError) as exc:
        print(json.dumps({"status":"invalid_evidence","verified_record_issued":False,"error":str(exc)},sort_keys=True)); return 2
    print(json.dumps(result,sort_keys=True)); return 0 if result["verified_record_issued"] else 1
if __name__=="__main__": raise SystemExit(main())
