from __future__ import annotations
import importlib.util, json
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("agnostic_environment_engine",ROOT/"scripts"/"agnostic_environment_engine.py")
ENGINE=importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(ENGINE)
FIXTURES=ROOT/"tests"/"fixtures"/"agnostic-environment"
def load(name): return json.loads((FIXTURES/name).read_text(encoding="utf-8"))
def now(): return datetime(2026,12,18,13,0,tzinfo=timezone.utc)

def test_github_and_gitlab_fixtures_validate_and_have_distinct_identity():
 a,b=ENGINE.validate_observation(load("github-hosted-runner.json")),ENGINE.validate_observation(load("gitlab-runner.json"))
 assert a["identity"]["provider"]["kind"]=="github" and b["identity"]["provider"]["kind"]=="gitlab"
 assert a["identity"]["environment_id"]!=b["identity"]["environment_id"]

def test_identity_excludes_mutable_names_and_normalizes_provider_host():
 base={"provider":{"kind":"GitHub","host":"GITHUB.COM.","stable_id":"org"},"object_kind":"pool","stable_object_id":"pool-1","execution_class":"hosted_runner","display_name":"old","hostname":"old"}
 changed={**base,"display_name":"new","hostname":"new"}
 assert ENGINE.normalize_identity(base)==ENGINE.normalize_identity(changed)

def test_identity_changes_on_stable_object_id_change():
 identity=load("github-hosted-runner.json")["identity"]
 changed={**identity,"stable_object_id":"different"}
 assert ENGINE.normalize_identity(identity)["environment_id"]!=ENGINE.normalize_identity(changed)["environment_id"]

def test_compatibility_is_deterministic_and_never_authorizes_execution():
 obs=load("github-hosted-runner.json"); req={"schema_version":1,"capabilities":{"os.family":"linux","cpu.cores":{"minimum":2}}}
 result=ENGINE.evaluate_compatibility(obs,req,now=now())
 assert result["status"]=="eligible" and result["execution_authorized"] is False
 assert result["dispatch_permitted"] is False and result["writer_invoked"] is False
 assert result==ENGINE.evaluate_compatibility(obs,req,now=now())

def test_mismatch_is_ineligible():
 result=ENGINE.evaluate_compatibility(load("github-hosted-runner.json"),{"schema_version":1,"capabilities":{"architecture":"aarch64"}},now=now())
 assert result["status"]=="ineligible" and result["dispatch_permitted"] is False

def test_missing_or_inferred_evidence_is_unknown():
 obs=load("github-hosted-runner.json"); obs["capabilities"]["cpu.cores"]["evidence_class"]="inferred"
 result=ENGINE.evaluate_compatibility(obs,{"schema_version":1,"capabilities":{"cpu.cores":{"minimum":2}}},now=now())
 assert result["status"]=="unknown"

def test_incomplete_coverage_blocks_eligibility():
 obs=load("github-hosted-runner.json"); obs["coverage"]={"complete":False,"gaps":["network unknown"]}
 result=ENGINE.evaluate_compatibility(obs,{"schema_version":1,"capabilities":{"os.family":"linux"}},now=now())
 assert result["status"]=="partial"

def test_stale_and_future_observations_fail_closed():
 obs=load("github-hosted-runner.json"); req={"schema_version":1,"capabilities":{"os.family":"linux"}}
 assert ENGINE.evaluate_compatibility(obs,req,now=datetime(2027,1,1,tzinfo=timezone.utc),max_age_seconds=60)["status"]=="stale"
 future={**obs,"observed_at":"2026-12-19T00:00:00Z"}
 assert ENGINE.evaluate_compatibility(future,req,now=now())["status"]=="stale"

def test_old_required_capability_evidence_is_stale_even_when_snapshot_is_fresh():
 obs=load("github-hosted-runner.json")
 obs["capabilities"]["cpu.cores"]["observed_at"]="2026-12-01T00:00:00Z"
 result=ENGINE.evaluate_compatibility(obs,{"schema_version":1,"capabilities":{"cpu.cores":{"minimum":2}}},now=now())
 assert result["status"]=="stale"

def test_secret_fields_rejected_recursively():
 obs=load("github-hosted-runner.json"); obs["nested"]={"access_token":"not-real"}
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "secret-bearing" in str(exc)
 else: raise AssertionError("secret field accepted")

def test_contradictory_coverage_rejected():
 obs=load("github-hosted-runner.json"); obs["coverage"]={"complete":True,"gaps":["GPU inventory absent"]}
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError: pass
 else: raise AssertionError("contradictory coverage accepted")

