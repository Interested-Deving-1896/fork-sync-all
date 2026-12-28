#!/usr/bin/env python3
"""Offline PR/MR operator assistance. No provider access or write capability."""
import argparse, json, re, sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

VERSION="1.0.0"
SECRET=re.compile(r"(?:secret|password|passwd|token|private.?key|access.?key|client.?secret|api.?key)",re.I)
def nonempty(v): return isinstance(v,str) and bool(v.strip())
def valid_sha(v): return isinstance(v,str) and re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}",v) is not None
def valid_time(v):
    if not nonempty(v): return False
    try:
        parsed=datetime.fromisoformat(v.replace("Z","+00:00"))
        return parsed.tzinfo is not None and parsed.utcoffset() is not None
    except (ValueError,AttributeError,TypeError): return False

def assess_branch_update(o):
    if not isinstance(o,dict): o={}
    src,tgt=o.get("source",{}),o.get("target",{})
    ev,policy=o.get("comparison_evidence"),o.get("policy",{})
    if not isinstance(src,dict): src={}
    if not isinstance(tgt,dict): tgt={}
    if not isinstance(policy,dict): policy={}
    source_identity=src.get("repository_identity",o.get("repository_identity"))
    target_identity=tgt.get("repository_identity",o.get("repository_identity"))
    relation=ev.get("relation") if isinstance(ev,dict) and isinstance(ev.get("relation"),str) else "unknown"
    complete=o.get("inventory_complete") is True and o.get("pagination_complete") is True
    state,reason="unknown","Evidence is incomplete or ambiguous."
    if o.get("inaccessible") is True: state,reason="inaccessible","Provider evidence is inaccessible."
    elif o.get("stale") is True or not valid_time(o.get("observed_at")): state,reason="stale","Observation is stale or lacks a valid timestamp."
    elif not complete: state,reason="unknown","Inventory or pagination is incomplete."
    elif not all(nonempty(x) for x in (o.get("provider"),source_identity,target_identity,o.get("change_request_id"),src.get("ref"),tgt.get("ref"))) or not all(valid_sha(x) for x in (src.get("sha"),tgt.get("sha"))): state,reason="unknown","Repository identities, refs, or immutable SHAs are missing or invalid."
    elif not isinstance(ev,dict) or ev.get("complete") is not True or not nonempty(ev.get("reference")): state,reason="unknown","Complete provider-native comparison evidence is unavailable."
    elif ev.get("head_sha")!=src.get("sha") or ev.get("base_sha")!=tgt.get("sha"): state,reason="stale","Comparison evidence does not match observed head/base SHAs."
    elif policy.get("update_required") is True and policy.get("source")=="repository_policy" and isinstance(policy.get("evidence"),list) and policy["evidence"] and relation in {"behind","diverged"}: state,reason="update_required","Repository policy and SHA-bound comparison evidence require an update."
    elif policy.get("update_recommended") is True and ev.get("relation") in {"behind","diverged"}: state,reason="update_recommended","Update is recommended, not established as required."
    elif relation in {"equal","ahead"}: state,reason="up_to_date","Complete comparison shows source is not behind target."
    elif ev.get("relation") in {"behind","diverged"}: state,reason="unknown","Behind/diverged relation alone does not establish a required update."
    route_ok=nonempty(o.get("implemented_update_route")) and o.get("route_verified") is True
    actionable=state=="update_required" and route_ok
    if state=="update_required" and not route_ok: reason+=" No verified implemented route; excluded from actionable results."
    r=o.get("merge_readiness",{})
    if not isinstance(r,dict): r={}
    allowed={"checks":{"success","failure","pending","missing","unknown","incomplete"},"reviews":{"satisfied","required","stale","unknown","incomplete"},"codeowners":{"satisfied","required","unknown","incomplete"},"draft":{True,False,"unknown"},"conflicts":{"none","present","unknown"},"protection":{"satisfied","blocked","unknown","inaccessible"},"freshness":{"current","stale","unknown"}}
    dims={k:(r.get(k) if isinstance(r.get(k),(str,bool)) and r.get(k) in allowed[k] else "unknown") for k in allowed}
    ready=(dims["checks"]=="success" and dims["reviews"]=="satisfied" and dims["codeowners"]=="satisfied" and dims["draft"] is False and dims["conflicts"]=="none" and dims["protection"]=="satisfied" and dims["freshness"]=="current")
    explicitly_blocked=(dims["checks"]=="failure" or dims["reviews"]=="required" or dims["codeowners"]=="required" or dims["draft"] is True or dims["conflicts"]=="present" or dims["protection"]=="blocked")
    incomplete=any(dims[k]=="incomplete" for k in ("checks","reviews","codeowners","protection"))
    overall="ready" if ready else ("stale" if dims["freshness"]=="stale" else ("not_ready" if explicitly_blocked else ("incomplete" if incomplete else "unknown")))
    policy_evidence=policy.get("evidence",[])
    if not isinstance(policy_evidence,list): policy_evidence=[]
    policy_evidence=[x for x in policy_evidence if isinstance(x,str)]
    identity=o.get("repository_identity") if nonempty(o.get("repository_identity")) else None
    request_id=o.get("change_request_id") if nonempty(o.get("change_request_id")) else None
    provider=o.get("provider") if isinstance(o.get("provider"),str) and o.get("provider") in {"github","gitlab","other","unknown"} else "unknown"
    source_ref=src.get("ref") if nonempty(src.get("ref")) else None
    target_ref=tgt.get("ref") if nonempty(tgt.get("ref")) else None
    source_sha=src.get("sha") if valid_sha(src.get("sha")) else None
    target_sha=tgt.get("sha") if valid_sha(tgt.get("sha")) else None
    observed_at=o.get("observed_at") if valid_time(o.get("observed_at")) else None
    return {"schema_version":VERSION,"provider":provider,"repository":{"identity":identity},"change_request":{"id":request_id},"source":{"repository_identity":source_identity if nonempty(source_identity) else None,"ref":source_ref,"sha":source_sha},"target":{"repository_identity":target_identity if nonempty(target_identity) else None,"ref":target_ref,"sha":target_sha},"observed_at":observed_at,"inventory_complete":complete,"update_assessment":{"state":state,"reason":reason,"policy_evidence":policy_evidence,"implemented_route":o.get("implemented_update_route") if route_ok else None,"route_verified":route_ok},"merge_readiness":{"overall":overall,**dims},"actionable":actionable,"evidence":[{"kind":"provider_comparison","reference":ev["reference"],"observed_at":observed_at}] if isinstance(ev,dict) and nonempty(ev.get("reference")) and observed_at else [],"exclusion_reason":None if actionable else reason}

