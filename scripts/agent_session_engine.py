#!/usr/bin/env python3
"""Offline-only provider-neutral agent-session snapshot normalizer."""
from __future__ import annotations
import argparse, hashlib, json, sys
from datetime import datetime
from pathlib import Path
from typing import Any

STATES={"created","queued","active","waiting_for_input","completed","failed","cancelled","stopped","archived","stale","unknown","unsupported"}
CAPS={"supported","unsupported","unknown","human_mediated"}
INTENTS={"steer","resume","stop","archive","approve","reject"}
FORBIDDEN={"prompt","prompts","response","responses","transcript","transcripts","chain_of_thought","reasoning_trace","tool_arguments","tool_args","secret","token","password","private_key","cookie"}
class SnapshotError(ValueError): pass

def reject_sensitive(v: Any, path: str="$") -> None:
    if isinstance(v,dict):
        for k,x in v.items():
            if str(k).strip().lower().replace("-","_") in FORBIDDEN: raise SnapshotError(f"prohibited sensitive field: {path}.{k}")
            reject_sensitive(x,f"{path}.{k}")
    elif isinstance(v,list):
        for i,x in enumerate(v): reject_sensitive(x,f"{path}[{i}]")

def nonempty(v: Any) -> bool: return isinstance(v,str) and bool(v.strip())
def valid_time(v: Any) -> bool:
    if not nonempty(v): return False
    try: datetime.fromisoformat(v.replace("Z","+00:00")); return True
    except ValueError: return False

def normalize_snapshot(s: dict[str,Any]) -> dict[str,Any]:
    if not isinstance(s,dict): raise SnapshotError("snapshot must be an object")
    reject_sensitive(s)
    if type(s.get("schema_version")) is not int or s["schema_version"]!=1: raise SnapshotError("schema_version must be integer 1")
    req=("snapshot_id","observed_at","provider","account","session_id","state")
    missing=[k for k in req if not nonempty(s.get(k))]
    if missing: raise SnapshotError("missing required fields: "+", ".join(missing))
    if not valid_time(s["observed_at"]): raise SnapshotError("observed_at must be ISO-8601")
    if s["state"] not in STATES: raise SnapshotError("unrecognized normalized session state")
    for k in ("repository","workspace","base_revision"):
        if s.get(k) is not None and not nonempty(s[k]): raise SnapshotError(f"{k} must be non-empty when supplied")
    sm=s.get("session_mode","unknown"); am=s.get("tool_approval_mode","unknown")
    if not nonempty(sm) or not nonempty(am): raise SnapshotError("session_mode and tool_approval_mode must be non-empty")
    rc=s.get("capabilities",{})
    if not isinstance(rc,dict): raise SnapshotError("capabilities must be an object")
    caps={}
    for k,v in sorted(rc.items()):
        if not nonempty(k) or v not in CAPS: raise SnapshotError(f"invalid capability: {k!r}")
        caps[k]=v
    raw=s.get("events",[])
    if not isinstance(raw,list): raise SnapshotError("events must be an array")
    seen=set(); events=[]; dup=[]; prevseq=prevtime=None; ordering=False
    for e in raw:
        if not isinstance(e,dict): raise SnapshotError("each event must be an object")
        eid,typ,when=e.get("event_id"),e.get("event_type"),e.get("occurred_at")
        if not nonempty(eid) or not nonempty(typ) or not valid_time(when): raise SnapshotError("event requires event_id, event_type, occurred_at")
        if eid in seen: dup.append(eid); continue
        seen.add(eid); seq=e.get("sequence")
        if seq is not None and (type(seq) is not int or seq<0): raise SnapshotError("event sequence must be non-negative integer")
        if seq is not None and prevseq is not None and seq<=prevseq: ordering=True
        if prevtime is not None and when<prevtime: ordering=True
        if seq is not None: prevseq=seq
        prevtime=when
        digest=hashlib.sha256("\0".join((s["provider"],s["session_id"],eid)).encode()).hexdigest()
        events.append({"event_id":eid,"normalized_event_id":digest,"event_type":typ,"occurred_at":when,"sequence":seq,
          "reported_state":e.get("reported_state") if e.get("reported_state") in STATES else "unknown",
          "source_revision":e.get("source_revision") if nonempty(e.get("source_revision")) else None})
    ri=s.get("requested_intents",[])
    if not isinstance(ri,list): raise SnapshotError("requested_intents must be an array")
    intents=[]
    for i in ri:
        if not isinstance(i,dict) or i.get("intent") not in INTENTS or not nonempty(i.get("capability")): raise SnapshotError("invalid requested intent")
        intents.append({"intent":i["intent"],"capability":i["capability"],"status":caps.get(i["capability"],"unknown"),"execution_performed":False})
    p=s.get("provenance",{})
    if not isinstance(p,dict): raise SnapshotError("provenance must be an object")
    corr=s.get("correlation_ids",[])
    if not isinstance(corr,list) or any(not nonempty(x) for x in corr): raise SnapshotError("correlation_ids must contain non-empty strings")
    return {
      "schema_version":1,"engine":"agnostic-agent-session","snapshot_id":s["snapshot_id"],"observed_at":s["observed_at"],
      "provider":s["provider"],"account":s["account"],"repository":s.get("repository"),"workspace":s.get("workspace"),
      "session_id":s["session_id"],"parent_operation_id":s.get("parent_operation_id"),
      "correlation_ids":sorted(set(corr)),"base_revision":s.get("base_revision"),
      "agent_id":s.get("agent_id"),"model_id":s.get("model_id"),"harness_id":s.get("harness_id"),"runner_profile_id":s.get("runner_profile_id"),
      "session_mode":sm,"tool_approval_mode":am,"state":s["state"],"capabilities":caps,"events":events,
      "duplicate_event_ids":sorted(set(dup)),"event_ordering":"unverified" if ordering else "as_supplied",
      "requested_intents":intents,"provenance":{"source":p.get("source","caller_supplied_snapshot"),"source_revision":p.get("source_revision"),"trust":"unverified_observation"},
      "privacy":{"transcripts_ingested":False,"prompts_ingested":False,"responses_ingested":False,"chain_of_thought_collected":False,"private_logs_ingested":False},
      "verification":{"session_completion_is_task_verification":False,"agent_output_is_verified_evidence":False,"independent_verification_required":True},
      "authorization":{"authorization_authority":"FSA #1011","execution_authorized":False,"provider_control_authorized":False,"workflow_dispatch_authorized":False},
      "side_effects":{"read_only":True,"network_calls":False,"provider_writes":False,"session_control_performed":False,"dispatch_performed":False,"registry_activation_performed":False}}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--input",required=True); a=p.parse_args()
    try: r=normalize_snapshot(json.loads(Path(a.input).read_text(encoding="utf-8")))
    except (OSError,json.JSONDecodeError,SnapshotError) as e: print(f"agent-session-engine: {e}",file=sys.stderr); return 2
    sys.stdout.write(json.dumps(r,indent=2,sort_keys=True)+"\n"); return 0
if __name__=="__main__": raise SystemExit(main())