def test_drift_is_report_only_and_detects_changed_capability():
 old=load("github-hosted-runner.json"); new=json.loads(json.dumps(old))
 new["capabilities"]["cpu.cores"]["value"]=2; new["observed_at"]="2026-12-18T12:30:00Z"
 report=ENGINE.detect_drift(old,new)
 assert report["changes"][0]["classification"]=="changed"
 assert report["repair_authorized"] is False and report["writer_invoked"] is False

def test_drift_rejects_different_environment_identity():
 try: ENGINE.detect_drift(load("github-hosted-runner.json"),load("gitlab-runner.json"))
 except ENGINE.EnvironmentError: pass
 else: raise AssertionError("cross-environment drift comparison accepted")

def test_ready_requires_fresh_complete_verified_evidence():
 obs=load("github-hosted-runner.json")
 ready=ENGINE.transition_lifecycle("validating","ready",observation=obs,now=now())
 assert ready["accepted"] is True and ready["execution_authorized"] is False
 obs["coverage"]={"complete":False,"gaps":["fixture gap"]}
 blocked=ENGINE.transition_lifecycle("validating","ready",observation=obs,now=now())
 assert blocked["accepted"] is False and blocked["state"]=="validating"

def test_ready_without_fresh_verified_capability_is_rejected():
 obs=load("github-hosted-runner.json"); obs["capabilities"]["cpu.cores"]["evidence_class"]="observed"
 result=ENGINE.transition_lifecycle("discovered","ready",observation=obs,now=now())
 assert result["accepted"] is False

def test_lifecycle_transition_graph_is_fail_closed_and_retired_is_terminal():
 invalid=ENGINE.transition_lifecycle("retired","ready",observation=load("github-hosted-runner.json"),now=now())
 assert invalid["accepted"] is False and invalid["state"]=="retired"
 valid=ENGINE.transition_lifecycle("offline","discovered")
 assert valid["accepted"] is True

def test_unsupported_execution_class_and_url_host_rejected():
 identity=load("github-hosted-runner.json")["identity"]; identity["execution_class"]="magical"
 try: ENGINE.normalize_identity(identity)
 except ENGINE.EnvironmentError: pass
 else: raise AssertionError("unsupported class accepted")
 identity["execution_class"]="hosted_runner"; identity["provider"]["host"]="https://user:pass@github.com"
 try: ENGINE.normalize_identity(identity)
 except ENGINE.EnvironmentError: pass
 else: raise AssertionError("URL host accepted")


def test_runtime_class_fixture_covers_container_vm_and_bare_metal():
 fixture=load("runtime-classes.json")
 classes={item["execution_class"] for item in fixture["environments"]}
 assert classes=={"container","vm","bare_metal"}
 for item in fixture["environments"]:
  assert ENGINE.normalize_identity(item)["environment_id"].startswith("env-sha256:")

def test_capability_timestamp_cannot_postdate_its_snapshot():
 obs=load("github-hosted-runner.json")
 obs["capabilities"]["cpu.cores"]["observed_at"]="2026-12-18T12:01:00Z"
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError: pass
 else: raise AssertionError("capability evidence newer than snapshot accepted")

def test_schema_and_fixture_documents_are_parseable_json():
 for path in (ROOT/"schemas").glob("agnostic-environment-*.schema.json"):
  json.loads(path.read_text(encoding="utf-8"))
 for path in FIXTURES.glob("*.json"):
  json.loads(path.read_text(encoding="utf-8"))


def test_capability_evidence_references_must_be_bound_to_observation():
 obs=load("github-hosted-runner.json")
 obs["capabilities"]["cpu.cores"]["source_ref"]="fixture:unlisted"
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "evidence_refs" in str(exc)
 else: raise AssertionError("unbound capability evidence accepted")

def test_verifier_version_and_evidence_refs_are_mandatory():
 obs=load("github-hosted-runner.json")
 obs.pop("verifier_version")
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError: pass
 else: raise AssertionError("missing verifier version accepted")
 obs=load("github-hosted-runner.json"); obs.pop("evidence_refs")
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError: pass
 else: raise AssertionError("missing evidence references accepted")


def test_ready_lifecycle_result_binds_environment_and_evidence_digest():
 obs=load("github-hosted-runner.json")
 result=ENGINE.transition_lifecycle("validating","ready",observation=obs,now=now())
 normalized=ENGINE.validate_observation(obs)
 assert result["environment_id"]==normalized["identity"]["environment_id"]
 assert result["observation_digest"]==normalized["evidence_digest"]
 assert result["verifier_version"]==obs["verifier_version"]


def test_container_vm_and_bare_metal_observation_fixtures_validate():
 expected={"container":"container.json","vm":"vm.json","bare_metal":"bare-metal.json"}
 for execution_class,filename in expected.items():
  normalized=ENGINE.validate_observation(load(filename))
  assert normalized["identity"]["execution_class"]==execution_class
  assert normalized["source"]["kind"]=="synthetic_fixture"


