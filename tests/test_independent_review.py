import importlib.util
import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("independent_review", ROOT / "scripts" / "independent_review.py")
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

def request():
    return {
        "schema_version": 1,
        "change": {
            "repository": "https://github.com/example/repo",
            "number": 42,
            "base_sha": "a" * 40,
            "head_sha": "b" * 40,
            "changed_files": ["README.md", "src/main.py"],
            "author_id": "author-1",
            "contributor_ids": ["author-1", "contributor-2"],
        },
        "policy": {
            "version": "policy-1",
            "required_independent_reviewers": 1,
            "exclude_contributors": True,
            "require_ci_success": True,
            "allow_automation_reviewers": False,
        },
        "reviews": [{
            "reviewer_id": "reviewer-9", "actor_type": "human", "state": "approved",
            "commit_sha": "b" * 40, "submitted_at": "2026-12-20T12:00:00Z", "identity_verified": True,
        }],
        "checks": [{"name": "unit-tests", "conclusion": "success", "head_sha": "b" * 40, "required": True}],
    }

def test_sufficient_independent_review_is_deterministic_and_non_executable():
    data = request()
    first = MODULE.evaluate(data)
    second = MODULE.evaluate(data)
    assert first == second
    assert first["disposition"] == "sufficient"
    assert first["execution_enabled"] is False
    assert first["authorization_granted"] is False
    assert first["side_effects"] == "none"
    assert first["evidence_validation_scope"] == "caller_supplied_claims_only"
    assert first["provider_evidence_verified_by_engine"] is False
    assert len(first["decision_sha256"]) == 64

def test_author_cannot_review_own_change():
    data = request()
    data["reviews"][0]["reviewer_id"] = "author-1"
    result = MODULE.evaluate(data)
    assert result["disposition"] == "insufficient"
    assert result["excluded_reviews"][0]["reason"] == "author_self_review_excluded"

def test_contributor_is_excluded_when_policy_requires_separation():
    data = request()
    data["reviews"][0]["reviewer_id"] = "contributor-2"
    result = MODULE.evaluate(data)
    assert result["disposition"] == "insufficient"
    assert result["excluded_reviews"][0]["reason"] == "contributor_review_excluded"

def test_automation_is_not_a_human_reviewer_by_default():
    data = request()
    data["reviews"][0]["actor_type"] = "agent"
    result = MODULE.evaluate(data)
    assert result["disposition"] == "insufficient"
    assert result["excluded_reviews"][0]["reason"] == "automation_reviewer_not_eligible"

def test_stale_review_does_not_count():
    data = request()
    data["reviews"][0]["commit_sha"] = "c" * 40
    result = MODULE.evaluate(data)
    assert result["disposition"] == "insufficient"
    assert result["excluded_reviews"][0]["reason"] == "stale_head_review_ignored"

def test_dismissed_review_does_not_count():
    data = request()
    data["reviews"][0]["state"] = "dismissed"
    result = MODULE.evaluate(data)
    assert result["disposition"] == "insufficient"
    assert result["excluded_reviews"][0]["reason"] == "dismissed_review_ignored"

def test_unverified_identity_blocks_review_completion():
    data = request()
    data["reviews"][0]["identity_verified"] = False
    result = MODULE.evaluate(data)
    assert result["disposition"] == "blocked"

def test_changes_requested_on_current_head_takes_precedence():
    data = request()
    data["reviews"].append({**data["reviews"][0], "reviewer_id": "reviewer-10", "state": "changes_requested"})
    result = MODULE.evaluate(data)
    assert result["disposition"] == "changes_requested"

def test_required_check_must_match_exact_head_and_succeed():
    data = request()
    data["checks"][0]["head_sha"] = "c" * 40
    result = MODULE.evaluate(data)
    assert result["disposition"] == "insufficient"
    assert result["failed_or_stale_checks"][0]["reason"] == "check_head_mismatch"

def test_missing_required_ci_evidence_is_insufficient():
    data = request()
    data["checks"] = []
    result = MODULE.evaluate(data)
    assert result["disposition"] == "insufficient"
    assert "required_ci_evidence_missing" in result["reason_codes"]

@pytest.mark.parametrize("mutation", [
    lambda d: d.update(extra=True),
    lambda d: d["change"].update(head_sha="not-a-sha"),
    lambda d: d["policy"].update(required_independent_reviewers=True),
    lambda d: d["reviews"][0].update(state="approved-ish"),
])
def test_malformed_or_unknown_inputs_fail_closed(mutation):
    data = request()
    mutation(data)
    with pytest.raises(MODULE.ReviewRequestError):
        MODULE.evaluate(data)

def test_example_fixture_passes_schema_and_evaluator():
    import jsonschema
    schema = json.loads((ROOT / "schemas" / "independent-review-request.schema.json").read_text())
    fixture = json.loads((ROOT / "tests" / "fixtures" / "independent-review-request.example.json").read_text())
    jsonschema.Draft202012Validator.check_schema(schema)
    assert list(jsonschema.Draft202012Validator(schema).iter_errors(fixture)) == []
    assert MODULE.evaluate(fixture)["disposition"] == "sufficient"


