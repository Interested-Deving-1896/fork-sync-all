"""Tests for the offline vendor integrity analysis engines."""
import json
from conftest import run_validator


def snapshot():
    return {
        "schema_version": "1.0",
        "run_id": "test-run",
        "authorities": [{"canonical_id": "repo:x", "provider_id": "github"}],
        "observations": [
            {"object_id": "a", "provider_id": "github", "canonical_id": "repo:x",
             "origin_id": "github:x", "digest": "a" * 64,
             "operation_id": "op-1", "idempotency_key": "idem-0001"},
            {"object_id": "b", "provider_id": "gitlab", "canonical_id": "repo:x",
             "origin_id": "gitlab:x", "parent_origin_ids": ["github:x"],
             "digest": "b" * 64, "operation_id": "op-1", "idempotency_key": "idem-0001"},
        ],
    }


def run(tmp_path, data):
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(data))
    return run_validator("vendor-integrity.py", str(path))


def test_reports_provenance_comparison_conflict_and_echo(tmp_path):
    code, output = run(tmp_path, snapshot())
    assert code == 0
    report = json.loads(output)
    assert report["execution_enabled"] is False
    assert len(report["provenance"]) == 2
    assert report["comparisons"][0]["identical"] is False
    assert report["reconciliation"]["conflict_count"] == 1
    assert report["echo_loop"]["finding_count"] == 2


def test_detects_origin_chain_cycle(tmp_path):
    data = snapshot()
    data["observations"][0]["parent_origin_ids"] = ["gitlab:x"]
    code, output = run(tmp_path, data)
    assert code == 0
    assert json.loads(output)["origin_chain"]["cycle_count"] == 1


def test_identical_observations_are_clean(tmp_path):
    data = snapshot()
    data["observations"][1]["digest"] = "a" * 64
    data["observations"][1].pop("operation_id")
    data["observations"][1].pop("idempotency_key")
    code, output = run(tmp_path, data)
    assert code == 0
    report = json.loads(output)
    assert report["status"] == "clean"
    assert report["reconciliation"]["conflict_count"] == 0


def test_rejects_invalid_digest(tmp_path):
    data = snapshot()
    data["observations"][0]["digest"] = "not-a-digest"
    code, output = run(tmp_path, data)
    assert code == 1
    assert "SHA-256" in output


def test_accepts_typed_sha256_digest_record(tmp_path):
    data = snapshot()
    data["observations"][0]["digest_record"] = {
        "schema_version": "1.0",
        "algorithm": "sha-256",
        "encoding": "hex-lower",
        "scope": "blob",
        "canonicalization": "raw-bytes-v1",
        "subject": "repo:x",
        "value": "a" * 64,
    }
    code, output = run(tmp_path, data)
    assert code == 0
    report = json.loads(output)
    assert report["provenance"][0]["digest_metadata_state"] == "typed"


def test_rejects_typed_digest_algorithm_downgrade(tmp_path):
    data = snapshot()
    data["observations"][0]["digest_record"] = {
        "schema_version": "1.0",
        "algorithm": "sha-1",
        "encoding": "hex-lower",
        "scope": "blob",
        "canonicalization": "raw-bytes-v1",
        "subject": "repo:x",
        "value": "a" * 64,
    }
    code, output = run(tmp_path, data)
    assert code == 1
    assert "digest_record" in output


def test_rejects_empty_observations(tmp_path):
    data = snapshot()
    data["observations"] = []
    code, output = run(tmp_path, data)
    assert code == 1
    assert "non-empty array" in output


def test_missing_input_fails_closed(tmp_path):
    code, output = run_validator("vendor-integrity.py", str(tmp_path / "missing.json"))
    assert code == 2
    assert "cannot read input" in output


def test_rejects_typed_digest_bound_to_different_subject(tmp_path):
    data = snapshot()
    data["observations"][0]["digest_record"] = {
        "schema_version": "1.0",
        "algorithm": "sha-256",
        "encoding": "hex-lower",
        "scope": "blob",
        "canonicalization": "raw-bytes-v1",
        "subject": "another-repo",
        "value": "a" * 64,
    }
    code, output = run(tmp_path, data)
    assert code == 1
    assert "digest_record" in output
