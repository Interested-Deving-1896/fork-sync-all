#!/usr/bin/env python3
"""Offline, deterministic, read-only end-to-end readiness gap evaluator."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from typing import Any

STATES = {"passed","partial","missing","blocked","failed","stale","inaccessible","unsupported","not_applicable","unknown"}
DIMS = {"design","implementation","contracts","tests","integration","dependencies","registry","workflow_bindings","authorization_enforcement","provider_capability","execution","independent_verification","documentation_operator_controls","recovery","operational_acceptance","operational_observation"}
FOUNDATION = {"design","implementation","contracts","tests"}
INTEGRATION = FOUNDATION | {"integration","dependencies","registry"}
EXECUTION = INTEGRATION | {"workflow_bindings","authorization_enforcement","provider_capability"}

class AssessmentError(ValueError):
    """Invalid assessment snapshot."""

def nonempty(x: Any) -> bool:
    return isinstance(x,str) and bool(x.strip())

def valid_evidence(items: Any, allowed_revisions: set[str]) -> bool:
    return isinstance(items,list) and any(
        isinstance(e,dict) and all(nonempty(e.get(k)) for k in ("reference","source_revision","observed_at"))
        and e.get("source_revision") in allowed_revisions
        and e.get("verified") is True and e.get("exact_scope") is True and e.get("fresh") is True
        for e in items
    )

def find_cycles(reqs: dict[str,dict[str,Any]]) -> set[str]:
    visiting, visited, stack, cycles = set(),set(),[],set()
    def visit(node: str) -> None:
        if node in visiting:
            if node in stack: cycles.update(stack[stack.index(node):])
            return
        if node in visited: return
        visiting.add(node); stack.append(node)
        for dep in reqs[node].get("dependencies",[]): visit(dep)
        stack.pop(); visiting.remove(node); visited.add(node)
    for key in sorted(reqs): visit(key)
    return cycles

def assess(data: dict[str,Any]) -> dict[str,Any]:
    if not isinstance(data,dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise AssessmentError("schema_version must be integer 1")
    for k in ("assessment_id","observed_at","evaluator_version"):
        if not nonempty(data.get(k)): raise AssessmentError(f"{k} is required")
    scope=data.get("scope")
    if not isinstance(scope,dict) or not nonempty(scope.get("type")) or not nonempty(scope.get("id")):
        raise AssessmentError("scope.type and scope.id are required")
    revisions=scope.get("source_revisions")
    if not isinstance(revisions,dict) or not revisions or any(not nonempty(k) or not nonempty(v) for k,v in revisions.items()):
        raise AssessmentError("scope.source_revisions must contain exact source revisions")
    criteria=data.get("acceptance_criteria")
    if not isinstance(criteria,list) or not criteria or any(not nonempty(x) for x in criteria):
        raise AssessmentError("acceptance_criteria must be a non-empty string array")
    coverage=data.get("coverage")
    if not isinstance(coverage,dict) or type(coverage.get("complete")) is not bool:
        raise AssessmentError("coverage.complete boolean is required")
    for k in ("inspected_sources","uninspected_sources","limitations"):
        if not isinstance(coverage.get(k),list) or any(not nonempty(x) for x in coverage[k]):
            raise AssessmentError(f"coverage.{k} must be a string array")
    raw=data.get("requirements")
    if not isinstance(raw,list) or not raw: raise AssessmentError("requirements must be a non-empty array")
    reqs={}
    for x in raw:
        if not isinstance(x,dict) or not nonempty(x.get("id")): raise AssessmentError("requirement id is required")
        rid=x["id"]
        if rid in reqs: raise AssessmentError(f"duplicate requirement id: {rid}")
        if x.get("dimension") not in DIMS: raise AssessmentError(f"unknown dimension for {rid}")
        if not nonempty(x.get("owner")): raise AssessmentError(f"authoritative owner required for {rid}")
        if type(x.get("mandatory")) is not bool or x.get("state") not in STATES: raise AssessmentError(f"invalid mandatory/state for {rid}")
        if not isinstance(x.get("dependencies",[]),list) or any(not nonempty(y) for y in x.get("dependencies",[])): raise AssessmentError(f"invalid dependencies for {rid}")
        if not isinstance(x.get("closure_criteria"),list) or not x["closure_criteria"] or any(not nonempty(y) for y in x["closure_criteria"]): raise AssessmentError(f"closure criteria required for {rid}")
        if not isinstance(x.get("evidence",[]),list): raise AssessmentError(f"evidence must be an array for {rid}")
        reqs[rid]=dict(x)
    for rid,x in reqs.items():
        for dep in x.get("dependencies",[]):
            if dep not in reqs: raise AssessmentError(f"unknown dependency {dep} on {rid}")
    cycles=find_cycles(reqs)
    out={}
    for rid,x in reqs.items():
        state=x["state"]; reasons=list(x.get("rationale",[])) if isinstance(x.get("rationale",[]),list) else []
        if rid in cycles: state="blocked"; reasons.append("dependency cycle detected")
        elif state=="passed" and not valid_evidence(x.get("evidence"), set(revisions.values())):
            state="unknown"; reasons.append("claimed pass lacks fresh, verified, exact-scope evidence")
        elif state=="not_applicable" and not (nonempty(x.get("rationale")) and x.get("owner_confirmed_not_applicable") is True):
            state="unknown"; reasons.append("not_applicable requires rationale and owner confirmation")
        out[rid]={"id":rid,"dimension":x["dimension"],"owner":x["owner"],"mandatory":x["mandatory"],
            "state":state,"dependencies":sorted(x.get("dependencies",[])),"closure_criteria":x["closure_criteria"],
            "evidence":x.get("evidence",[]),"rationale":sorted(set(str(y) for y in reasons if nonempty(y)))}
    changed=True
    while changed:
        changed=False
        for rid,x in out.items():
            if x["state"]=="passed":
                bad=[d for d in x["dependencies"] if out[d]["state"] not in ("passed","not_applicable")]
                if bad:
                    x["state"]="blocked"
                    x["rationale"].append("unresolved prerequisites: "+", ".join(bad))
                    changed=True
    mandatory=[x for x in out.values() if x["mandatory"]]
    dimstates={}
    for dim in sorted(DIMS):
        group=[x for x in mandatory if x["dimension"]==dim]
        if not group: dimstates[dim]="not_assessed"
        elif all(x["state"] in ("passed","not_applicable") for x in group): dimstates[dim]="passed"
        elif any(x["state"] in ("blocked","failed","unsupported") for x in group): dimstates[dim]="blocked"
        elif any(x["state"] in ("unknown","stale","inaccessible") for x in group): dimstates[dim]="evidence_incomplete"
        else: dimstates[dim]="incomplete"
    states={x["state"] for x in mandatory}
    if not mandatory: readiness="not_assessed"
    elif not coverage["complete"] or coverage["uninspected_sources"]: readiness="evidence_incomplete"
    elif states & {"blocked","failed","unsupported"}: readiness="blocked"
    elif states & {"unknown","stale","inaccessible"}: readiness="evidence_incomplete"
    elif states & {"missing","partial"}: readiness="incomplete"
    elif not FOUNDATION.issubset({d for d,s in dimstates.items() if s=="passed"}): readiness="incomplete"
    elif not INTEGRATION.issubset({d for d,s in dimstates.items() if s=="passed"}): readiness="implementation_ready"
    elif not EXECUTION.issubset({d for d,s in dimstates.items() if s=="passed"}): readiness="integration_ready"
    else:
        all_done=all(x["state"] in ("passed","not_applicable") for x in mandatory)
        independent=any(x["dimension"]=="independent_verification" and any(
            isinstance(e,dict) and e.get("verified") is True and e.get("exact_scope") is True and e.get("fresh") is True and e.get("independent") is True for e in x["evidence"]) for x in mandatory)
        execution=any(x["dimension"]=="execution" and x["state"]=="passed" for x in mandatory)
        if all_done and independent and execution:
            sustained=any(x["dimension"]=="operational_observation" and any(
                isinstance(e,dict) and e.get("verified") is True and e.get("exact_scope") is True and e.get("fresh") is True and nonempty(e.get("observation_window")) for e in x["evidence"]) for x in mandatory)
            readiness="operationally_sustained" if sustained else "verified_end_to_end"
        else: readiness="execution_ready"
    gaps=[]
    for x in sorted(out.values(),key=lambda y:y["id"]):
        if x["mandatory"] and x["state"] not in ("passed","not_applicable"):
            gaps.append({"gap_id":"gap:"+x["id"],"requirement_id":x["id"],"dimension":x["dimension"],"state":x["state"],
                "owner":x["owner"],"dependencies":x["dependencies"],"closure_criteria":x["closure_criteria"],
                "rationale":x["rationale"],"evidence_references":[e["reference"] for e in x["evidence"] if isinstance(e,dict) and nonempty(e.get("reference"))]})
    return {"schema_version":1,"engine":"end-to-end-readiness","assessment_id":data["assessment_id"],"scope":scope,
        "observed_at":data["observed_at"],"evaluator_version":data["evaluator_version"],"readiness":readiness,
        "dimension_states":dimstates,"coverage":coverage,"acceptance_criteria":criteria,
        "requirements":[out[k] for k in sorted(out)],"gaps":gaps,
        "summary":{"mandatory":len(mandatory),"passed":sum(x["state"] in ("passed","not_applicable") for x in mandatory),
            "open_gaps":len(gaps),"dependency_cycles":sorted(cycles)},
        "read_only":True,"authorization_granted":False,"writes_performed":False,"execution_performed":False,
        "limitations":sorted(set(coverage["limitations"]+["Assessment is limited to supplied snapshots and declared source coverage.",
            "This evaluator does not collect provider state, authorize actions, or execute remediation."]))}

def render_markdown(report: dict[str,Any]) -> str:
    lines=["# End-to-end readiness assessment","",f"- Scope: {report['scope']['type']} / {report['scope']['id']}",
        f"- Readiness: **{report['readiness']}**",f"- Assessment: {report['assessment_id']}",
        f"- Observed: {report['observed_at']}",f"- Coverage complete: {report['coverage']['complete']}",
        f"- Mandatory requirements passed: {report['summary']['passed']}/{report['summary']['mandatory']}",
        f"- Open mandatory gaps: {report['summary']['open_gaps']}","","## Remaining gaps","","| Requirement | Dimension | State | Owner | Closure criteria |","|---|---|---|---|---|"]
    for g in report["gaps"]:
        lines.append(f"| {g['requirement_id']} | {g['dimension']} | {g['state']} | {g['owner']} | {'; '.join(g['closure_criteria'])} |")
    if not report["gaps"]: lines.append("| — | — | — | — | No mandatory gaps in supplied evidence. |")
    lines += ["","## Safety boundary","","Read-only assessment. No authorization was granted, no execution was performed, and no writes were made.","","## Limitations",""]
    lines.extend("- "+x for x in report["limitations"])
    return "\n".join(lines)+"\n"

def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--input",required=True)
    parser.add_argument("--format",choices=("json","markdown"),default="json"); args=parser.parse_args()
    try:
        report=assess(json.loads(Path(args.input).read_text(encoding="utf-8")))
    except (OSError,json.JSONDecodeError,AssessmentError) as exc:
        print(f"end-to-end-readiness: {exc}",file=sys.stderr); return 2
    print(json.dumps(report,indent=2,sort_keys=True) if args.format=="json" else render_markdown(report),end="\n" if args.format=="json" else "")
    return 0

if __name__=="__main__": raise SystemExit(main())
