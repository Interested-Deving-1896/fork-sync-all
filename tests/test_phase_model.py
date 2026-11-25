"""Offline tests for FSA's provider-neutral Phase Model."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("phase_model", ROOT / "scripts" / "phase_model.py")
module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = module
SPEC.loader.exec_module(module)


def contract():
    return json.loads((ROOT / "tests/fixtures/phase-model/valid-phase-contract.json").read_text())


def record():
    return json.loads((ROOT / "tests/fixtures/phase-model/valid-phase-execution-record.json").read_text())


def test_valid_contract_and_record_are_accepted():
    assert module.validate_phase_contract(contract())["phase_id"] == "fsa.self-operation.verify"
    assert module.validate_execution_record(record())["state"] == "completed"


def test_contract_rejects_unknown_fields_and_self_dependency():
    value = contract()
    value["may_dispatch"] = True
    try:
        module.validate_phase_contract(value)
        assert False, "unknown fields must fail closed"
    except module.PhaseModelError:
        pass
    value = contract()
    value["depends_on"] = [value["phase_id"]]
    try:
        module.validate_phase_contract(value)
        assert False, "self-dependency must fail"
    except module.PhaseModelError:
        pass


def test_contract_rejects_bad_retry_and_digest():
    value = contract()
    value["retry_policy"]["max_attempts"] = 0
    try:
        module.validate_phase_contract(value)
        assert False, "invalid retry budget must fail"
    except module.PhaseModelError:
        pass
    value = contract()
    value["operation_plan_digest"] = "not-a-digest"
    try:
        module.validate_phase_contract(value)
        assert False, "bad plan digest must fail"
    except module.PhaseModelError:
        pass


def test_running_requires_entry_conditions_and_external_authorization_reference():
    for kwargs in (
        {"entry_conditions_met": False, "authorization_decision_ref": "decision://1"},
        {"entry_conditions_met": True, "authorization_decision_ref": None},
    ):
        try:
            module.validate_transition(
                "pending", "running", exit_conditions_met=False,
                evidence_complete=False, **kwargs
            )
            assert False, "running must fail without entry conditions and decision reference"
        except module.PhaseModelError:
            pass


def test_authorization_reference_does_not_create_authority():
    result = module.validate_transition(
        "pending", "running", entry_conditions_met=True,
        exit_conditions_met=False, evidence_complete=False,
        authorization_decision_ref="decision://external/deny-or-allow",
    )
    assert result["authorization_decision_ref"].startswith("decision://")


def test_completion_requires_independent_postconditions_and_evidence():
    for exit_met, complete, result_ref in (
        (False, True, "evidence://result"),
        (True, False, "evidence://result"),
        (True, True, None),
    ):
        try:
            module.validate_transition(
                "running", "completed", entry_conditions_met=True,
                exit_conditions_met=exit_met, evidence_complete=complete,
                result_ref=result_ref,
            )
            assert False, "incomplete completion must fail"
        except module.PhaseModelError:
            pass


def test_completed_record_cannot_claim_missing_evidence():
    value = record()
    value["evidence_complete"] = False
    try:
        module.validate_execution_record(value)
        assert False, "incomplete evidence cannot be completed"
    except module.PhaseModelError:
        pass


def test_terminal_states_cannot_be_reopened():
    for state in ("completed", "skipped"):
        try:
            module.validate_transition(
                state, "running", entry_conditions_met=True,
                exit_conditions_met=False, evidence_complete=False,
                authorization_decision_ref="decision://external/approved",
            )
            assert False, "terminal states must not transition"
        except module.PhaseModelError:
            pass


def test_block_skip_and_failure_need_reasons_or_evidence():
    cases = [
        ("pending", "blocked", {"blocked_reason": None}),
        ("pending", "skipped", {"skip_reason": None}),
        ("running", "failed", {"failure_ref": None}),
    ]
    for source, target, extra in cases:
        try:
            module.validate_transition(
                source, target, entry_conditions_met=False,
                exit_conditions_met=False, evidence_complete=False, **extra
            )
            assert False, "transition must require its reason/evidence"
        except module.PhaseModelError:
            pass


def test_failed_retry_requires_budget_and_explicit_review_reference():
    common = dict(
        entry_conditions_met=True, exit_conditions_met=False,
        evidence_complete=False, authorization_decision_ref="decision://external/approved",
        attempt=1, max_attempts=2,
    )
    try:
        module.validate_transition("failed", "running", **common)
        assert False, "retry approval reference is required"
    except module.PhaseModelError:
        pass
    result = module.validate_transition(
        "failed", "running", retry_approval_ref="review://retry/1", **common
    )
    assert result["to_state"] == "running"


def test_invalid_transition_and_duplicate_json_keys_fail():
    try:
        module.validate_transition(
            "completed", "running", entry_conditions_met=True,
            exit_conditions_met=False, evidence_complete=False,
            authorization_decision_ref="decision://external/approved",
        )
        assert False, "completed is terminal"
    except module.PhaseModelError:
        pass
    try:
        module.parse_phase_document('{"kind":"phase-contract","kind":"phase-contract"}')
        assert False, "duplicate JSON keys must fail"
    except module.PhaseModelError:
        pass


def test_unknown_state_and_timezone_less_record_fail():
    value = record()
    value["state"] = "done"
    try:
        module.validate_execution_record(value)
        assert False, "unknown state must fail"
    except module.PhaseModelError:
        pass
    value = record()
    value["updated_at"] = "2026-11-25T12:00:00"
    try:
        module.validate_execution_record(value)
        assert False, "timezone-less timestamp must fail"
    except module.PhaseModelError:
        pass
