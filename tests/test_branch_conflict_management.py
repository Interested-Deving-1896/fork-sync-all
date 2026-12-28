from __future__ import annotations
import importlib.util
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("branch_conflict_management", ROOT / "scripts" / "branch_conflict_management.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

def evidence(*conflicts, **overrides):
    value = {"schema_version": 1, "provider": "github", "repository": "owner/repo",
        "base_ref": "refs/heads/main", "head_ref": "refs/heads/feature",
        "base_sha": "a"*40, "head_sha": "b"*40, "merge_base_sha": "c"*40,
        "operation": "merge", "complete": True, "conflicts": list(conflicts)}
    value.update(overrides)
    return value

def test_complete_empty_inventory_reports_no_conflicts():
    result = MODULE.build_plan(evidence())
    assert result["status"] == "no_conflicts" and result["conflict_count"] == 0
    assert result["read_only"] is True and result["execution"] == "none"

def test_text_conflict_is_candidate_not_auto_resolved():
    result = MODULE.build_plan(evidence({"path":"src/app.py","kind":"content","stages":["ours","theirs"]}))
    item = result["conflicts"][0]
    assert result["status"] == "review_required"
    assert item["disposition"] == "manual_resolution_candidate"
    assert result["resolution_applied"] is False and result["branch_update"] is False

def test_special_conflicts_require_manual_review():
    for kind in ("binary","submodule","directory_file","rename_rename","rename_delete","unknown"):
        result = MODULE.build_plan(evidence({"path":"asset.bin","kind":kind,"stages":["ours","theirs"]}))
        assert result["conflicts"][0]["disposition"] == "manual_review"

def test_incomplete_inventory_never_produces_safe_resolution():
    result = MODULE.build_plan(evidence({"path":"x","kind":"content","stages":["ours","theirs"]}, complete=False))
    assert result["status"] == "incomplete"
    assert result["execution"] == "none"

def test_missing_side_evidence_requires_manual_review():
    result = MODULE.build_plan(evidence({"path":"x","kind":"content","stages":["ours"]}))
    assert result["conflicts"][0]["disposition"] == "manual_review"

def test_paths_are_sorted_and_duplicate_paths_rejected():
    result = MODULE.build_plan(evidence(
        {"path":"z.txt","kind":"content","stages":["ours","theirs"]},
        {"path":"a.txt","kind":"add_add","stages":["ours","theirs"]}))
    assert [x["path"] for x in result["conflicts"]] == ["a.txt","z.txt"]
    try:
        MODULE.build_plan(evidence({"path":"x","kind":"content","stages":["ours","theirs"]},
                                   {"path":"x","kind":"content","stages":["ours","theirs"]}))
    except MODULE.ConflictError:
        pass
    else:
        raise AssertionError("duplicate conflict paths must fail closed")

def test_unsafe_paths_and_invalid_sha_are_rejected():
    for bad in ("../escape","/absolute","a\\..\\b","bad\nname"):
        try:
            MODULE.build_plan(evidence({"path":bad,"kind":"content","stages":["ours","theirs"]}))
        except MODULE.ConflictError:
            pass
        else:
            raise AssertionError(f"unsafe path accepted: {bad!r}")
    try:
        MODULE.build_plan(evidence(base_sha="not-a-sha"))
    except MODULE.ConflictError:
        pass
    else:
        raise AssertionError("invalid SHA must fail closed")

def test_unknown_provider_operation_and_stage_values_are_rejected():
    for bad in (evidence(provider="other"), evidence(operation="force"), evidence(
        {"path":"x","kind":"content","stages":["ours","remote"]})):
        try:
            MODULE.build_plan(bad)
        except MODULE.ConflictError:
            pass
        else:
            raise AssertionError("invalid evidence must fail closed")

def test_report_is_deterministic_and_never_enables_writes():
    source = evidence({"path":"file","kind":"modify_delete","stages":["ours","theirs"]})
    first = MODULE.build_plan(source)
    second = MODULE.build_plan(source)
    assert first == second
    assert first["force_push"] is False and first["merge"] is False and first["rebase"] is False

def test_unhashable_json_values_fail_closed_without_type_error():
    malformed = (
        evidence(operation=[]),
        evidence({"path":"x","kind":[],"stages":["ours","theirs"]}),
        evidence({"path":"x","kind":"content","stages":[["ours"],"theirs"]}),
    )
    for value in malformed:
        try:
            MODULE.build_plan(value)
        except MODULE.ConflictError:
            pass
        else:
            raise AssertionError("unhashable malformed evidence must be rejected")
