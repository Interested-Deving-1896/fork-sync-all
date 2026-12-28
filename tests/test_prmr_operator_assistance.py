import importlib.util,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("prmr",ROOT/"scripts/prmr_operator_assistance.py")
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
FIX=ROOT/"tests/fixtures/prmr-operator-assistance"
def load(n): return json.loads((FIX/n).read_text())

def test_required_only_with_policy_and_route():
 r=m.assess_branch_update(load("github-required-update.json")); assert r["update_assessment"]["state"]=="update_required" and r["actionable"]
def test_behind_count_alone_not_required():
 o=load("github-required-update.json"); o["policy"]={}
 r=m.assess_branch_update(o); assert r["update_assessment"]["state"]=="unknown" and not r["actionable"]
def test_recommended_is_not_actionable():
 r=m.assess_branch_update(load("gitlab-recommended-update.json")); assert r["update_assessment"]["state"]=="update_recommended" and not r["actionable"]
def test_incomplete_pagination_and_sha_drift_fail_closed():
 o=load("github-required-update.json"); o["pagination_complete"]=False; assert m.assess_branch_update(o)["update_assessment"]["state"]=="unknown"
 o["pagination_complete"]=True; o["comparison_evidence"]["head_sha"]="f"*40; assert m.assess_branch_update(o)["update_assessment"]["state"]=="stale"
def test_readiness_is_independent():
 o=load("github-required-update.json"); o.pop("merge_readiness"); r=m.assess_branch_update(o)
 assert r["update_assessment"]["state"]=="update_required" and r["merge_readiness"]["overall"]=="unknown"
def test_readiness_requires_every_dimension():
 o=load("github-required-update.json"); o["merge_readiness"]={"checks":"success","reviews":"satisfied","codeowners":"satisfied","draft":False,"conflicts":"none","protection":"satisfied","freshness":"current"}
 assert m.assess_branch_update(o)["merge_readiness"]["overall"]=="ready"; o["merge_readiness"]["reviews"]="unknown"; assert m.assess_branch_update(o)["merge_readiness"]["overall"]=="unknown"
def test_dedup_preserves_provenance_and_redacts():
 r=m.evaluate_human_requirements(load("human-requirements.json")); assert r["total_unique"]==2
 x=next(x for x in r["items"] if x["requirement_id"]=="approval:review-1")
 assert x["provenance"]==["github:review-1","gitlab:review-1"] and x["api_token"]=="[REDACTED]"
def test_satisfaction_and_waiver_require_evidence():
 req=[{"requirement_id":"a","state":"satisfied"},{"requirement_id":"b","state":"waived_with_authority"}]
 x={i["requirement_id"]:i for i in m.evaluate_human_requirements(req)["items"]}
 assert x["a"]["state"]=="unverified" and x["b"]["state"]=="unknown"
def test_conflicting_duplicate_observations_become_unknown():
 req=[{"requirement_id":"a","state":"open","provenance":["one"]},{"requirement_id":"a","state":"satisfied","completion_verified":True,"provenance":["two"]}]
 x=m.evaluate_human_requirements(req)["items"][0]; assert x["state"]=="unknown" and x["provenance"]==["one","two"]
def test_report_is_read_only_and_pending():
 r=m.build_report([load("github-required-update.json")],load("human-requirements.json"))
 assert r["safety"]["read_only"] and not r["safety"]["provider_writes_performed"] and r["safety"]["lifecycle_state"]=="pending_unregistered_unbound"


def test_malformed_observation_normalizes_to_unknown():
 r=m.assess_branch_update({"provider":[],"source":[],"target":[],"merge_readiness":{"draft":[]}})
 assert r["update_assessment"]["state"]=="stale" or r["update_assessment"]["state"]=="unknown"
 assert r["repository"]["identity"] is None and r["source"]["ref"] is None
 assert r["merge_readiness"]["draft"]=="unknown"

