"""Regression tests for the offline FSA Association Engine."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "association_engine.py"
spec = importlib.util.spec_from_file_location("association_engine", MODULE)
ae = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ae)


def sample():
    return {
        "entities": [{"id": "repo:a"}, {"id": "issue:1"}, {"id": "test:1"}],
        "associations": [
            {"source_id": "repo:a", "relation": "tracks", "target_id": "issue:1",
             "state": "observed", "provenance": "snapshot:1"},
            {"source_id": "issue:1", "relation": "validated_by", "target_id": "test:1",
             "state": "declared", "provenance": "manifest:1"},
        ],
    }


def test_valid_associations_are_reported_without_authority_upgrade():
    report = ae.validate_associations(sample())
    assert report["valid"] is True
    assert report["structurally_valid_association_count"] == 2
    assert report["trust_policy"]["verified_granted"] is False


def test_dangling_references_fail_closed():
    data = sample()
    data["associations"][0]["target_id"] = "missing:1"
    report = ae.validate_associations(data)
    assert report["valid"] is False
    assert any(x["code"] == "TARGET_DANGLING" for x in report["errors"])


def test_inferred_association_is_never_promoted():
    data = sample()
    data["associations"][0]["state"] = "inferred"
    report = ae.validate_associations(data)
    assert report["valid"] is True
    assert report["trust_policy"]["inferred_promoted"] is False
    assert any(x["code"] == "INFERENCE_NOT_VERIFICATION" for x in report["warnings"])


def test_duplicate_associations_are_reported():
    data = sample()
    data["associations"].append(dict(data["associations"][0]))
    report = ae.validate_associations(data)
    assert any(x["code"] == "DUPLICATE_ASSOCIATION" for x in report["warnings"])


def test_dependency_cycles_are_rejected():
    data = sample()
    data["associations"] = [
        {"source_id": "repo:a", "relation": "depends_on", "target_id": "issue:1",
         "state": "declared", "provenance": "manifest:1"},
        {"source_id": "issue:1", "relation": "depends_on", "target_id": "repo:a",
         "state": "declared", "provenance": "manifest:1"},
    ]
    report = ae.validate_associations(data)
    assert report["valid"] is False
    assert any(x["code"] == "DEPENDENCY_CYCLE" for x in report["errors"])


def test_missing_provenance_is_visible():
    data = sample()
    del data["associations"][0]["provenance"]
    report = ae.validate_associations(data)
    assert any(x["code"] == "PROVENANCE_MISSING" for x in report["warnings"])
