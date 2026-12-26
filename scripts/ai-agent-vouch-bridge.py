#!/usr/bin/env python3
"""Emit a redacted, explicitly unverified AI-agent context record for Vouch."""
from __future__ import annotations
import argparse, json, os, re, sys
IDENT=re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._:/@+-]{0,127}$")
REPOSITORY=re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
def build_record(args):
    for field in ("agent","principal","workflow"):
        if not IDENT.fullmatch(getattr(args,field)): raise ValueError(f"{field} must be a non-empty identifier")
    if not REPOSITORY.fullmatch(args.repository): raise ValueError("repository must use owner/name form")
    if args.run_id and not args.run_id.isdigit(): raise ValueError("run-id must be numeric")
    return {"schema_version":"1.0","bridge_id":"fsa.ai-agent.vouch","status":"context_unverified",
      "agent":{"id":args.agent,"identity_status":"not_authenticated"},
      "human_sponsor":{"id":args.principal,"identity_status":"not_verified"},
      "execution":{"repository":args.repository,"workflow":args.workflow,"run_id":args.run_id or None},
      "assessment":{"agent_output":"advisory_only","human_vouch":"not_evaluated","trust_tier":"unchanged","contributor_trust":"unchanged","authorization":"not_granted"},
      "safety":{"registry_mutation":False,"trust_change":False,"token_minting":False,"provider_dispatch":False,"operation_authorization":False}}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--agent",default=os.environ.get("FSA_AGENT_ID","unspecified-agent"))
    p.add_argument("--principal",default=os.environ.get("FSA_AGENT_SPONSOR",os.environ.get("GITHUB_ACTOR","")))
    p.add_argument("--repository",default=os.environ.get("GITHUB_REPOSITORY",""))
    p.add_argument("--workflow",default=os.environ.get("GITHUB_WORKFLOW",""))
    p.add_argument("--run-id",default=os.environ.get("GITHUB_RUN_ID",""))
    a=p.parse_args()
    try: record=build_record(a)
    except ValueError as e:
        print(json.dumps({"status":"invalid_context","error":str(e),"authorization":"not_granted"}),file=sys.stderr); return 2
    print(json.dumps(record,sort_keys=True))
    summary=os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary,"a",encoding="utf-8") as f:
            f.write("## FSA AI-agent / Vouch context\n\n| Field | Observation |\n|---|---|\n")
            f.write(f"| Agent | \`{a.agent}\` (identity not authenticated) |\n")
            f.write(f"| Sponsor | \`{a.principal}\` (not verified) |\n")
            f.write(f"| Execution | \`{a.repository}\` / \`{a.workflow}\` / \`{a.run_id or 'n/a'}\` |\n")
            f.write("| Vouch / trust | Not evaluated / unchanged |\n| Authorization | Not granted |\n")
    return 0
if __name__=="__main__": raise SystemExit(main())
