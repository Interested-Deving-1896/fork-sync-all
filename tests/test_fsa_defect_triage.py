"""Offline tests for read-only FSA defect normalization and triage."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "fsa_defect_triage", ROOT / "scripts" / "fsa_defect_triage.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

SHA_A = "a" * 40
SHA_B = "b" * 40


def observation(**overrides):
    value = {
        "repository": "example/project",
        "component": ".github/workflows/build.yml",
        "fingerprint": "yaml-parser:line-42:unexpected-token",
        "revision": SHA_A,
        "source": "ci",
        "severity": "high",
        "classification": "workflow_config",
        "observed_at": "2026-11-30T12:00:00Z",
        "summary": "Workflow YAML parser failed at line 42",
        "evidence_uri": "https://example.invalid/run/123",
    }
    value.update(overrides)
    return value


def test_equivalent_observations_group_and_preserve_occurrences():
    first = observation()
    second = observation(revision=SHA_B, observed_at="2026-11-30T13:00:00+00:00",
                         evidence_uri="https://example.invalid/run/456")
    report = MODULE.normalize_defects([second, first])
    assert report["mode"] == "read_only_triage"
    assert report["mutations_performed"] == 0
    assert len(report["records"]) == 1
    record = report["records"][0]
    assert record["triage_state"] == "needs_reproduction"
    assert record["root_cause"] == "unconfirmed"
    assert record["remediation_authorization"] == "not_authorized"
    assert len(record["occurrences"]) == 2
    assert record["occurrences"][0]["revision"] == SHA_A
    assert record["occurrences"][1]["revision"] == SHA_B


def test_output_is_deterministic_and_duplicate_occurrences_are_idempotent():
    item = observation()
    one = MODULE.normalize_defects([item, item])
    two = MODULE.normalize_defects([item])
    assert one == two
    assert len(one["records"][0]["occurrences"]) == 1


def test_distinct_component_or_fingerprint_creates_distinct_defect():
    report = MODULE.normalize_defects([
        observation(),
        observation(component="src/app.py"),
        observation(fingerprint="different-signature"),
    ])
    assert len(report["records"]) == 3


def test_high_risk_and_critical_defects_require_human_triage():
    records = MODULE.normalize_defects([
        observation(classification="security_sensitive"),
        observation(fingerprint="critical", severity="critical"),
    ])["records"]
    assert all(record["triage_state"] == "needs_human_review" for record in records)
    assert all(record["next_step"] == "human_triage" for record in records)


def test_conflicting_classification_for_same_identity_fails_closed():
    try:
        MODULE.normalize_defects([
            observation(),
            observation(classification="source", revision=SHA_B),
        ])
    except MODULE.DefectInputError as exc:
        assert "conflicting severity/classification" in str(exc)
    else:
        raise AssertionError("conflicting classifications were accepted")


def test_invalid_revision_source_and_timezone_are_rejected():
    invalid = (
        observation(revision="main"),
        observation(source=[]),
        observation(severity=[]),
        observation(classification=[]),
        observation(observed_at="2026-11-30T12:00:00"),
        observation(repository="../project"),
    )
    for item in invalid:
        try:
            MODULE.normalize_defects([item])
        except MODULE.DefectInputError:
            pass
        else:
            raise AssertionError(f"invalid observation accepted: {item!r}")


def test_empty_observation_set_is_valid_and_read_only():
    report = MODULE.normalize_defects([])
    assert report["records"] == []
    assert report["mutations_performed"] == 0
    assert len(report["report_sha256"]) == 64
