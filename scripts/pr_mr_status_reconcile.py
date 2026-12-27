#!/usr/bin/env python3
"""Deterministic, offline PR/MR status assessment; never authorizes mutations."""
from __future__ import annotations
import json, re, sys
CHECKS={"passed","failed","pending","queued","skipped","neutral","cancelled","timed_out","stale","incomplete","unavailable","unknown"}
REVIEWS={"none_requested","requested","pending","approved","changes_requested","dismissed","stale","not_required","unknown"}
LIFECYCLES={"draft","ready_for_review","closed","merged","unknown"}
MERGEABILITY={"mergeable","conflicting","blocked_by_policy","blocked_by_required_review","blocked_by_checks","blocked_by_draft","blocked_by_branch_update","unavailable","unknown"}
POLICY={"satisfied","blocked","unknown","not_applicable"}
SHA=re.compile(r"^[0-9a-fA-F]{40,64}$")
def _string(value, field):
    if not isinstance(value,str) or not value.strip(): raise ValueError(field+" must be a non-empty string")
def reconcile(s):
    if not isinstance(s,dict): raise ValueError("snapshot must be an object")
    required=("schema_version","repository_id","request_id","head_sha","base_sha","checks","review","lifecycle","mergeability","policy","evidence")
    missing=[k for k in required if k not in s]
    if missing: raise ValueError("missing required fields: "+", ".join(missing))
    if s["schema_version"]!="1.0.0": raise ValueError("unsupported schema_version")
    _string(s["repository_id"],"repository_id"); _string(s["request_id"],"request_id")
    for k,allowed in (("checks",CHECKS),("review",REVIEWS),("lifecycle",LIFECYCLES),("mergeability",MERGEABILITY)):
        if not isinstance(s[k],str) or s[k] not in allowed: raise ValueError("invalid "+k+" state")
    for k in ("head_sha","base_sha"):
        if not isinstance(s[k],str) or not SHA.fullmatch(s[k]): raise ValueError("invalid "+k)
    p,e=s["policy"],s["evidence"]
    if not isinstance(p,dict) or not isinstance(p.get("state"),str) or p["state"] not in POLICY: raise ValueError("invalid policy state")
    if not isinstance(e,dict) or not isinstance(e.get("complete"),bool) or not isinstance(e.get("fresh"),bool): raise ValueError("invalid evidence completeness/freshness")
    _string(e.get("observed_at"),"evidence.observed_at")
    for k in ("head_sha","base_sha"):
        if not isinstance(e.get(k),str) or not SHA.fullmatch(e[k]): raise ValueError("invalid evidence."+k)
    sources=e.get("sources",[])
    if not isinstance(sources,list) or any(not isinstance(x,str) or not x.strip() for x in sources): raise ValueError("evidence.sources must contain non-empty strings")
    match=e["head_sha"].lower()==s["head_sha"].lower() and e["base_sha"].lower()==s["base_sha"].lower()
    valid=e["complete"] and e["fresh"] and match
    reasons=[]
    if not e["complete"]: reasons.append("evidence_incomplete")
    if not e["fresh"]: reasons.append("evidence_stale")
    if not match: reasons.append("revision_mismatch")
    life,review,checks,pstate,merge=s["lifecycle"],s["review"],s["checks"],p["state"],s["mergeability"]
    if life=="draft": disposition="draft"; reasons.append("draft_cannot_be_merged")
    elif life=="closed": disposition="closed"
    elif life=="merged": disposition="merged_verified" if valid else "merged_unverified"
    elif life=="unknown": disposition="unknown"; reasons.append("lifecycle_unknown")
    elif not valid: disposition="partial"
    elif checks!="passed":
        disposition="checks_pending" if checks in {"pending","queued"} else "checks_blocked"; reasons.append("checks_not_passed")
    elif review not in {"approved","not_required"}:
        disposition="awaiting_review" if review in {"none_requested","requested","pending"} else "review_blocked"; reasons.append("review_not_satisfied_or_not_proven")
    elif pstate=="blocked": disposition="policy_blocked"; reasons.append("policy_blocked")
    elif pstate!="satisfied": disposition="policy_unknown"; reasons.append("policy_not_proven_satisfied")
    elif merge!="mergeable":
        disposition="mergeability_unknown" if merge in {"unknown","unavailable"} else "merge_blocked"; reasons.append("mergeability_not_confirmed")
    else: disposition="eligibility_candidate"
    return {"repository_id":s["repository_id"],"request_id":s["request_id"],"head_sha":s["head_sha"],"base_sha":s["base_sha"],
      "dimensions":{"checks":checks,"review":review,"lifecycle":life,"mergeability":merge,"policy":pstate,"evidence":"fresh_complete" if valid else "incomplete_or_stale"},
      "overall_disposition":disposition,"reasons":sorted(set(reasons)),"checks_passed_is_check_only":checks=="passed",
      "eligibility_candidate_is_not_authorization":True,"merge_authorized":False,"mutations_performed":False}
def main():
    try:
        print(json.dumps(reconcile(json.load(sys.stdin)),sort_keys=True,separators=(",",":"))); return 0
    except (ValueError,TypeError,KeyError,json.JSONDecodeError) as exc:
        print(json.dumps({"error":str(exc)},sort_keys=True),file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
