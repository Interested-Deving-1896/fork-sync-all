from __future__ import annotations
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("branch_update_intent",ROOT/"scripts"/"branch_update_intent.py")
MODULE=importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

def intent(**overrides):
    value={
      "schema_version":1,"intent_id":"branch-refresh-001","provider":"github",
      "provider_instance":"https://github.com","repository":"owner/repo",
      "source_ref":"refs/heads/main","source_sha":"a"*40,
      "target_ref":"refs/heads/topic","target_observed_sha":"b"*40,
      "target_expected_sha":"b"*40,"operation":"provider_merge_update",
      "strategy":"provider_merge_only","snapshot_id":"snapshot-001",
      "observed_at":"2026-12-10T16:00:00Z",
      "evidence":{"inventory_complete":True,"comparison_consistent":True,
        "source_ref_exists":True,"target_ref_exists":True,"target_protected":False,
        "source_ahead_by":4,"target_ahead_by":0,"ancestry":"target_behind_source"}
    }
    value.update(overrides)
    return value

def test_valid_intent_is_only_plan_input_and_never_execution_permission():
    result=MODULE.validate_intent(intent())
    assert result["valid"] is True
    assert result["disposition"]=="plan_input_only"
    assert result["mutation_plan_created"] is False
    assert result["authorization_checked"] is False
    assert result["execution_permitted"] is False
    assert result["provider_io_performed"] is False

def test_target_sha_drift_is_rejected():
    try: MODULE.validate_intent(intent(target_observed_sha="c"*40))
    except MODULE.IntentError as exc: assert "drifted" in str(exc)
    else: raise AssertionError("target SHA drift must fail closed")

def test_incomplete_or_unknown_inventory_is_rejected():
    value=intent(); value["evidence"]["inventory_complete"]=False
    try: MODULE.validate_intent(value)
    except MODULE.IntentError: pass
    else: raise AssertionError("incomplete inventory must fail closed")

def test_protected_or_unknown_target_is_rejected():
    for protected in (True,None):
        value=intent(); value["evidence"]["target_protected"]=protected
        try: MODULE.validate_intent(value)
        except MODULE.IntentError: continue
        raise AssertionError("protected/unknown target must fail closed")

def test_divergence_and_unknown_ancestry_require_manual_review():
    for ancestry,source_ahead,target_ahead in (("diverged",2,1),("unknown",0,0),("unrelated",0,0),("source_behind_target",0,3)):
        value=intent(operation="manual_review",strategy="manual")
        value["evidence"].update({"ancestry":ancestry,"source_ahead_by":source_ahead,"target_ahead_by":target_ahead})
        assert MODULE.validate_intent(value)["execution_permitted"] is False

def test_force_delete_rebase_and_unknown_operations_are_not_in_contract():
    for operation,strategy in (("force_update","force"),("delete_ref","delete"),("rebase","rebase"),("arbitrary","arbitrary")):
        try: MODULE.validate_intent(intent(operation=operation,strategy=strategy))
        except MODULE.IntentError: continue
        raise AssertionError("unlisted mutation class must be rejected")

def test_unexpected_fields_and_missing_evidence_are_rejected():
    value=intent(); value["force"]=True
    try: MODULE.validate_intent(value)
    except MODULE.IntentError: pass
    else: raise AssertionError("unknown permission-bearing fields must be rejected")

def test_source_and_target_refs_must_be_distinct():
    value=intent()
    value["target_ref"]=value["source_ref"]
    try: MODULE.validate_intent(value)
    except MODULE.IntentError as exc: assert "distinct" in str(exc)
    else: raise AssertionError("same source and target ref must be rejected")
