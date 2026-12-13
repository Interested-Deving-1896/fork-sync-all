import importlib.util
from pathlib import Path
import pytest
p=Path(__file__).resolve().parents[1]/"scripts"/"architectural_emphasis.py"
s=importlib.util.spec_from_file_location("architectural_emphasis",p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
def base():
 return {"scope":"repo:acme/app@abc123","assessed_at":"2026-12-13T12:00:00Z","points":[{"point_id":"P1","category":"boundary","kind":"authoritative","subject":"dispatch","statement":"#1136 owns dispatch","rationale":"Avoid a competing dispatcher.","owner":"#1136","evidence":[{"ref":"issue/1136","revision":"abc123","kind":"verified_source"}]}]}
def test_source_supported_authoritative_point():
 r=m.assess_points(base()); assert r["points"][0]["status"]=="source_supported" and r["source_supported_count"]==1
 assert r["decision_authority"] is False and r["provider_write_performed"] is False
def test_authoritative_claim_without_source_is_incomplete():
 x=base(); x["points"][0]["evidence"]=[]
 assert m.assess_points(x)["points"][0]["status"]=="evidence_incomplete"
def test_proposal_is_not_promoted_to_decision():
 x=base(); x["points"][0]["kind"]="proposal"
 assert m.assess_points(x)["points"][0]["status"]=="proposal"
def test_inference_is_not_authoritative():
 x=base(); x["points"][0]["kind"]="inference"; x["points"][0]["evidence"][0]["kind"]="inferred"
 assert m.assess_points(x)["points"][0]["status"]=="inferred"
def test_conflicting_source_supported_points_remain_visible():
 x=base(); y=dict(x["points"][0]); y.update(point_id="P2",statement="another owner owns dispatch"); x["points"].append(y)
 assert len(m.assess_points(x)["conflicts"])==1
def test_missing_rationale_is_not_invented():
 x=base(); x["points"][0].pop("rationale"); r=m.assess_points(x)["points"][0]
 assert r["rationale"] is None and "rationale is absent; significance is not inferred" in r["limitations"]
def test_unknown_category_fails_closed():
 x=base(); x["points"][0]["category"]="magic"
 with pytest.raises(m.ArchitecturalPointError): m.assess_points(x)
def test_report_digest_is_deterministic():
 x=base(); assert m.assess_points(x)["report_digest"]==m.assess_points(x)["report_digest"]
