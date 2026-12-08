#!/usr/bin/env python3
"""Offline, deterministic and fail-closed base/overlay proposal planner."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CLASSIFICATIONS = {"base_shared", "overlay_specific", "candidate_shared", "security_sensitive", "documentation_only"}
DIRECTIONS = {"base_to_overlay", "overlay_to_base", "overlay_to_overlay"}
GENERALIZABLE = {"base_shared", "candidate_shared", "documentation_only"}
GATES = {"immutable_provenance", "explicit_capability_compatibility", "exclusions_enforced",
"license_review_when_applicable", "conflict_stops_propagation", "target_validation_required",
"unknown_capabilities_fail_closed", "no_auto_merge", "no_force_push", "artifact_isolation", "idempotent_change_lineage"}

class ContractError(ValueError):
    pass

def _strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value)

def validate_policy(p: Any) -> list[str]:
    e=[]
    if not isinstance(p,dict): return ["policy root must be an object"]
    if p.get("contract_version") != 1: e.append("contract_version must be 1")
    if p.get("engine") != "bidirectional-base-overlay-sync": e.append("unsupported engine")
    if not isinstance(p.get("family"),str) or not p["family"].strip(): e.append("family must be non-empty")
    if p.get("mode") != "proposal_only": e.append("mode must be proposal_only")
    if p.get("promotion") != "pull_request_review_required": e.append("promotion must require pull request review")
    expected={"base_to_overlay":"candidate_pr_per_eligible_overlay","overlay_to_base":"candidate_pr_if_generalizable","overlay_to_overlay":"prohibited_directly_route_via_base"}
    if p.get("directions") != expected: e.append("directions violate the base-mediated routing contract")
    gates=p.get("gates")
    if not isinstance(gates,dict): e.append("gates must be an object")
    else:
        for g in sorted(GATES):
            if gates.get(g) is not True: e.append("required safety gate must be true: "+g)
    overlays=p.get("overlays")
    if not isinstance(overlays,list) or not overlays: e.append("overlays must be a non-empty array")
    else:
        seen=set()
        for i,o in enumerate(overlays):
            prefix=f"overlays[{i}]"
            if not isinstance(o,dict): e.append(prefix+" must be an object"); continue
            oid=o.get("id")
            if not isinstance(oid,str) or not oid.strip(): e.append(prefix+".id must be non-empty")
            elif oid in seen: e.append("duplicate overlay id: "+oid)
            else: seen.add(oid)
            if not isinstance(o.get("enabled_for_fanout"),bool): e.append(prefix+".enabled_for_fanout must be boolean")
            if o.get("direct_sibling_sync") is not False: e.append(prefix+".direct_sibling_sync must be false")
            if o.get("validation") not in {"not_run","passed","failed","unknown"}: e.append(prefix+".validation is invalid")
            for field in ("capabilities","exclusions"):
                if not _strings(o.get(field,[])): e.append(prefix+"."+field+" must be an array of strings")
    return e

def classify_change(c: Any) -> dict[str,Any]:
    if not isinstance(c,dict): raise ContractError("change must be an object")
    for f in ("change_id","origin_overlay","revision","classification","paths"):
        if f not in c: raise ContractError("missing change field: "+f)
    if not isinstance(c["change_id"],str) or not c["change_id"].strip(): raise ContractError("change_id must be non-empty")
    if not isinstance(c["origin_overlay"],str) or not c["origin_overlay"].strip(): raise ContractError("origin_overlay must be non-empty")
    if not isinstance(c["revision"],str) or not c["revision"].strip(): raise ContractError("revision must be immutable")
    if c["classification"] not in CLASSIFICATIONS: raise ContractError("unknown classification")
    if not _strings(c["paths"]): raise ContractError("paths must be non-empty strings")
    reasons=[]
    if c.get("provenance_verified") is not True: reasons.append("provenance missing or unverified")
    if c.get("license_review") not in {"approved","not_required"}: reasons.append("license review missing or uncertain")
    if c.get("conflict") is not False: reasons.append("conflict state not verified clear")
    if c["classification"]=="security_sensitive" and c.get("security_review")!="approved": reasons.append("restricted security review not approved")
    if c["classification"]=="overlay_specific": reasons.append("overlay-specific change cannot be promoted to base")
    if c["classification"] in GENERALIZABLE and c.get("generalizable") is not True: reasons.append("generalizability not explicitly established")
    if c.get("lineage") is not None and not _strings(c["lineage"]): reasons.append("lineage must be an array of stable change IDs")
    return {"change_id":c["change_id"],"classification":c["classification"],"eligible_for_base_promotion":not reasons and c["classification"] in GENERALIZABLE,"reasons":reasons}

def _excluded(path: str, patterns: list[str]) -> bool:
    return any(path==x or path.startswith(x.rstrip("/")+"/") for x in patterns)

def build_plan(policy: Any, change: Any, direction: str, existing_change_ids: list[str]|None=None, target_overlay: str|None=None) -> dict[str,Any]:
    errors=validate_policy(policy)
    if errors: raise ContractError("; ".join(errors))
    if direction not in DIRECTIONS: raise ContractError("unsupported direction")
    c=classify_change(change)
    lineage=change.get("lineage",[]) if _strings(change.get("lineage",[])) else []
    if c["change_id"] in set(existing_change_ids or []) or c["change_id"] in lineage:
        return {"schema_version":1,"family":policy["family"],"direction":direction,"status":"already_proposed","change_id":c["change_id"],"plans":[],"execution":"none","auto_merge":False,"force_push":False}
    plans=[]
    if direction=="overlay_to_base":
        ok=c["eligible_for_base_promotion"]
        plans.append({"target":"base","operation":"candidate_pull_request" if ok else "none","status":"planned" if ok else "blocked","reasons":c["reasons"],"change_id":c["change_id"],"source_revision":change["revision"]})
    elif direction=="overlay_to_overlay":
        if not target_overlay or target_overlay==change["origin_overlay"]: raise ContractError("a distinct target overlay is required")
        if not any(o["id"]==target_overlay and o["enabled_for_fanout"] for o in policy["overlays"]): raise ContractError("target overlay is not enabled: "+target_overlay)
        ok=c["eligible_for_base_promotion"]
        plans.append({"target":"base","operation":"candidate_pull_request" if ok else "none","status":"planned" if ok else "blocked","route":"overlay_to_base_then_base_to_target","target_overlay":target_overlay,"reasons":c["reasons"],"change_id":c["change_id"],"source_revision":change["revision"]})
    else:
        targets=[o for o in policy["overlays"] if o["enabled_for_fanout"]]
        if target_overlay:
            targets=[o for o in targets if o["id"]==target_overlay]
            if not targets: raise ContractError("target overlay is not enabled: "+target_overlay)
        for o in targets:
            reasons=[]
            if change.get("lineage") is not None and not _strings(change.get("lineage")): reasons.append("lineage is malformed")
            if change["classification"]=="overlay_specific": reasons.append("overlay-specific change cannot be fanned out")
            if o["id"]==change["origin_overlay"]: reasons.append("origin overlay is not its own fan-out target")
            if change.get("provenance_verified") is not True: reasons.append("provenance missing or unverified")
            if change.get("license_review") not in {"approved","not_required"}: reasons.append("license review not approved")
            if change.get("conflict") is not False: reasons.append("conflict state not verified clear")
            required=change.get("required_capabilities")
            if not _strings(required): reasons.append("required_capabilities must be explicitly declared")
            else:
                missing=sorted(set(required)-set(o.get("capabilities",[])))
                if missing: reasons.append("target capabilities missing or unknown: "+", ".join(missing))
            if any(_excluded(path,o.get("exclusions",[])) for path in change["paths"]): reasons.append("changed path is excluded by target policy")
            if change["classification"]=="security_sensitive" and change.get("security_review")!="approved": reasons.append("restricted security review not approved")
            validation=change.get("target_validation")
            if not isinstance(validation,dict) or validation.get(o["id"])!="passed": reasons.append("target-specific validation has not passed")
            plans.append({"target":o["id"],"operation":"candidate_pull_request" if not reasons else "none","status":"planned" if not reasons else "blocked","reasons":reasons,"change_id":c["change_id"],"source_revision":change["revision"]})
    ready=any(x["status"]=="planned" for x in plans)
    return {"schema_version":1,"family":policy["family"],"direction":direction,"status":"planned" if ready else ("blocked" if plans else "no_targets"),"change_id":c["change_id"],"lineage":lineage+[c["change_id"]],"plans":plans,"execution":"none","dry_run":True,"auto_merge":False,"force_push":False,"artifact_reuse":False}

def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--policy",required=True); ap.add_argument("--change",required=True)
    ap.add_argument("--direction",required=True,choices=sorted(DIRECTIONS))
    ap.add_argument("--existing"); ap.add_argument("--target-overlay")
    a=ap.parse_args()
    try:
        p=json.loads(Path(a.policy).read_text()); c=json.loads(Path(a.change).read_text())
        old=json.loads(Path(a.existing).read_text()) if a.existing else []
        if not isinstance(old,list) or not all(isinstance(x,str) for x in old): raise ContractError("existing IDs must be an array of strings")
        report=build_plan(p,c,a.direction,old,a.target_overlay)
    except (OSError,json.JSONDecodeError,ContractError) as exc:
        print(json.dumps({"status":"invalid","error":str(exc)},indent=2)); return 2
    print(json.dumps(report,indent=2,sort_keys=True)); return 0

if __name__=="__main__": sys.exit(main())
