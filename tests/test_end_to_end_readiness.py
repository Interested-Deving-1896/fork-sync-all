from __future__ import annotations
import importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("end_to_end_readiness",ROOT/"scripts"/"end_to_end_readiness.py")
MODULE=importlib.util.module_from_spec(SPEC); assert SPEC and SPEC.loader
sys.modules[SPEC.name]=MODULE; SPEC.loader.exec_module(MODULE)

def ev(ref="evidence://1",**kw):
    x={"reference":ref,"source_revision":"abc123","observed_at":"2026-12-12T00:00:00Z","verified":True,"exact_scope":True,"fresh":True,"independent":False}
    x.update(kw); return x

def req(rid,dim,**kw):
    x={"id":rid,"dimension":dim,"owner":"issue:#962","mandatory":True,"state":"passed","dependencies":[],"closure_criteria":["verify "+rid],"evidence":[ev(rid)]}
    x.update(kw); return x

def snap(*items,**kw):
    x={"schema_version":1,"assessment_id":"a-1","scope":{"type":"repo","id":"owner/repo","source_revisions":{"main":"abc123"}},
       "observed_at":"2026-12-12T00:00:00Z","evaluator_version":"0.1.0","acceptance_criteria":["all mandatory criteria proven"],
       "coverage":{"complete":True,"inspected_sources":["main@abc123"],"uninspected_sources":[],"limitations":[]},"requirements":list(items)}
    x.update(kw); return x

def test_foundation_only_is_not_end_to_end():
    r=MODULE.assess(snap(req("d","design"),req("i","implementation"),req("c","contracts"),req("t","tests")))
    assert r["readiness"]=="implementation_ready" and r["writes_performed"] is False

def test_missing_work_is_distinct_from_missing_evidence():
    r=MODULE.assess(snap(req("i","implementation",state="missing",evidence=[])))
    assert r["gaps"][0]["state"]=="missing" and r["readiness"]=="incomplete"

def test_pass_without_fresh_exact_verified_evidence_becomes_unknown():
    r=MODULE.assess(snap(req("i","implementation",evidence=[ev(exact_scope=False)])))
    assert r["requirements"][0]["state"]=="unknown" and r["readiness"]=="evidence_incomplete"

def test_incomplete_coverage_prevents_verified_claim():
    r=MODULE.assess(snap(req("i","implementation"),coverage={"complete":False,"inspected_sources":["main"],"uninspected_sources":["GitLab"],"limitations":[]}))
    assert r["readiness"]=="evidence_incomplete"

def test_blocked_requirement_blocks():
    r=MODULE.assess(snap(req("api","integration",state="blocked",evidence=[])))
    assert r["readiness"]=="blocked"

def test_dependency_blocks_dependent_requirement():
    r=MODULE.assess(snap(req("base","implementation",state="missing",evidence=[]),req("integration","integration",dependencies=["base"])))
    assert next(x for x in r["requirements"] if x["id"]=="integration")["state"]=="blocked"

def test_dependency_cycle_is_reported():
    r=MODULE.assess(snap(req("a","implementation",dependencies=["b"]),req("b","integration",dependencies=["a"])))
    assert r["summary"]["dependency_cycles"]==["a","b"]
    assert all(x["state"]=="blocked" for x in r["requirements"])

def test_not_applicable_requires_owner_confirmation():
    r=MODULE.assess(snap(req("deploy","operational_acceptance",state="not_applicable",evidence=[],rationale="No deployment",owner_confirmed_not_applicable=False)))
    assert r["requirements"][0]["state"]=="unknown"

def full_requirements():
    dims=["design","implementation","contracts","tests","integration","dependencies","registry","workflow_bindings","authorization_enforcement","provider_capability","execution"]
    xs=[req(d,d) for d in dims]
    xs.append(req("verify","independent_verification",evidence=[ev("verify",independent=True)]))
    return xs

def test_verified_end_to_end_needs_execution_and_independent_verification():
    r=MODULE.assess(snap(*full_requirements()))
    assert r["readiness"]=="verified_end_to_end" and r["authorization_granted"] is False

def test_sustained_operation_needs_observation_window():
    xs=full_requirements()+[req("observe","operational_observation",evidence=[ev("observe",observation_window="7d")])]
    assert MODULE.assess(snap(*xs))["readiness"]=="operationally_sustained"

def test_invalid_dependency_and_empty_closure_criteria_rejected():
    for x in [snap(req("x","implementation",dependencies=["missing"])),snap(req("x","implementation",closure_criteria=[]))]:
        try: MODULE.assess(x)
        except MODULE.AssessmentError: pass
        else: raise AssertionError("invalid requirement accepted")

def test_markdown_is_deterministic_and_non_authorizing():
    r=MODULE.assess(snap(req("i","implementation",state="missing",evidence=[])))
    assert MODULE.render_markdown(r)==MODULE.render_markdown(r)
    assert "no authorization was granted" in MODULE.render_markdown(r)

def test_evidence_from_unpinned_revision_cannot_close_requirement():
    r=MODULE.assess(snap(req("i","implementation",evidence=[ev(source_revision="other-revision")])))
    assert r["requirements"][0]["state"]=="unknown"

def test_dependency_blockers_propagate_through_multiple_levels():
    r=MODULE.assess(snap(
        req("a-root","implementation",state="missing",evidence=[]),
        req("b-middle","integration",dependencies=["a-root"]),
        req("c-leaf","workflow_bindings",dependencies=["b-middle"]),
    ))
    assert next(x for x in r["requirements"] if x["id"]=="c-leaf")["state"]=="blocked"
