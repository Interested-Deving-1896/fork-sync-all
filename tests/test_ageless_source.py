"""Contract tests for the offline Ageless Source evaluator."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "ageless-source.py"
SPEC = importlib.util.spec_from_file_location("ageless_source", MODULE)
ageless = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ageless)


def snapshot():
    return {
        "schema_version": "1.0",
        "repositories": [
            {
                "repository_id": rid, "url": url, "revision": "%040x" % (i + 1),
                "lineage": {"status": "unknown"},
                "license": {"status": "unverified", "evidence_ref": "capture:license"},
                "build_contract": {"status": "unverified", "evidence_ref": "capture:build"},
            }
            for i, (rid, url) in enumerate(ageless.REPOSITORIES.items())
        ],
        "store_catalog": {
            "packages": [{"package_id": "example.package", "version": "1.0.0",
                          "sha256": "a" * 64, "advisories": ["ADV-0001"]}],
            "signature": {"status": "not_checked"},
        },
        "distro_evidence": [{"source_repository": "agelesslinux.org", "source_ref": "capture:distro"}],
        "hardware_profiles": [{"source_repository": "agelesslinux", "board": "example-board",
                               "architecture": "aarch64", "evidence_state": "declared"}],
        "policy_claims": [{"source_repository": "agelesslinux.org", "claim": "example policy statement",
                           "source_ref": "capture:policy", "review_state": "unreviewed"}],
    }


def test_valid_snapshot_is_structural_only():
    data = snapshot()
    assert ageless.validate(data) == []
    report = ageless.analyze(data)
    assert report["status"] == "structurally_valid"
    assert report["execution_enabled"] is False
    assert report["network_accessed"] is False
    assert report["signature_cryptographically_verified"] is False
    assert report["coverage"]["all_repositories_pinned"] is True


def test_rejects_unpinned_or_short_commit_sha():
    data = snapshot()
    data["repositories"][0]["revision"] = "main"
    assert any("full 40-character commit SHA" in e for e in ageless.validate(data))


def test_rejects_repository_url_identity_mismatch():
    data = snapshot()
    data["repositories"][0]["url"] = "https://example.invalid/repo"
    assert any("does not match" in e for e in ageless.validate(data))


def test_requires_explicit_fork_parent():
    data = snapshot()
    data["repositories"][0]["lineage"] = {"status": "verified_fork"}
    assert any("parent_repository is required" in e for e in ageless.validate(data))


def test_rejects_duplicate_repository_ids():
    data = snapshot()
    data["repositories"].append(dict(data["repositories"][0]))
    assert any("duplicate repository_id" in e for e in ageless.validate(data))


def test_rejects_invalid_package_digest():
    data = snapshot()
    data["store_catalog"]["packages"][0]["sha256"] = "not-a-digest"
    assert any("SHA-256 digest" in e for e in ageless.validate(data))


def test_signature_status_never_becomes_verified_proof():
    data = snapshot()
    data["store_catalog"]["signature"] = {
        "status": "verified", "verification_evidence_ref": "capture:untrusted-claim"
    }
    assert ageless.validate(data) == []
    report = ageless.analyze(data)
    assert report["store"]["signature_trust"] == "not_established"
    assert report["signature_cryptographically_verified"] is False


def test_tested_hardware_requires_evidence_reference():
    data = snapshot()
    data["hardware_profiles"][0]["evidence_state"] = "tested"
    assert any("tested state requires test_evidence_ref" in e for e in ageless.validate(data))


def test_policy_claim_requires_review_state_and_source():
    data = snapshot()
    data["policy_claims"][0]["review_state"] = "legal_conclusion"
    assert any("review_state is invalid" in e for e in ageless.validate(data))


def test_rejects_age_or_identity_data():
    for forbidden_key in ("date_of_birth", "birth_date", "dob", "age", "identity"):
        data = snapshot()
        data["personal"] = {forbidden_key: "sensitive"}
        assert any(
            "personal age/identity data is out of scope" in error
            for error in ageless.validate(data)
        ), f"expected {forbidden_key!r} to be rejected"


def test_rejects_credentials():
    data = snapshot()
    data["credentials"] = {"access_token": "do-not-store"}
    assert any("credentials must not be present" in e for e in ageless.validate(data))


def test_incomplete_repository_set_is_reported_as_incomplete():
    data = snapshot()
    data["repositories"].pop()
    assert ageless.validate(data) == []
    assert ageless.analyze(data)["coverage"]["all_repositories_pinned"] is False
