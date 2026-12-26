import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "agnostic_proposal_engine.py"
SPEC = importlib.util.spec_from_file_location("agnostic_proposal_engine", MODULE_PATH)
engine = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(engine)


def valid_proposal():
    return {
        "schema_version": 1,
        "proposal_id": "fsa-proposal-001",
        "created_at": "2026-12-21T12:00:00Z",
        "source": {"kind": "github_issue", "id": "repo#123"},
        "category": "engine",
        "title": "Add a provider-neutral proposal engine",
        "summary": "Normalize proposals and prepare review plans without executing them.",
        "status": "submitted",
        "requested_outcomes": ["Validate proposals", "Prepare review plans"],
        "authorization": {"evaluated": False, "granted": False, "grant_reference": None},
        "execution": {"enabled": False, "dispatch_requested": False},
    }


def test_valid_proposal_is_accepted_as_data_only():
    assert engine.validate_proposal(valid_proposal())["proposal_id"] == "fsa-proposal-001"


def test_authorization_cannot_be_smuggled_in():
    doc = valid_proposal()
    doc["authorization"]["granted"] = True
    try:
        engine.validate_proposal(doc)
    except engine.ProposalError as exc:
        assert "authorization" in str(exc)
    else:
        raise AssertionError("privileged authorization was accepted")


def test_execution_and_dispatch_must_remain_disabled():
    doc = valid_proposal()
    doc["execution"] = {"enabled": True, "dispatch_requested": True}
    try:
        engine.validate_proposal(doc)
    except engine.ProposalError as exc:
        assert "execution" in str(exc)
    else:
        raise AssertionError("execution request was accepted")


def test_unknown_fields_are_rejected():
    doc = valid_proposal()
    doc["provider_token"] = "not-allowed"
    try:
        engine.validate_proposal(doc)
    except engine.ProposalError as exc:
        assert "unknown" in str(exc)
    else:
        raise AssertionError("unknown field was accepted")


def test_timezone_is_required():
    doc = valid_proposal()
    doc["created_at"] = "2026-12-21T12:00:00"
    try:
        engine.validate_proposal(doc)
    except engine.ProposalError as exc:
        assert "timezone" in str(exc)
    else:
        raise AssertionError("naive timestamp was accepted")


def test_evidence_defaults_to_untrusted_or_unverified():
    doc = valid_proposal()
    doc["evidence"] = [{"kind": "url", "reference": "https://example.invalid/evidence", "trust": "untrusted"}]
    assert engine.validate_proposal(doc)["evidence"][0]["trust"] == "untrusted"


def test_transition_plan_never_changes_state_or_grants_authority():
    plan = engine.plan_transition("needs_review", "accepted")
    assert plan["transition_allowed_by_contract"] is True
    assert plan["requires_human_review"] is True
    assert plan["state_changed"] is False
    assert plan["authorization_granted"] is False
    assert plan["execution_enabled"] is False


def test_invalid_transition_is_reported_not_enacted():
    plan = engine.plan_transition("rejected", "accepted")
    assert plan["transition_allowed_by_contract"] is False
    assert plan["state_changed"] is False
