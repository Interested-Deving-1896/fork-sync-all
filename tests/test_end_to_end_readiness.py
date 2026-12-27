from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("end_to_end_readiness", ROOT / "scripts" / "end_to_end_readiness.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def ev(ref="evidence://1", **kw):
    item = {
        "reference": ref,
        "source_revision": "abc123",
        "observed_at": "2026-12-12T00:00:00Z",
        "verified": True,
        "exact_scope": True,
        "fresh": True,
        "independent": False,
    }
    item.update(kw)
    return item


def req(rid, dim, **kw):
    item = {
        "id": rid,
        "dimension": dim,
        "owner": "issue:#962",
        "mandatory": True,
        "state": "passed",
        "severity": "high",
        "impact": "Prevents the requested outcome from being accepted.",
        "next_verification_source": "authoritative owner issue #962",
        "dependencies": [],
        "closure_criteria": ["verify " + rid],
        "evidence": [ev(rid)],
    }
    item.update(kw)
    return item


def snap(*items, **kw):
    data = {
        "schema_version": 1,
        "assessment_id": "a-1",
        "scope": {"type": "repo", "id": "owner/repo", "source_revisions": {"main": "abc123"}},
        "observed_at": "2026-12-12T00:00:00Z",
        "evaluator_version": "0.2.0",
        "acceptance_criteria": ["all mandatory criteria proven"],
        "coverage": {"complete": True, "inspected_sources": ["main@abc123"], "uninspected_sources": [], "limitations": []},
        "requirements": list(items),
    }
    data.update(kw)
    return data


def test_foundation_only_is_not_end_to_end():
    report = MODULE.assess(snap(req("d", "design"), req("i", "implementation"), req("c", "contracts"), req("t", "tests")))
    assert report["readiness"] == "implementation_ready"
    assert report["writes_performed"] is False


def test_missing_work_is_distinct_from_missing_evidence():
    report = MODULE.assess(snap(req("i", "implementation", state="missing", evidence=[])))
    assert report["gaps"][0]["state"] == "missing"
    assert report["readiness"] == "incomplete"


def test_pass_without_fresh_exact_verified_evidence_becomes_unknown():
    report = MODULE.assess(snap(req("i", "implementation", evidence=[ev(exact_scope=False)])))
    assert report["requirements"][0]["state"] == "unknown"
    assert report["readiness"] == "evidence_incomplete"


def test_incomplete_coverage_prevents_verified_claim():
    report = MODULE.assess(snap(req("i", "implementation"), coverage={
        "complete": False, "inspected_sources": ["main"], "uninspected_sources": ["GitLab"], "limitations": []
    }))
    assert report["readiness"] == "evidence_incomplete"


def test_complete_coverage_cannot_hide_uninspected_sources():
    data = snap(req("i", "implementation"))
    data["coverage"]["uninspected_sources"] = ["provider inventory"]
    try:
        MODULE.assess(data)
    except MODULE.AssessmentError:
        pass
    else:
        raise AssertionError("contradictory coverage accepted")


def test_blocked_requirement_blocks():
    report = MODULE.assess(snap(req("api", "integration", state="blocked", evidence=[])))
    assert report["readiness"] == "blocked"


def test_dependency_blocks_dependent_requirement():
    report = MODULE.assess(snap(
        req("base", "implementation", state="missing", evidence=[]),
        req("integration", "integration", dependencies=["base"]),
    ))
    assert next(item for item in report["requirements"] if item["id"] == "integration")["state"] == "blocked"


def test_dependency_cycle_is_reported():
    report = MODULE.assess(snap(req("a", "implementation", dependencies=["b"]), req("b", "integration", dependencies=["a"])))
    assert report["summary"]["dependency_cycles"] == ["a", "b"]
    assert all(item["state"] == "blocked" for item in report["requirements"])


def test_not_applicable_requires_owner_confirmation():
    report = MODULE.assess(snap(req(
        "deploy", "operational_acceptance", state="not_applicable", evidence=[],
        rationale="No deployment in this scope.", owner_confirmed_not_applicable=False,
    )))
    assert report["requirements"][0]["state"] == "unknown"


def full_requirements():
    dimensions = [
        "design", "implementation", "contracts", "tests", "integration", "dependencies",
        "registry", "workflow_bindings", "authorization_enforcement", "provider_capability", "execution",
    ]
    items = [req(dimension, dimension) for dimension in dimensions]
    items.append(req("verify", "independent_verification", evidence=[ev("verify", independent=True)]))
    return items


def test_verified_end_to_end_with_execution_and_independent_verification():
    report = MODULE.assess(snap(*full_requirements()))
    assert report["readiness"] == "verified_end_to_end"
    assert report["authorization_granted"] is False


def test_verified_end_to_end_is_blocked_without_execution_evidence():
    items = full_requirements()
    execution = next(item for item in items if item["dimension"] == "execution")
    execution.update(state="unknown", evidence=[])
    report = MODULE.assess(snap(*items))
    assert report["readiness"] == "evidence_incomplete"


def test_verified_end_to_end_is_blocked_without_independent_verification():
    items = full_requirements()
    verification = next(item for item in items if item["dimension"] == "independent_verification")
    verification.update(state="unknown", evidence=[])
    report = MODULE.assess(snap(*items))
    assert report["readiness"] == "evidence_incomplete"


def test_sustained_operation_needs_observation_window():
    items = full_requirements() + [req(
        "observe", "operational_observation", evidence=[ev("observe", observation_window="7d")]
    )]
    assert MODULE.assess(snap(*items))["readiness"] == "operationally_sustained"


def test_invalid_dependency_and_empty_closure_criteria_rejected():
    for data in (
        snap(req("x", "implementation", dependencies=["missing"])),
        snap(req("x", "implementation", closure_criteria=[])),
    ):
        try:
            MODULE.assess(data)
        except MODULE.AssessmentError:
            pass
        else:
            raise AssertionError("invalid requirement accepted")


def test_markdown_is_deterministic_and_non_authorizing():
    report = MODULE.assess(snap(req("i", "implementation", state="missing", evidence=[])))
    assert MODULE.render_markdown(report) == MODULE.render_markdown(report)
    assert "no authorization was granted" in MODULE.render_markdown(report).lower()
    assert report["report_sha256"] == MODULE.canonical_digest({k: v for k, v in report.items() if k != "report_sha256"})


def test_evidence_from_unpinned_revision_cannot_close_requirement():
    report = MODULE.assess(snap(req("i", "implementation", evidence=[ev(source_revision="other-revision")])))
    assert report["requirements"][0]["state"] == "unknown"


def test_evidence_observed_after_assessment_cannot_close_requirement():
    report = MODULE.assess(snap(req("i", "implementation", evidence=[ev(observed_at="2026-12-13T00:00:00Z")])))
    assert report["requirements"][0]["state"] == "unknown"


def test_dependency_blockers_propagate_through_multiple_levels():
    report = MODULE.assess(snap(
        req("a-root", "implementation", state="missing", evidence=[]),
        req("b-middle", "integration", dependencies=["a-root"]),
        req("c-leaf", "workflow_bindings", dependencies=["b-middle"]),
    ))
    assert next(item for item in report["requirements"] if item["id"] == "c-leaf")["state"] == "blocked"


def test_gap_exposes_impact_severity_freshness_and_next_verifier():
    report = MODULE.assess(snap(req("i", "implementation", state="missing", evidence=[])))
    gap = report["gaps"][0]
    assert gap["impact"]
    assert gap["severity"] == "high"
    assert gap["evidence_freshness"] == "no_evidence"
    assert gap["next_authoritative_verification_source"] == "authoritative owner issue #962"


def test_verified_progress_is_retained_even_when_other_work_is_missing():
    report = MODULE.assess(snap(
        req("done", "design"),
        req("remaining", "implementation", state="missing", evidence=[]),
    ))
    done = next(item for item in report["requirements"] if item["id"] == "done")
    assert done["state"] == "passed"
    assert done["evidence"][0]["reference"] == "done"
    assert report["summary"]["passed"] == 1


def test_rationale_accepts_string_or_string_array():
    for rationale in ("owner explanation", ["owner explanation"]):
        report = MODULE.assess(snap(req("na", "operational_acceptance", state="not_applicable",
            evidence=[], rationale=rationale, owner_confirmed_not_applicable=True)))
        assert report["requirements"][0]["state"] == "not_applicable"


def test_complete_coverage_requires_at_least_one_inspected_source():
    data = snap(req("i", "implementation"))
    data["coverage"]["inspected_sources"] = []
    try:
        MODULE.assess(data)
    except MODULE.AssessmentError:
        pass
    else:
        raise AssertionError("empty complete coverage accepted")


def test_future_dated_independent_evidence_cannot_upgrade_readiness():
    items = full_requirements()
    verification = next(item for item in items if item["dimension"] == "independent_verification")
    verification["evidence"] = [ev("future-proof", independent=True, observed_at="2026-12-13T00:00:00Z")]
    report = MODULE.assess(snap(*items))
    assert report["readiness"] == "evidence_incomplete"


def test_future_dated_observation_cannot_upgrade_to_sustained():
    items = full_requirements() + [req(
        "observe", "operational_observation",
        evidence=[ev("future-observation", observation_window="7d", observed_at="2026-12-13T00:00:00Z")],
    )]
    report = MODULE.assess(snap(*items))
    assert report["readiness"] == "verified_end_to_end"


def test_incomplete_coverage_does_not_hide_confirmed_blocker():
    report = MODULE.assess(snap(
        req("blocked", "integration", state="blocked", evidence=[]),
        coverage={"complete": False, "inspected_sources": ["main"], "uninspected_sources": ["provider state"], "limitations": []},
    ))
    assert report["readiness"] == "blocked"
    assert report["coverage"]["complete"] is False
    assert report["gaps"][0]["state"] == "blocked"


def test_revision_pinned_workflow_dispatch_example_preserves_known_gates():
    fixture_path = ROOT / "examples" / "end-to-end-readiness" / "workflow-dispatch-exposure.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    report = MODULE.assess(fixture)
    assert report["readiness"] == "blocked"
    assert report["coverage"]["complete"] is False
    gap_ids = {gap["requirement_id"] for gap in report["gaps"]}
    assert {"registry", "workflow-binding", "authorization-enforcement", "execution",
            "independent-verification", "recovery"} <= gap_ids
    assert report["authorization_granted"] is False
    assert report["writes_performed"] is False