def test_malformed_human_requirement_normalizes_safely():
 r=m.evaluate_human_requirements([{"requirement_id":"bad","state":[],"requiredness":[],"owner_type":[],"provenance":None,"rationale":None}])
 item=r["items"][0]
 assert item["state"]=="unknown" and item["requiredness"]=="unknown" and item["owner_type"]=="unknown"
 assert item["provenance"]==[] and isinstance(item["rationale"],str)


def test_observation_timestamps_must_include_timezone():
 assert m.valid_time("2026-12-25T15:00:00Z")
 assert m.valid_time("2026-12-25T15:00:00+00:00")
 assert not m.valid_time("2026-12-25T15:00:00")
 o=load("github-required-update.json"); o["observed_at"]="2026-12-25T15:00:00"
 assert m.assess_branch_update(o)["update_assessment"]["state"]=="stale"


def test_same_state_duplicate_requirement_conflicts_become_unknown():
 req=[
  {"requirement_id":"same","state":"open","requiredness":"required","owner_type":"human","blocking_phase":"before_merge","provenance":["one"]},
  {"requirement_id":"same","state":"open","requiredness":"optional","owner_type":"automation","blocking_phase":"now","provenance":["two"]}
 ]
 item=m.evaluate_human_requirements(req)["items"][0]
 assert item["state"]=="unknown"
 assert item["requiredness"]=="unknown" and item["owner_type"]=="unknown" and item["blocking_phase"]=="unknown"
 assert item["conflicting_fields"]==["requiredness","owner_type","blocking_phase"]
 assert item["provenance"]==["one","two"]


def test_invalid_blocking_phase_is_normalized_to_unknown():
 r=m.evaluate_human_requirements([{"requirement_id":"phase","state":"open","requiredness":"required","owner_type":"human","blocking_phase":[],"provenance":["fixture"]}])
 item=r["items"][0]
 assert item["blocking_phase"]=="unknown"
 assert r["groups"]["unknown"][0]["requirement_id"]=="phase"


def test_cross_repository_refs_preserve_distinct_identities():
 o=load("github-required-update.json")
 o["source"]["repository_identity"]="github:contributor/fork"
 o["target"]["repository_identity"]="github:org/repo"
 r=m.assess_branch_update(o)
 assert r["source"]["repository_identity"]=="github:contributor/fork"
 assert r["target"]["repository_identity"]=="github:org/repo"

def test_explicit_readiness_blockers_are_not_unknown():
 o=load("github-required-update.json")
 o["merge_readiness"]={"checks":"failure","reviews":"required","codeowners":"satisfied","draft":False,"conflicts":"none","protection":"satisfied","freshness":"current"}
 assert m.assess_branch_update(o)["merge_readiness"]["overall"]=="not_ready"

def test_completion_requires_evidence_reference():
 req=[{"requirement_id":"done","state":"satisfied","completion_verified":True,"completion_evidence":[],"provenance":["provider:review"]}]
 assert m.evaluate_human_requirements(req)["items"][0]["state"]=="unverified"
 req[0]["completion_evidence"]=["provider:review:sha-bound"]
 assert m.evaluate_human_requirements(req)["items"][0]["state"]=="satisfied"

def test_waiver_requires_authority_and_evidence():
 req=[{"requirement_id":"waive","state":"waived_with_authority","waiver_evidence":"policy:waiver"}]
 assert m.evaluate_human_requirements(req)["items"][0]["state"]=="unknown"
 req[0]["waiver_authority"]="team:release-owners"
 assert m.evaluate_human_requirements(req)["items"][0]["state"]=="waived_with_authority"

def test_duplicate_target_conflict_fails_closed():
 req=[
  {"requirement_id":"same-target","state":"open","requiredness":"required","owner_type":"human","blocking_phase":"before_merge","target":{"id":"pr:1"},"provenance":["one"]},
  {"requirement_id":"same-target","state":"open","requiredness":"required","owner_type":"human","blocking_phase":"before_merge","target":{"id":"pr:2"},"provenance":["two"]}
 ]
 item=m.evaluate_human_requirements(req)["items"][0]
 assert item["state"]=="unknown" and "target" not in item
 assert "target" in item["conflicting_fields"]