def review_intent(actions=None):
    return {
        "intent_version": "1.0.0",
        "review_kinds": ["security", "tests"],
        "review_mode": "combined",
        "review_scope": "pull_request_or_merge_request",
        "expected_outputs": ["findings", "evidence_report"],
        "required_actions": actions or ["comment", "request_independent_review", "merge"],
        "completion_evidence": ["exact-head review record", "fresh required checks"],
    }


def test_legacy_request_without_intent_remains_compatible():
    result = MODULE.evaluate(request())
    assert result["review_intent_status"] == "not_declared"
    assert result["review_intent"] is None
    assert result["required_action_plan"] == []


def test_shared_intent_is_preserved_with_action_boundaries():
    data = request()
    data["review_intent"] = review_intent()
    result = MODULE.evaluate(data)
    assert result["review_intent_status"] == "declared"
    assert result["review_intent"] == data["review_intent"]
    plan = result["required_action_plan"]
    assert [item["action"] for item in plan] == ["comment", "request_independent_review", "merge"]
    assert all(item["performed_by_independent_review_engine"] is False for item in plan)
    assert plan[0]["execution_boundary"] == "separate_operation_bound_1011_authorization_required"
    assert plan[2]["execution_boundary"] == "independent_human_approval_and_separate_1011_authorization_required"


def test_invalid_or_unauthorized_intent_is_rejected():
    data = request()
    data["review_intent"] = review_intent(["merge"])
    data["review_intent"]["authorize_merge"] = True
    with pytest.raises(MODULE.ReviewRequestError, match="review_intent_invalid_shape"):
        MODULE.evaluate(data)


def test_unsupported_action_is_rejected():
    data = request()
    data["review_intent"] = review_intent(["auto_merge"])
    with pytest.raises(MODULE.ReviewRequestError, match="review_intent_invalid_required_actions"):
        MODULE.evaluate(data)


def test_explicit_null_intent_is_not_treated_as_legacy_absence():
    data = request()
    data["review_intent"] = None
    with pytest.raises(MODULE.ReviewRequestError, match="review_intent_invalid_shape"):
        MODULE.evaluate(data)



def test_latest_dismissed_review_revokes_prior_approval():
    data = request()
    data["reviews"].append({**data["reviews"][0], "state": "dismissed", "submitted_at": "2026-12-21T12:00:00Z"})
    result = MODULE.evaluate(data)
    assert result["disposition"] == "insufficient"
    assert result["excluded_reviews"][0]["reason"] == "dismissed_review_ignored"


def test_latest_changes_requested_review_overrides_prior_approval():
    data = request()
    data["reviews"].append({**data["reviews"][0], "state": "changes_requested", "submitted_at": "2026-12-21T12:00:00Z"})
    result = MODULE.evaluate(data)
    assert result["disposition"] == "changes_requested"


def test_automation_reviewer_cannot_be_enabled_by_policy():
    data = request()
    data["policy"]["allow_automation_reviewers"] = True
    with pytest.raises(MODULE.ReviewRequestError, match="allow_automation_reviewers_must_be_false"):
        MODULE.evaluate(data)


def test_contributors_must_always_be_excluded_by_policy():
    data = request()
    data["policy"]["exclude_contributors"] = False
    with pytest.raises(MODULE.ReviewRequestError, match="exclude_contributors_must_be_true"):
        MODULE.evaluate(data)


def test_review_timestamp_must_include_timezone():
    data = request()
    data["reviews"][0]["submitted_at"] = "2026-12-21T12:00:00"
    with pytest.raises(MODULE.ReviewRequestError, match="timezone_aware"):
        MODULE.evaluate(data)


def test_conflicting_reviews_at_same_latest_timestamp_fail_closed_independent_of_order():
    approved = request()["reviews"][0]
    changes_requested = {**approved, "state": "changes_requested"}
    first = request()
    first["reviews"] = [approved, changes_requested]
    second = request()
    second["reviews"] = [changes_requested, approved]

    result_a = MODULE.evaluate(first)
    result_b = MODULE.evaluate(second)
    assert result_a == result_b
    assert result_a["disposition"] == "blocked"
    assert result_a["eligible_reviewers"] == []
    assert result_a["excluded_reviews"] == [{
        "reviewer_id": "reviewer-9",
        "reason": "ambiguous_latest_review_timestamp",
    }]


def test_identical_duplicate_reviews_at_same_timestamp_remain_deterministic():
    data = request()
    data["reviews"].append(dict(data["reviews"][0]))
    result = MODULE.evaluate(data)
    assert result["disposition"] == "sufficient"
    assert len(result["eligible_reviewers"]) == 1
