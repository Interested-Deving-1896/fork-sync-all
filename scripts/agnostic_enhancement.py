#!/usr/bin/env python3
"""Evidence-aware enhancement proposal evaluator; never applies proposed changes."""
from __future__ import annotations
import argparse, json
from pathlib import Path

class EnhancementError(ValueError): pass
RISK={"low":1,"medium":2,"high":3,"critical":4}
def evaluate_enhancements(doc: object) -> dict:
    if not isinstance(doc,dict) or doc.get("schema_version")!="1.0.0":
        raise EnhancementError("unsupported enhancement input schema")
    items=doc.get("enhancements")
    if not isinstance(items,list): raise EnhancementError("enhancements must be an array")
    seen=set(); out=[]
    for x in items:
        if not isinstance(x,dict): raise EnhancementError("enhancement must be an object")
        ident=x.get("id"); title=x.get("title"); risk=x.get("risk")
        if not isinstance(ident,str) or not ident or ident in seen: raise EnhancementError("enhancement IDs must be unique non-empty strings")
        seen.add(ident)
        if not isinstance(title,str) or not title.strip() or risk not in RISK: raise EnhancementError("title and supported risk are required")
        evidence=x.get("evidence",[])
        if not isinstance(evidence,list) or any(not isinstance(v,str) or not v.strip() for v in evidence):
            raise EnhancementError("evidence must be an array of non-empty references")
        blockers=x.get("blockers",[])
        if not isinstance(blockers,list) or any(not isinstance(v,str) or not v.strip() for v in blockers):
            raise EnhancementError("blockers must be an array of non-empty strings")
        status="needs_evidence" if not evidence else ("blocked" if blockers else "proposal_ready")
        out.append({"id":ident,"title":title,"risk":risk,"risk_rank":RISK[risk],
                    "status":status,"evidence":sorted(evidence),"blockers":sorted(blockers)})
    out.sort(key=lambda v:(v["risk_rank"],v["id"]))
    return {"schema_version":"1.0.0","enhancements":out,
            "effects":{"source_changes":False,"provider_writes":False,"dispatch":False,"authorization_bypass":False}}
def main():
    p=argparse.ArgumentParser(); p.add_argument("input",type=Path); a=p.parse_args()
    try: print(json.dumps(evaluate_enhancements(json.loads(a.input.read_text())),sort_keys=True))
    except (OSError,json.JSONDecodeError,EnhancementError) as e: p.error(str(e))
if __name__=="__main__": main()
