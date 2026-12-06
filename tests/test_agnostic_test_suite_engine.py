from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
HEAD = "a" * 40
BASE = "b" * 40
PLAN = "c" * 64
SPEC = importlib.util.spec_from_file_location("agnostic_test_suite_engine", ROOT / "scripts" / "agnostic_test_suite_engine.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def suite(**overrides):
    value = {
        "id": "unit.python", "owner": "core", "path": "tests/unit", "framework": "pytest",
        "invocation": {"executable": "python", "arguments": ["-m", "pytest"]},
        "side_effect_class": "isolated", "target_matrix": ["linux/amd64"],
        "prerequisites": [], "timeout_seconds": 120,
    }
    value.update(overrides)
    return value


def inventory(*suites, coverage="partial"):
    return {"schema_version": 1, "repository_revision": HEAD,
            "discovery": {"coverage": coverage, "coverage_reasons": ["heuristics are incomplete"]},
            "declared_suites": list(suites), "inferred_candidates": []}


def test_discovery_never_executes_and_reports_partial_coverage(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_example.py").write_text("raise RuntimeError('must not execute')", encoding="utf-8")
    found = MODULE.discover(tmp_path, HEAD)
    assert found["execution"] == "none"
    assert found["discovery"]["coverage"] == "partial"
    assert found["inferred_candidates"][0]["provenance"] == "inferred"


def test_manifest_discovery_marks_entries_declared(tmp_path):
    (tmp_path / MODULE.MANIFEST).write_text(json.dumps({"schema_version": 1, "suites": [suite()]}), encoding="utf-8")
    found = MODULE.discover(tmp_path, "abc123")
    assert found["declared_suites"][0]["provenance"] == "declared"


def test_plan_digest_is_deterministic_and_binds_exact_revision():
    inv = inventory(suite())
    first = MODULE.build_plan(inv, head_sha=HEAD, base_sha=BASE)
    second = MODULE.build_plan(inv, head_sha="head-1", base_sha="base-1")
    assert first["plan_digest"] == second["plan_digest"]
    assert first["head_sha"] == "head-1"
    assert first["execution"] == "none"


def test_unknown_and_inferred_suite_ids_are_not_authoritative():
    report = MODULE.build_plan(inventory(suite()), head_sha=HEAD, requested_ids=["candidate:tests/test_x.py"])
    assert report["selection"][0]["status"] == "unknown"
    assert report["unknown_requested_ids"] == ["candidate:tests/test_x.py"]


def test_missing_invocation_owner_or_side_effect_contract_blocks_suite():
    item = suite()
    item.pop("invocation")
    item["owner"] = ""
    item["side_effect_class"] = "unknown"
    report = MODULE.build_plan(inventory(item), head_sha="head")
    assert report["selection"][0]["status"] == "blocked"


def test_result_normalization_preserves_non_success_statuses():
    for native, expected in [("skipped", "skipped"), ("flaky", "flaky"),
                             ("cancelled", "cancelled"), ("neutral-new-state", "unknown")]:
        normalized = MODULE.normalize_result(
            {"suite_id": "unit.python", "native_status": native, "head_sha": "head", "plan_digest": PLAN},
            expected_head_sha="head", expected_plan_digest="plan-digest")
        assert normalized["status"] == expected
        assert normalized["execution"] == "not_performed_by_normalizer"


def test_stale_sha_and_plan_digest_are_rejected():
    raw = {"suite_id": "unit.python", "native_status": "passed", "head_sha": "old", "plan_digest": "wrong"}
    for expected_head, expected_plan in [("new", "wrong"), ("old", "new-plan")]:
        try:
            MODULE.normalize_result(raw, expected_head_sha=expected_head, expected_plan_digest=expected_plan)
        except MODULE.ContractError:
            pass
        else:
            raise AssertionError("mismatched immutable evidence must be rejected")


def test_skipped_flaky_partial_and_unknown_never_validate_as_passed():
    for status in ("skipped", "flaky", "partial", "unknown", "stale", "unavailable"):
        result = {"head_sha": "head", "plan_digest": "plan", "suite_id": "unit.python",
                  "status": status, "provenance": "verified", "redaction": "verified"}
        check = MODULE.validate_evidence(result, expected_head_sha="head",
                                         expected_plan_digest="plan", expected_suite_id="unit.python")
        assert check["valid"] is False


def test_positive_evidence_requires_verified_provenance_and_redaction():
    base = {"schema_version": 1, "head_sha": "head", "plan_digest": "plan", "suite_id": "unit.python",
            "status": "passed", "native_status": "success", "runner": {"kind": "pytest", "id": "runner-1"},
            "environment": {"os": "linux", "toolchain": "python3"},
            "target": {"platform": "linux", "architecture": "amd64"},
            "attempt": 1, "started_at": "2026-12-05T10:00:00Z", "ended_at": "2026-12-05T10:00:01Z",
            "provenance": "verified", "redaction": "verified"}
    assert MODULE.validate_evidence(base, expected_head_sha="head",
                                     expected_plan_digest="plan", expected_suite_id="unit.python")["valid"]
    for key in ("provenance", "redaction", "runner", "environment", "target", "started_at", "ended_at"):
        bad = dict(base, **{key: "unknown" if key in ("provenance", "redaction") else {} if key in ("runner", "environment", "target") else ""})
        assert not MODULE.validate_evidence(bad, expected_head_sha="head",
                                            expected_plan_digest="plan", expected_suite_id="unit.python")["valid"]


def test_native_and_normalized_status_conflicts_fail_closed():
    result = {"schema_version": 1, "head_sha": "head", "plan_digest": "plan", "suite_id": "unit.python",
              "status": "passed", "native_status": "skipped", "runner": {"kind": "pytest"},
              "environment": {"os": "linux"}, "target": {"architecture": "amd64"},
              "attempt": 1, "started_at": "2026-12-05T10:00:00Z", "ended_at": "2026-12-05T10:00:01Z",
              "provenance": "verified", "redaction": "verified"}
    check = MODULE.validate_evidence(result, expected_head_sha="head",
                                     expected_plan_digest="plan", expected_suite_id="unit.python")
    assert not check["valid"]
    assert "native and normalized statuses are inconsistent" in check["reasons"]


def test_mutable_branch_names_are_rejected_as_revisions(tmp_path):
    try:
        MODULE.discover(tmp_path, "main")
    except MODULE.ContractError:
        pass
    else:
        raise AssertionError("mutable branch names must not be accepted as source revisions")
    try:
        MODULE.build_plan(inventory(suite()), head_sha="feature")
    except MODULE.ContractError:
        pass
    else:
        raise AssertionError("mutable branch names must not be accepted as plan heads")
    try:
        MODULE.build_plan(inventory(suite()), head_sha=HEAD, base_sha="main")
    except MODULE.ContractError:
        pass
    else:
        raise AssertionError("mutable branch names must not be accepted as plan bases")


def test_evidence_rejects_invalid_or_reversed_timestamps():
    result = {"schema_version": 1, "head_sha": HEAD, "plan_digest": PLAN, "suite_id": "unit.python",
              "status": "passed", "native_status": "success", "runner": {"kind": "pytest"},
              "environment": {"os": "linux"}, "target": {"architecture": "amd64"},
              "attempt": 1, "started_at": "2026-12-05T10:00:02Z", "ended_at": "2026-12-05T10:00:01Z",
              "provenance": "verified", "redaction": "verified"}
    check = MODULE.validate_evidence(result, expected_head_sha=HEAD,
                                     expected_plan_digest=PLAN, expected_suite_id="unit.python")
    assert not check["valid"]
    assert "ended_at precedes started_at" in check["reasons"]


def test_malformed_manifest_and_duplicate_ids_fail_closed(tmp_path):
    (tmp_path / MODULE.MANIFEST).write_text("{not-json", encoding="utf-8")
    try:
        MODULE.discover(tmp_path, "rev")
    except MODULE.ContractError:
        pass
    else:
        raise AssertionError("malformed manifest must fail closed")
    dup = inventory(suite(), suite(path="other"))
    try:
        MODULE.build_plan(dup, head_sha="head")
    except MODULE.ContractError:
        pass
    else:
        raise AssertionError("duplicate suite IDs must fail closed")
