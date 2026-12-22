"""Offline regression tests for FSA progress and trust verdicts."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path
p=Path(__file__).resolve().parents[1]/"scripts"/"progress_verdicts.py"
s=importlib.util.spec_from_file_location("progress_verdicts",p); pv=importlib.util.module_from_spec(s); s.loader.exec_module(pv)

def candidate(cid, **kw):
 d={"id":cid,"title":"Milestone","dependencies_satisfied":True,"blockers":[],"value":.9,"risk":.1,"effort":.3,"readiness":.8,"confidence":.95,"authorization_state":"authorized_for_planning"}; d.update(kw); return d

def criterion(cid, **kw):
 d={"id":cid,"state":"satisfied","required":True,"acceptance_verified":True,"independently_verified":True,"evidence_refs":["evidence:1"]}; d.update(kw); return d

def envelope():
 return {"subject":{"repository":"org/repo","commit":"abc"},"claim":"provenance","source":"snapshot","issuer":"issuer","observed_at":"2026-12-15T10:00:00Z","expires_at":"2026-12-16T10:00:00Z","scope":{"repository":"org/repo"},"verifier":"declared","provenance":{"capture":"capture:1"},"digest":"a"*64,"reported_state":"provider_attested"}

def test_milestone_rank_is_deterministic_and_not_authority():
 r=pv.recommend_milestones([candidate("b"),candidate("a")])
 assert [x["id"] for x in r["recommendations"]]==["a","b"]
 assert all(x["execution_authorized"] is False for x in r["recommendations"])

def test_milestone_rejects_blockers_unknown_dependencies_and_missing_authority():
 r=pv.recommend_milestones([candidate("b",blockers=["x"]),candidate("u",dependencies_satisfied=None),candidate("n",authorization_state="unknown")])
 assert not r["recommendations"] and len(r["rejected_candidates"])==3

def test_milestone_rejects_nan_and_out_of_range():
 for value in (float("nan"),float("inf"),-0.1,1.1):
  assert not pv.recommend_milestones([candidate("x",value=value)])["recommendations"]

def test_completion_requires_acceptance_independent_verification_and_evidence():
 assert pv.evaluate_completion({"objective_id":"o","criteria":[criterion("a")]})["verdict"]=="completed"
 r=pv.evaluate_completion({"objective_id":"o","criteria":[criterion("a",independently_verified=False)]})
 assert r["verdict"]=="inconclusive" and not r["completion_proven"]

def test_workflow_success_does_not_replace_acceptance():
 r=pv.evaluate_completion({"objective_id":"o","workflow_state":"success","criteria":[criterion("a",state="in_progress")]})
 assert r["verdict"]=="incomplete"

def test_completion_keeps_lifecycle_states_distinct():
 for state,expected in [("blocked","blocked"),("failed","failed"),("waived","incomplete"),("pending","incomplete")]:
  assert pv.evaluate_completion({"objective_id":"o","criteria":[criterion("a",state=state)]})["verdict"]==expected
 assert pv.evaluate_completion({"objective_id":"o","criteria":[criterion("a"),criterion("b",state="pending")]})["verdict"]=="partial"

def test_trust_evaluator_checks_structure_but_never_authenticates():
 r=pv.assess_trust_evidence(envelope(),now=datetime(2026,12,15,12,tzinfo=timezone.utc))
 assert r["assessment"]=="structurally_valid" and r["reported_state"]=="provider_attested"
 assert r["reported_state_is_not_authenticated"] and not r["issuer_signature_verified"] and not r["authorization_granted"]

def test_trust_evaluator_fails_closed_on_missing_field_and_digest():
 d=envelope(); d.pop("issuer"); d["digest"]="bad"
 r=pv.assess_trust_evidence(d)
 assert r["assessment"]=="incomplete" and len(r["errors"])>=2

def test_trust_evaluator_marks_expired_evidence_stale():
 d=envelope(); d["expires_at"]="2026-12-14T10:00:00Z"
 assert pv.assess_trust_evidence(d,now=datetime(2026,12,15,12,tzinfo=timezone.utc))["assessment"]=="stale"


def test_cli_rejects_non_object_input(tmp_path, monkeypatch, capsys):
 input_path = tmp_path / "input.json"
 input_path.write_text("[]", encoding="utf-8")
 monkeypatch.setattr(pv.sys, "argv", ["progress_verdicts", "trust", str(input_path)])
 assert pv.main() == 1
 assert "input must be a JSON object" in capsys.readouterr().err


def test_cli_rejects_non_array_milestone_candidates(tmp_path, monkeypatch, capsys):
 input_path = tmp_path / "input.json"
 input_path.write_text('{"candidates": {}}', encoding="utf-8")
 monkeypatch.setattr(pv.sys, "argv", ["progress_verdicts", "milestones", str(input_path)])
 assert pv.main() == 1
 assert "candidates array" in capsys.readouterr().err
