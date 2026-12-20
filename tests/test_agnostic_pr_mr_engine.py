from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("agnostic_pr_mr_engine", ROOT / "scripts" / "agnostic_pr_mr_engine.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

SHA_A = "a" * 40
SHA_B = "b" * 40
DIGEST = "c" * 64


def workspace(**overrides):
    value = {
        "schema_version": 1,
        "provider": "github",
        "repository": "owner/repo",
        "base_ref": "main",
        "operation_branch": "fsa/op-123",
        "source_sha": SHA_A,
        "head_sha": SHA_B,
        "operation_id": "op-123",
        "state": "planning",
        "branch_verified": True,
        "base_read_only": True,
        "review_object": {"provider": "github", "id": 42, "branch": "fsa/op-123"},
    }
    value.update(overrides)
    return value


def product(**overrides):
    value = {
        "path": "plans/operation.json",
        "target_ref": "fsa/op-123",
        "operation_id": "op-123",
        "source_sha": SHA_A,
        "head_sha": SHA_B,
        "sha256": DIGEST,
        "kind": "plan",
        "durable": True,
    }
    value.update(overrides)
    return value


def test_valid_work_products_are_bound_to_operation_branch():
    item = MODULE.validate_work_product(workspace(), product())
    assert item["target_ref"] == "fsa/op-123"


def test_base_branch_cannot_be_operation_branch():
    try:
        MODULE.validate_workspace(workspace(operation_branch="main"))
    except MODULE.ContractError as exc:
        assert "differ from base_ref" in str(exc)
    else:
        raise AssertionError("base branch must never be the operation branch")


def test_missing_or_false_base_read_only_fails_closed():
    for flag in (None, False):
        try:
            MODULE.validate_workspace(workspace(base_read_only=flag))
        except MODULE.ContractError:
            pass
        else:
            raise AssertionError("base branch must be explicitly read-only")


def test_unverified_branch_cannot_enter_planning():
    try:
        MODULE.validate_workspace(workspace(branch_verified=False))
    except MODULE.ContractError as exc:
        assert "positively verified" in str(exc)
    else:
        raise AssertionError("unverified branch must be rejected")


def test_work_product_target_must_be_operation_branch():
    try:
        MODULE.validate_work_product(workspace(), product(target_ref="main"))
    except MODULE.ContractError as exc:
        assert "target_ref" in str(exc)
    else:
        raise AssertionError("base branch work product must be rejected")


def test_work_product_identity_and_sha_mismatches_are_rejected():
    for change in (
        {"operation_id": "op-other"},
        {"source_sha": SHA_B},
        {"head_sha": SHA_A},
        {"sha256": "not-a-digest"},
        {"durable": False},
    ):
        try:
            MODULE.validate_work_product(workspace(), product(**change))
        except MODULE.ContractError:
            pass
        else:
            raise AssertionError(f"invalid work product accepted: {change}")


def test_path_traversal_and_duplicate_paths_are_rejected():
    for path in ("../outside", "/absolute/path", "docs/../../outside"):
        try:
            MODULE.validate_work_product(workspace(), product(path=path))
        except MODULE.ContractError:
            pass
        else:
            raise AssertionError(f"unsafe path accepted: {path}")
    try:
        MODULE.build_plan(workspace(), [product(), product()])
    except MODULE.ContractError as exc:
        assert "duplicate" in str(exc)
    else:
        raise AssertionError("duplicate work-product path must be rejected")


def test_plan_is_deterministic_and_has_no_side_effects():
    first = MODULE.build_plan(workspace(), [product()])
    second = MODULE.build_plan(workspace(), [product()])
    assert first == second
    assert first["side_effects"] == "none"
    assert first["network_access"] is False
    assert first["credential_access"] is False
    assert first["provider_mutations"] is False
    assert first["base_branch_writable"] is False
    assert first["execution"] == "offline_plan_only"


def test_forbidden_provider_operations_block_the_plan():
    plan = MODULE.build_plan(workspace(), [product()], ["plan", "merge", "dispatch"])
    assert plan["status"] == "blocked"
    assert plan["forbidden_operations_requested"] == ["dispatch", "merge"]


def test_branch_preparation_requires_external_authorization_reference():
    requested = workspace(state="requested", branch_verified=False)
    try:
        MODULE.validate_transition(requested, "branch_prepared")
    except MODULE.ContractError as exc:
        assert "authorization reference" in str(exc)
    else:
        raise AssertionError("branch preparation without authority evidence must fail")
    assert MODULE.validate_transition(requested, "branch_prepared", authorization_ref="1011:decision:abc")["execution"] == "not_performed"


def test_invalid_lifecycle_transition_is_rejected():
    try:
        MODULE.validate_transition(workspace(state="planning"), "merged_verified")
    except MODULE.ContractError:
        pass
    else:
        raise AssertionError("planning must not transition directly to merged_verified")


def test_merge_verification_is_evidence_only_and_not_execution():
    item = MODULE.validate_transition(workspace(state="reviewable"), "merged_verified", verification_ref="1248:evidence:xyz")
    assert item["execution"] == "not_performed"


def test_direct_write_to_base_and_provider_mutations_are_rejected():
    try:
        MODULE.assert_operation_branch(workspace(), "main", "write_file")
    except MODULE.ContractError as exc:
        assert "operation_branch" in str(exc)
    else:
        raise AssertionError("base branch write must be rejected")
    for operation in ("merge", "dispatch", "publish", "mirror_write", "force_push"):
        try:
            MODULE.assert_operation_branch(workspace(), "fsa/op-123", operation)
        except MODULE.ContractError:
            pass
        else:
            raise AssertionError(f"forbidden operation accepted: {operation}")


def test_provider_and_review_object_must_match():
    try:
        MODULE.validate_workspace(workspace(provider="gitlab"))
    except MODULE.ContractError as exc:
        assert "provider" in str(exc)
    else:
        raise AssertionError("cross-provider review identity mismatch must fail")


def test_markdown_report_states_boundary():
    report = MODULE.build_plan(workspace(), [product()])
    rendered = MODULE.render_markdown(report)
    assert "read-only" in rendered
    assert "not authorization" in rendered
    assert "operation branch" in rendered


def test_planning_requires_a_verified_prepared_operation_branch():
    for state, verified in (("requested", False), ("blocked", False)):
        try:
            MODULE.build_plan(workspace(state=state, branch_verified=verified), [product()])
        except MODULE.ContractError as exc:
            assert "operation branch" in str(exc)
        else:
            raise AssertionError("unprepared operation must not enter planning")


def test_unknown_or_provider_mutation_operations_are_blocked():
    for operation in ("create_branch", "create_pr", "create_mr", "merge", "dispatch", "unknown"):
        plan = MODULE.build_plan(workspace(), [product()], ["plan", operation])
        assert plan["status"] == "blocked"
        assert operation in plan["forbidden_operations_requested"]


def test_only_explicit_branch_contained_write_operations_are_allowed():
    MODULE.assert_operation_branch(workspace(), "fsa/op-123", "write_file")
    for operation in ("create_branch", "create_pr", "create_mr", "update_settings", "unknown"):
        try:
            MODULE.assert_operation_branch(workspace(), "fsa/op-123", operation)
        except MODULE.ContractError:
            pass
        else:
            raise AssertionError(f"non-branch operation accepted: {operation}")
