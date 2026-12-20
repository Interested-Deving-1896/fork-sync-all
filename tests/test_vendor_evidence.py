"""Tests for FSA's offline operation/evidence engines."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "vendor_evidence.py"
spec = importlib.util.spec_from_file_location("vendor_evidence", MODULE)
ve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ve)


def record():
    return {
        "operation": {
            "operation_id": "fsa-op-test-0001",
            "namespace": "fsa",
            "kind": "mirror-observation",
            "state": "completed",
        },
        "observation": {
            "provider": "github",
            "adapter_id": "snapshot-json/v1",
            "observed_at": "2026-11-29T12:00:00Z",
            "completeness": "complete",
            "pagination_complete": True,
        },
        "evidence": [{
            "evidence_id": "evidence:1",
            "claim_scope": "operation completion",
            "digest": "a" * 64,
            "verification": "verified",
        }],
        "execution": {"network_accessed": False, "mutation_enabled": False},
    }


def test_idempotency_key_produces_stable_operation_id():
    a = ve.create_operation_id("fsa", "mirror", "request-1")
    b = ve.create_operation_id("fsa", "mirror", "request-1")
    c = ve.create_operation_id("fsa", "mirror", "request-2")
    assert a == b
    assert a != c
    assert a.startswith("fsa-op-")


def test_no_idempotency_key_produces_distinct_ids():
    assert ve.create_operation_id("fsa", "audit") != ve.create_operation_id("fsa", "audit")


def test_completed_claim_requires_complete_verified_evidence():
    result = ve.evaluate_claim(record(), "operation_completed")
    assert result["result"] == "proven"


def test_attempted_is_not_completed():
    data = record()
    data["operation"]["state"] = "attempted"
    result = ve.evaluate_claim(data, "operation_completed")
    assert result["result"] == "inconclusive"
    assert "not completed" in result["limitations"][0]


def test_partial_observation_prevents_proof():
    data = record()
    data["observation"]["pagination_complete"] = False
    assert ve.evaluate_claim(data, "operation_completed")["result"] == "inconclusive"


def test_warning_is_not_proof_and_distinctions_are_explicit():
    data = record()
    data["operation"]["state"] = "attempted"
    signals = ve.classify_warnings(data)
    assert any(x["code"] == "OPERATION_NOT_PROVEN_COMPLETE" for x in signals)
    distinctions = ve.apply_distinctions(data)
    warning = next(x for x in distinctions if x["concept_a"] == "warning")
    assert warning["outcome"] == "distinct"


def test_adapter_redacts_secret_fields_before_digest():
    normalized = ve.normalize_observation(
        "github", "snapshot-json/v1",
        {"id": 42, "token": "do-not-retain", "nested": {"password": "hidden", "ok": True}},
        "2026-11-29T12:00:00Z",
    )
    assert normalized["provider_object_id"] == "42"
    assert normalized["raw_evidence_digest"]
    assert normalized["redactions"]


def test_adapter_capabilities_fail_closed():
    assert ve.adapter_capabilities({}) == {
        "read_only": False, "network_accessed": False, "mutation_enabled": False
    }
    assert ve.adapter_capabilities({
        "read_only": True, "network_accessed": False, "mutation_enabled": False
    })["read_only"] is True


def test_process_rejects_missing_safe_execution_declaration():
    data = record()
    data["execution"]["mutation_enabled"] = True
    try:
        ve.process(data)
    except ValueError as exc:
        assert "network_accessed=false" in str(exc)
    else:
        raise AssertionError("unsafe execution declaration was accepted")


def test_unknown_claim_is_inconclusive():
    assert ve.evaluate_claim(record(), "arbitrary_claim")["result"] == "inconclusive"


def test_inline_credentials_are_redacted_from_strings():
    value = {
        "message": "Authorization: Bearer abc.def-123",
        "url": "https://user:password@example.invalid/a?access_token=secret-value",
        "note": "token=ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
    }
    safe = ve._redact(value)
    rendered = ve._canonical(safe)
    for secret in ("abc.def-123", "password@example", "secret-value",
                   "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"):
        assert secret not in rendered
    assert "[REDACTED]" in rendered


def test_private_key_pem_block_is_redacted():
    safe = ve._redact({"details": "-----BEGIN PRIVATE KEY-----\\nprivate-material\\n-----END PRIVATE KEY-----"})
    assert "private-material" not in safe["details"]
    assert "[REDACTED]" in safe["details"]