def redact(v):
    if isinstance(v,dict): return {k:("[REDACTED]" if SECRET.search(k) else redact(x)) for k,x in v.items()}
    if isinstance(v,list): return [redact(x) for x in v]
    if isinstance(v,str): return re.sub(r"(?i)\b(password|passwd|token|secret|api[_-]?key)\s*[:=]\s*\S+",r"\1=[REDACTED]",v)
    return v

GROUPS=("blocking_now","before_merge","before_release_deployment","recommended","external_party","unknown")
def evaluate_human_requirements(requirements):
    if not isinstance(requirements,list): requirements=[]
    by_id={}
    for raw in requirements:
        item=redact(raw) if isinstance(raw,dict) else {"rationale":"Malformed requirement input.","provenance":[],"state":"unknown","requiredness":"unknown","owner_type":"unknown"}
        rid=item.get("requirement_id")
        if not nonempty(rid): rid="unknown:"+str(len(by_id)); item["requirement_id"]=rid; item["state"]="unknown"
        item["provenance"]=[v for v in item.get("provenance",[]) if isinstance(v,str)] if isinstance(item.get("provenance",[]),list) else []
        if not isinstance(item.get("rationale"),str): item["rationale"]="Requirement evidence is incomplete."
        if not isinstance(item.get("state"),str) or item.get("state") not in {"open","blocked","waiting","satisfied","waived_with_authority","expired","unknown","unverified"}: item["state"]="unknown"
        if not isinstance(item.get("requiredness"),str) or item.get("requiredness") not in {"required","recommended","optional","unknown"}: item["requiredness"]="unknown"
        if not isinstance(item.get("owner_type"),str) or item.get("owner_type") not in {"human","automation","external_party","unknown"}: item["owner_type"]="unknown"
        if item.get("blocking_phase") not in {"now","before_merge","before_release","before_deployment","unknown"}: item["blocking_phase"]="unknown"
        completion=item.get("completion_evidence")
        completion_refs=[v for v in completion if nonempty(v)] if isinstance(completion,list) else []
        if item.get("state")=="satisfied" and (item.get("completion_verified") is not True or not completion_refs): item["state"]="unverified"
        if item.get("state")=="waived_with_authority" and not (nonempty(item.get("waiver_evidence")) and nonempty(item.get("waiver_authority"))): item["state"]="unknown"
        if rid in by_id:
            old=by_id[rid]
            old["provenance"]=sorted(set(old["provenance"])|set(item["provenance"]))
            conflict_fields=("state","requiredness","owner_type","blocking_phase","category","provider","responsible_role","target")
            conflicts=[field for field in conflict_fields if old.get(field)!=item.get(field)]
            if conflicts:
                old["state"]="unknown"
                for field in conflicts:
                    if field=="blocking_phase": old[field]="unknown"
                    elif field in {"requiredness","owner_type","provider","responsible_role"}: old[field]="unknown"
                    elif field=="category": old[field]="other"
                    elif field=="target": old.pop(field,None)
                old["rationale"]="Conflicting observations for "+", ".join(conflicts)+"; manual verification required."
                old["conflicting_fields"]=conflicts
        else: by_id[rid]=item
    groups={g:[] for g in GROUPS}
    for x in by_id.values():
        state,req,owner,phase=x.get("state","unknown"),x.get("requiredness","unknown"),x.get("owner_type","unknown"),x.get("blocking_phase")
        if state in {"satisfied","waived_with_authority"}: group="recommended" if req=="recommended" else "unknown"
        elif state in {"unknown","unverified","expired"} or req=="unknown": group="unknown"
        elif owner=="external_party": group="external_party"
        elif phase=="now": group="blocking_now"
        elif phase=="before_merge": group="before_merge"
        elif phase in {"before_release","before_deployment"}: group="before_release_deployment"
        else: group="recommended" if req=="recommended" else "unknown"
        groups[group].append(x)
    for values in groups.values(): values.sort(key=lambda x:x.get("requirement_id",""))
    return {"schema_version":VERSION,"total_unique":len(by_id),"groups":groups,"items":sorted(by_id.values(),key=lambda x:x.get("requirement_id",""))}

def build_report(observations,requirements):
    observations=observations if isinstance(observations,list) else []
    requirements=requirements if isinstance(requirements,list) else []
    assessments=[assess_branch_update(x) for x in observations]
    human=evaluate_human_requirements(requirements)
    return {"schema_version":VERSION,"generated_at":datetime.now(timezone.utc).isoformat(),"branch_update":{"total":len(assessments),"actionable":[x for x in assessments if x["actionable"]],"assessments":assessments,"counts":dict(sorted(Counter(x["update_assessment"]["state"] for x in assessments).items()))},"human_requirements":human,"safety":{"read_only":True,"provider_writes_performed":False,"workflow_dispatch_performed":False,"approvals_submitted":False,"secret_values_emitted":False,"authorization_authority":"#1011","lifecycle_state":"pending_unregistered_unbound"}}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("input",type=Path); p.add_argument("--output",type=Path); a=p.parse_args()
    data=json.loads(a.input.read_text())
    if not isinstance(data,dict): data={}
    out=json.dumps(build_report(data.get("observations",[]),data.get("requirements",[])),indent=2,sort_keys=True)+"\n"
    a.output.write_text(out) if a.output else sys.stdout.write(out)
if __name__=="__main__": main()