def test_coverage_gaps_must_be_explicit_to_match_observation_schema():
 obs=load("github-hosted-runner.json")
 obs["coverage"].pop("gaps")
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "coverage.gaps" in str(exc)
 else: raise AssertionError("missing coverage.gaps accepted")


def test_observation_rejects_schema_unknown_fields_at_each_boundary():
 obs=load("github-hosted-runner.json")
 obs["unexpected"]="value"
 for candidate in (obs,):
  try: ENGINE.validate_observation(candidate)
  except ENGINE.EnvironmentError as exc: assert "unsupported fields" in str(exc)
  else: raise AssertionError("unknown observation field accepted")
 obs=load("github-hosted-runner.json"); obs["identity"]["display_name"]="mutable"
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "identity" in str(exc)
 else: raise AssertionError("unknown identity field accepted")
 obs=load("github-hosted-runner.json"); obs["identity"]["provider"]["region"]="ca"
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "identity.provider" in str(exc)
 else: raise AssertionError("unknown provider field accepted")
 obs=load("github-hosted-runner.json"); obs["source"]["adapter_extra"]="x"
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "source" in str(exc)
 else: raise AssertionError("unknown source field accepted")
 obs=load("github-hosted-runner.json"); obs["capabilities"]["cpu.cores"]["adapter_extra"]="x"
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "capabilities.cpu.cores" in str(exc)
 else: raise AssertionError("unknown capability field accepted")


def test_evidence_and_gap_arrays_reject_duplicates_and_untrimmed_values():
 obs=load("github-hosted-runner.json"); obs["evidence_refs"].append(obs["evidence_refs"][0])
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "unique trimmed" in str(exc)
 else: raise AssertionError("duplicate evidence reference accepted")
 obs=load("github-hosted-runner.json"); obs["coverage"]={"complete":False,"gaps":["missing gpu","missing gpu"]}
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "unique trimmed" in str(exc)
 else: raise AssertionError("duplicate coverage gap accepted")


def test_camel_case_and_acronym_secret_fields_are_rejected_recursively():
 for secret_key in ("clientSecret", "APIKey", "clientAPIKey"):
  obs=load("github-hosted-runner.json"); obs["metadata"]={secret_key:"not-real"}
  try: ENGINE.validate_observation(obs)
  except ENGINE.EnvironmentError as exc: assert "secret-bearing" in str(exc)
  else: raise AssertionError(f"secret field {secret_key} accepted")


def test_requirements_reject_schema_unknown_fields():
 obs=load("github-hosted-runner.json")
 requirements={"schema_version":1,"capabilities":{"os.family":"linux"},"unexpected":True}
 try: ENGINE.evaluate_compatibility(obs,requirements,now=now())
 except ENGINE.EnvironmentError as exc: assert "requirements" in str(exc)
 else: raise AssertionError("unknown requirements field accepted")


def test_observation_identity_enums_match_schema_case_sensitively():
 obs=load("github-hosted-runner.json"); obs["identity"]["provider"]["kind"]="GitHub"
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "schema enum" in str(exc)
 else: raise AssertionError("non-canonical provider kind accepted")
 obs=load("github-hosted-runner.json"); obs["identity"]["execution_class"]="HOSTED_RUNNER"
 try: ENGINE.validate_observation(obs)
 except ENGINE.EnvironmentError as exc: assert "schema enum" in str(exc)
 else: raise AssertionError("non-canonical execution class accepted")


def test_freshness_rejects_naive_clock_values():
 obs=load("github-hosted-runner.json")
 req={"schema_version":1,"capabilities":{"os.family":"linux"}}
 try:
  ENGINE.evaluate_compatibility(obs,req,now=datetime(2026,12,18,13,0))
 except ENGINE.EnvironmentError as exc:
  assert "timezone-aware" in str(exc)
 else:
  raise AssertionError("naive clock accepted")


def test_lifecycle_rejects_invalid_freshness_windows():
 obs=load("github-hosted-runner.json")
 for invalid in (0,-1,1.5,True):
  try:
   ENGINE.transition_lifecycle("validating","ready",observation=obs,now=now(),max_age_seconds=invalid)
  except ENGINE.EnvironmentError as exc:
   assert "max_age_seconds" in str(exc)
  else:
   raise AssertionError(f"invalid freshness window accepted: {invalid}")


def test_lifecycle_rejects_naive_clock_values():
 obs=load("github-hosted-runner.json")
 try:
  ENGINE.transition_lifecycle("validating","ready",observation=obs,now=datetime(2026,12,18,13,0))
 except ENGINE.EnvironmentError as exc:
  assert "timezone-aware" in str(exc)
 else:
  raise AssertionError("naive lifecycle clock accepted")
