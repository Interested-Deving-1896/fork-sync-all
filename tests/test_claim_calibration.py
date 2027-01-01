"""Tests for the read-only Claim Calibration Engine."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "claim_calibration.py"
spec = importlib.util.spec_from_file_location("claim_calibration", MODULE)
calibration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calibration)

def evidence(state="completed", coverage="complete", fresh=True, verification="verified"):
    return {"evidence_id": "evidence:1", "scope": "repo:main", "state": state,
            "coverage": coverage, "fresh": fresh, "verification": verification,
            "source_id": "github:owner/repo", "source_revision": "a" * 40,
            "observed_at": "2026-12-03T16:00:00Z", "verifier": "fsa-test-verifier/1",
            "policy_version": "test-policy/1"}

def claim(kind="completed", asserted_state="completed"):
    return {"claim_id": "claim:1", "text": "The operation completed.", "scope": "repo:main",
            "kind": kind, "asserted_state": asserted_state}

def test_supported_claim_requires_fresh_verified_same_scope_evidence():
    result = calibration.evaluate_claim(claim(), [evidence()])
    assert result["finding"] == "supported"
    assert result["evidence_refs"] == ["evidence:1"]

def test_dispatch_does_not_support_completion():
    result = calibration.evaluate_claim(claim(), [evidence(state="dispatched")])
    assert result["finding"] == "overstated"

def test_merge_claim_not_supported_by_integration_only():
    result = calibration.evaluate_claim(claim(asserted_state="merged"), [evidence(state="integrated")])
    assert result["finding"] == "overstated"

def test_stale_or_unverified_evidence_is_inconclusive():
    assert calibration.evaluate_claim(claim(), [evidence(fresh=False)])["finding"] == "inconclusive"
    assert calibration.evaluate_claim(claim(), [evidence(verification="observed")])["finding"] == "inconclusive"

def test_partial_coverage_prevents_supported_completeness_claim():
    result = calibration.evaluate_claim(claim(), [evidence(coverage="partial")])
    assert result["finding"] == "inconclusive"

def test_negative_claim_flags_omitted_verified_progress():
    result = calibration.evaluate_claim(claim(kind="no_work"), [evidence(state="verified")])
    assert result["finding"] == "understated"

def test_negative_claim_requires_complete_evidence_for_absence():
    assert calibration.evaluate_claim(claim(kind="no_work"), [evidence(state="planned")])["finding"] == "supported"
    assert calibration.evaluate_claim(claim(kind="no_work"), [evidence(state="planned", coverage="partial")])["finding"] == "inconclusive"

def test_other_scope_does_not_support_claim():
    item = evidence()
    item["scope"] = "different-repo"
    assert calibration.evaluate_claim(claim(), [item])["finding"] == "inconclusive"

def test_evaluator_is_read_only_and_deterministic():
    payload = {"claims": [claim()], "evidence": [evidence()]}
    first = calibration.evaluate(payload)
    assert first == calibration.evaluate(payload)
    assert first["read_only"] is True

def test_not_completed_claim_is_not_understated_by_started_evidence():
    result = calibration.evaluate_claim(
        claim(kind="not_completed"), [evidence(state="started")]
    )
    assert result["finding"] == "supported"

def test_not_completed_claim_is_understated_by_completed_evidence():
    result = calibration.evaluate_claim(
        claim(kind="not_completed"), [evidence(state="completed")]
    )
    assert result["finding"] == "understated"

def test_conflicting_verified_lifecycle_states_are_inconclusive():
    later = evidence(state="completed")
    earlier = evidence(state="dispatched")
    earlier["evidence_id"] = "evidence:2"
    result = calibration.evaluate_claim(claim(), [later, earlier])
    assert result["finding"] == "inconclusive"

def test_evidence_provenance_is_preserved_in_findings():
    result = calibration.evaluate_claim(claim(), [evidence()])
    provenance = result["evidence_provenance"][0]
    assert provenance["source_revision"] == "a" * 40
    assert provenance["verifier"] == "fsa-test-verifier/1"

def test_missing_source_revision_or_verifier_is_inconclusive():
    item = evidence()
    item.pop("source_revision")
    assert calibration.evaluate_claim(claim(), [item])["finding"] == "inconclusive"
    item = evidence()
    item.pop("verifier")
    assert calibration.evaluate_claim(claim(), [item])["finding"] == "inconclusive"

def test_blocked_state_requires_exact_evidence_not_a_nearby_state():
    blocked = claim(kind="blocked")
    assert calibration.evaluate_claim(blocked, [evidence(state="blocked")])["finding"] == "supported"
    assert calibration.evaluate_claim(blocked, [evidence(state="failed")])["finding"] == "inconclusive"

def test_mergeable_does_not_support_a_merged_claim():
    result = calibration.evaluate_claim(
        claim(asserted_state="merged"), [evidence(state="mergeable")]
    )
    assert result["finding"] == "overstated"

def test_unknown_evidence_state_cannot_support_absence_claim():
    result = calibration.evaluate_claim(
        claim(kind="not_completed"), [evidence(state="unclassified")]
    )
    assert result["finding"] == "inconclusive"

def test_conflicting_non_success_states_are_inconclusive():
    first = evidence(state="blocked")
    second = evidence(state="failed")
    second["evidence_id"] = "evidence:2"
    result = calibration.evaluate_claim(claim(kind="blocked"), [first, second])
    assert result["finding"] == "inconclusive"

def test_existing_vendor_evidence_envelope_is_consumed_without_inventing_provenance():
    record = {
        "operation": {"operation_id": "fsa-op-test-0001", "state": "completed"},
        "observation": {
            "provider": "github", "adapter_id": "snapshot-json/v1",
            "provider_object_id": "42", "observed_at": "2026-12-03T16:00:00Z",
            "completeness": "complete", "pagination_complete": True,
            "fresh": True, "source_revision": "b" * 64,
        },
        "evidence": [{
            "evidence_id": "evidence:vendor:1", "claim_scope": "operation completion",
            "digest": "c" * 64, "verification": "verified",
            "verifier": "fsa-vendor-evidence/1", "policy_version": "evidence-contract/1",
        }],
        "signals": [],
    }
    payload = {
        "record": record,
        "claims": [{
            "claim_id": "claim:vendor:1", "text": "Operation completed.",
            "scope": "operation completion", "kind": "completed",
            "asserted_state": "completed",
        }],
    }
    result = calibration.evaluate(payload)
    finding = result["findings"][0]
    assert finding["finding"] == "supported"
    assert finding["evidence_provenance"][0]["source_id"] == "github:snapshot-json/v1:42"
    assert finding["evidence_provenance"][0]["source_revision"] == "c" * 64

def test_vendor_evidence_partial_or_stale_observation_is_inconclusive():
    record = {
        "operation": {"operation_id": "fsa-op-test-0001", "state": "completed"},
        "observation": {
            "provider": "github", "adapter_id": "snapshot-json/v1",
            "observed_at": "2026-12-03T16:00:00Z",
            "completeness": "complete", "pagination_complete": False, "fresh": True,
        },
        "evidence": [{
            "evidence_id": "evidence:vendor:2", "claim_scope": "operation completion",
            "digest": "d" * 64, "verification": "verified",
            "verifier": "fsa-vendor-evidence/1", "policy_version": "evidence-contract/1",
        }],
        "signals": [],
    }
    payload = {
        "record": record,
        "claims": [{
            "claim_id": "claim:vendor:2", "text": "Operation completed.",
            "scope": "operation completion", "kind": "completed",
            "asserted_state": "completed",
        }],
    }
    assert calibration.evaluate(payload)["findings"][0]["finding"] == "inconclusive"

def test_cli_rejects_oversized_input_without_echoing_payload():
    payload = b" " * (calibration.MAX_INPUT_BYTES + 1)
    result = subprocess.run(
        [sys.executable, str(MODULE)],
        input=payload,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert b"claim calibration input rejected" in result.stderr
    assert b" " * 128 not in result.stdout

def test_evaluate_rejects_non_object_payload():
    try:
        calibration.evaluate([])
    except AttributeError:
        assert False, "non-object payload should be rejected with ValueError"
    except ValueError:
        pass
    else:
        assert False, "non-object payload should be rejected"

def test_cli_emits_report_for_valid_structured_input():
    payload = {"claims": [claim()], "evidence": [evidence()]}
    result = subprocess.run(
        [sys.executable, str(MODULE)],
        input=json.dumps(payload).encode("utf-8"),
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    report = json.loads(result.stdout)
    assert report["read_only"] is True
    assert report["summary"]["supported"] == 1

def test_cli_rejects_malformed_json_without_echoing_input():
    payload = b'{"claim_text":"do-not-echo"'
    result = subprocess.run(
        [sys.executable, str(MODULE)],
        input=payload,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert b"claim calibration input rejected" in result.stderr
    assert b"do-not-echo" not in result.stdout + result.stderr
