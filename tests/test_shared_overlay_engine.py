"""Safety and determinism tests for shared overlay planning."""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("shared_overlay_engine",ROOT/"scripts"/"shared_overlay_engine.py")
E=importlib.util.module_from_spec(SPEC); assert SPEC and SPEC.loader; SPEC.loader.exec_module(E)

def policy():
    return {"contract_version":1,"engine":"bidirectional-base-overlay-sync","family":"test","mode":"proposal_only","promotion":"pull_request_review_required",
    "directions":{"base_to_overlay":"candidate_pr_per_eligible_overlay","overlay_to_base":"candidate_pr_if_generalizable","overlay_to_overlay":"prohibited_directly_route_via_base"},
    "gates":{x:True for x in E.GATES},
    "overlays":[{"id":"macos","enabled_for_fanout":True,"direct_sibling_sync":False,"validation":"not_run","capabilities":["xnu-api","arm64"],"exclusions":["platform/ios"]},
    {"id":"ios","enabled_for_fanout":True,"direct_sibling_sync":False,"validation":"not_run","capabilities":["xnu-api","arm64","ios-entitlements"],"exclusions":[]}]}

def change(**kw):
    x={"change_id":"origin:abc123","origin_overlay":"macos","revision":"immutable-sha","classification":"base_shared","paths":["common/scheduler.c"],
    "provenance_verified":True,"license_review":"approved","conflict":False,"generalizable":True,
    "required_capabilities":["xnu-api"],"target_validation":{"ios":"passed"},"lineage":[]}
    x.update(kw); return x

def test_policy_validates(): assert E.validate_policy(policy())==[]
def test_fanout_is_independent_and_excludes_origin():
    r=E.build_plan(policy(),change(),"base_to_overlay")
    assert [p["target"] for p in r["plans"]]==["macos","ios"]
    assert r["plans"][0]["status"]=="blocked" and r["plans"][1]["operation"]=="candidate_pull_request"
def test_unknown_capabilities_fail_closed():
    r=E.build_plan(policy(),change(required_capabilities=["unknown"]), "base_to_overlay")
    assert all(p["status"]=="blocked" for p in r["plans"])
def test_exclusion_blocks_target():
    p=policy(); p["overlays"][1]["exclusions"]=["common"]
    r=E.build_plan(p,change(),"base_to_overlay")
    assert r["plans"][1]["status"]=="blocked"
def test_missing_provenance_license_or_conflict_blocks():
    for kw in ({"provenance_verified":False},{"license_review":"unknown"},{"conflict":True}):
        assert all(x["status"]=="blocked" for x in E.build_plan(policy(),change(**kw),"base_to_overlay")["plans"])
def test_overlay_to_base_requires_generalizable_change():
    assert E.build_plan(policy(),change(),"overlay_to_base")["plans"][0]["operation"]=="candidate_pull_request"
    assert E.build_plan(policy(),change(classification="overlay_specific"),"overlay_to_base")["status"]=="blocked"
def test_sibling_routes_via_base_only():
    p=E.build_plan(policy(),change(),"overlay_to_overlay",target_overlay="ios")["plans"][0]
    assert p["target"]=="base" and p["route"]=="overlay_to_base_then_base_to_target"
def test_loop_and_duplicate_suppression():
    assert E.build_plan(policy(),change(),"base_to_overlay",["origin:abc123"])["status"]=="already_proposed"
    assert E.build_plan(policy(),change(lineage=["origin:abc123"]),"overlay_to_base")["status"]=="already_proposed"
def test_validation_unknown_and_no_mutations():
    r=E.build_plan(policy(),change(target_validation={}),"base_to_overlay")
    assert r["plans"][1]["status"]=="blocked" and r["execution"]=="none"
    assert not r["auto_merge"] and not r["force_push"] and not r["artifact_reuse"]
def test_security_review_required():
    assert all(x["status"]=="blocked" for x in E.build_plan(policy(),change(classification="security_sensitive"),"base_to_overlay")["plans"])
    r=E.build_plan(policy(),change(classification="security_sensitive",security_review="approved"),"base_to_overlay")
    assert r["plans"][1]["status"]=="planned"
def test_same_overlay_transfer_rejected():
    try: E.build_plan(policy(),change(),"overlay_to_overlay",target_overlay="macos")
    except E.ContractError: return
    raise AssertionError("same-overlay transfer accepted")
def test_bad_policy_fails_closed():
    p=policy(); p["gates"]["no_force_push"]=False
    assert any("no_force_push" in x for x in E.validate_policy(p))


def test_overlay_specific_change_never_fans_out():
    r=E.build_plan(policy(),change(classification="overlay_specific"),"base_to_overlay")
    assert all(p["status"]=="blocked" for p in r["plans"])

def test_malformed_lineage_fails_closed_without_crashing():
    r=E.build_plan(policy(),change(lineage=None),"base_to_overlay")
    assert all(p["status"]=="blocked" for p in r["plans"])
    r=E.build_plan(policy(),change(lineage={"unexpected":"object"}),"base_to_overlay")
    assert all(p["status"]=="blocked" for p in r["plans"])

def test_non_mapping_validation_and_unknown_target_fail_closed():
    r=E.build_plan(policy(),change(target_validation=None),"base_to_overlay")
    assert r["plans"][1]["status"]=="blocked"
    try:
        E.build_plan(policy(),change(),"overlay_to_overlay",target_overlay="unknown")
    except E.ContractError:
        return
    raise AssertionError("unknown target overlay accepted")


def test_promoted_change_can_fan_out_with_same_stable_id():
    original=change()
    promoted=E.build_plan(policy(),original,"overlay_to_base")
    assert promoted["status"]=="planned"
    # The stable ID is preserved; lineage contains ancestors, not the current ID.
    assert promoted["lineage"]==[]
    fanout=E.build_plan(policy(),original,"base_to_overlay")
    assert fanout["plans"][1]["operation"]=="candidate_pull_request"
