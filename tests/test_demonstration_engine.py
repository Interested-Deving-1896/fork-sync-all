"""Tests for the offline Demonstration & Distinction Engine."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "demonstration_engine.py"
spec = importlib.util.spec_from_file_location("demonstration_engine", MODULE)
de = importlib.util.module_from_spec(spec)
spec.loader.exec_module(de)


def sample():
    return {
        "demo_id": "demo:unit-1",
        "claim": "the parser accepts a valid manifest",
        "source_revision": {"commit": "a" * 40},
        "environment": {"python": "3.12"},
        "procedure": ["run parser against fixture"],
        "expected": {"exit_code": 0},
        "observed": {"exit_code": 0},
        "evidence": [{"reference": "artifact:test-log", "digest": "b" * 64}],
        "limitations": ["offline fixture only"],
        "verification": "unverified",
        "implementation_state": "implemented",
    }


def test_matching_observation_is_not_independent_verification():
    report = de.assess_demonstration(sample())
    assert report["outcome"] == "observations_match"
    assert report["verification"] == "unverified"
    assert report["distinctions"]["verified_outcome"] == "not_established"


def test_self_asserted_verified_string_is_ignored():
    data = sample()
    data["verification"] = "verified"
    report = de.assess_demonstration(data)
    assert report["verification"] == "unverified"
    assert report["claimed_verification"] == "verified"
    assert report["distinctions"]["verified_outcome"] == "not_established"
    assert "UNTRUSTED_VERIFICATION_CLAIM_IGNORED" in report["warnings"]


def test_mismatched_observation_is_reported():
    data = sample()
    data["observed"] = {"exit_code": 1}
    assert de.assess_demonstration(data)["outcome"] == "mismatch"


def test_mutable_or_missing_source_revision_fails_closed():
    data = sample()
    data["source_revision"] = {"ref": "main"}
    report = de.assess_demonstration(data)
    assert report["outcome"] == "inconclusive"
    assert any("immutable 40-character" in x for x in report["errors"])


def test_missing_evidence_digest_is_rejected():
    data = sample()
    data["evidence"] = [{"reference": "artifact:log"}]
    assert de.assess_demonstration(data)["errors"]


def test_demonstration_is_never_executed_by_assessor():
    report = de.assess_demonstration(sample())
    assert report["execution"] == {
        "demonstration_executed": False, "network_accessed": False, "mutation_enabled": False
    }
