import importlib.util
from pathlib import Path
import pytest

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "push_trigger_lifecycle.py"
SPEC = importlib.util.spec_from_file_location("push_trigger_lifecycle", MODULE)
ENGINE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(ENGINE)

SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_ZERO = "0" * 40
DIGEST = "c" * 64


def payload(ref="refs/heads/main", before=SHA_A, after=SHA_B, paths=None):
    return {
        "repository": "Owner/Repo",
        "ref": ref,
        "before_sha": before,
        "after_sha": after,
        "actor": "contributor",
        "occurred_at": "2026-12-14T12:00:00Z",
        "changed_paths": paths,
        "provenance": {
            "source": "provider_delivery_snapshot",
            "source_revision": "snapshot-rev-1",
            "evidence_digest": DIGEST,
        },
    }


def test_push_event_normalization_is_deterministic_and_read_only():
    a = ENGINE.normalize_push_event("github", "delivery-1", payload(paths=["src/z.py", "src/a.py"]))
    b = ENGINE.normalize_push_event("github", "delivery-1", payload(paths=["src/a.py", "src/z.py"]))
    assert a == b
    assert a["ref_kind"] == "branch" and a["change_kind"] == "updated"
    assert a["changed_paths"] == ["src/a.py", "src/z.py"]
    assert a["execution_authorized"] is False
    assert a["ref_write_performed"] is False
    assert a["event_emitted"] is False and a["dispatch_performed"] is False


def test_tag_creation_and_branch_deletion_are_distinguished():
    created = ENGINE.normalize_push_event("gitlab", "d-create", payload("refs/tags/v1", SHA_ZERO, SHA_B))
    deleted = ENGINE.normalize_push_event("gitea", "d-delete", payload("refs/heads/old", SHA_A, SHA_ZERO))
    assert created["ref_kind"] == "tag" and created["change_kind"] == "created"
    assert deleted["ref_kind"] == "branch" and deleted["change_kind"] == "deleted"


def test_duplicate_delivery_is_deferred_only_within_supplied_batch():
    event = ENGINE.normalize_push_event("github", "delivery-2", payload())
    result = ENGINE.classify_push_batch([event, event])
    assert result[0]["deduplication"] == "first_in_batch"
    assert result[1]["deduplication"] == "duplicate_in_batch"
    assert result[1]["handling"] == "defer"
    assert all(item["ordering"] == "unverified" for item in result)


def test_event_projects_to_existing_workflow_trigger_evaluator_shape():
    event = ENGINE.normalize_push_event("github", "delivery-3", payload(paths=["src/main.py"]))
    projected = ENGINE.as_trigger_event(event)
    assert projected["event_type"] == "push"
    assert projected["branch"] == "main" and projected["tag"] == ""
    assert projected["paths"] == ["src/main.py"]


def test_tag_projection_is_not_misreported_as_branch():
    event = ENGINE.normalize_push_event("github", "delivery-4", payload("refs/tags/v2"))
    projected = ENGINE.as_trigger_event(event)
    assert projected["tag"] == "v2" and projected["branch"] == ""


def test_missing_path_evidence_remains_unavailable():
    event = ENGINE.normalize_push_event("forgejo", "delivery-5", payload())
    assert event["changed_paths"] is None
    assert event["path_evidence"] == "unavailable"
    assert ENGINE.as_trigger_event(event)["paths"] is None


@pytest.mark.parametrize("provider,delivery,body,fragment", [
    ("unknown", "d", payload(), "unsupported provider"),
    ("github", " ", payload(), "delivery_id"),
    ("github", "d", {}, "repository"),
    ("github", "d", payload(ref="main"), "fully qualified"),
    ("github", "d", payload(before="bad"), "full 40- or 64"),
    ("github", "d", {**payload(), "occurred_at": "yesterday"}, "ISO-8601"),
    ("github", "d", {**payload(), "provenance": {}}, "provenance.source"),
    ("github", "d", {**payload(), "changed_paths": ["src/a", "src/a"]}, "duplicates"),
])
def test_malformed_or_incomplete_push_evidence_fails_closed(provider, delivery, body, fragment):
    with pytest.raises(ENGINE.PushTriggerError, match=fragment):
        ENGINE.normalize_push_event(provider, delivery, body)



@pytest.mark.parametrize("ref", [
    "refs/heads/../escape",
    "refs/heads/bad name",
    "refs/tags/release.lock",
    "refs/heads/",
])
def test_malformed_git_refs_fail_closed(ref):
    with pytest.raises(ENGINE.PushTriggerError, match="valid Git"):
        ENGINE.normalize_push_event("github", "bad-ref", payload(ref=ref))


def test_before_and_after_object_ids_must_use_same_hash_length():
    body = payload(before=SHA_A, after="b" * 64)
    with pytest.raises(ENGINE.PushTriggerError, match="same hash length"):
        ENGINE.normalize_push_event("github", "mixed-object-format", body)


def test_provenance_digest_must_be_sha256():
    body = payload()
    body["provenance"]["evidence_digest"] = "c" * 40
    with pytest.raises(ENGINE.PushTriggerError, match="SHA-256"):
        ENGINE.normalize_push_event("github", "weak-digest", body)


def test_scope_and_delivery_identity_change_event_identity():
    a = ENGINE.normalize_push_event("github", "delivery-a", payload())
    b = ENGINE.normalize_push_event("github", "delivery-b", payload())
    c = ENGINE.normalize_push_event("github", "delivery-a", {**payload(), "repository": "Owner/Other"})
    assert len({a["event_id"], b["event_id"], c["event_id"]}) == 3


def test_initiation_plan_is_deterministic_and_non_executing():
    request = {
        "provider": "github", "repository": "Owner/Repo",
        "operation": "git_ref_update", "ref": "refs/heads/main",
        "expected_before_sha": SHA_A, "proposed_after_sha": SHA_B,
        "reason": "explicitly requested offline plan",
    }
    first = ENGINE.build_initiation_plan(request)
    assert first == ENGINE.build_initiation_plan(request)
    assert first["mode"] == "offline_dry_run"
    assert first["authorization_state"] == "not_requested"
    assert first["execution_authorized"] is False
    assert first["ref_write_performed"] is False
    assert first["event_emitted"] is False
    assert first["dispatch_performed"] is False
    assert first["provider_write_performed"] is False
    assert first["next_owner"].startswith("#987")


def test_workflow_dispatch_plan_delegates_without_dispatching():
    request = {
        "provider": "gitlab", "repository": "Owner/Repo",
        "operation": "workflow_dispatch", "ref": "refs/heads/main",
        "expected_before_sha": SHA_A, "proposed_after_sha": SHA_B,
        "workflow_id": "pipeline.yml", "inputs_digest": DIGEST,
        "reason": "plan only",
    }
    plan = ENGINE.build_initiation_plan(request)
    assert plan["workflow_id"] == "pipeline.yml"
    assert plan["next_owner"].startswith("#1136")
    assert plan["dispatch_performed"] is False


@pytest.mark.parametrize("plan_request,fragment", [
    ({"provider": "github"}, "repository"),
    ({"provider": "github", "repository": "r", "operation": "other"}, "operation must"),
    ({"provider": "github", "repository": "r", "operation": "git_ref_update", "ref": "main"}, "fully qualified"),
    ({"provider": "github", "repository": "r", "operation": "git_ref_update", "ref": "refs/heads/main", "expected_before_sha": SHA_A, "proposed_after_sha": SHA_A, "reason": "x"}, "must differ"),
    ({"provider": "github", "repository": "r", "operation": "workflow_dispatch", "ref": "refs/heads/main", "expected_before_sha": SHA_A, "proposed_after_sha": SHA_B, "reason": "x"}, "workflow_id"),
])
def test_invalid_initiation_plans_fail_closed(plan_request, fragment):
    with pytest.raises(ENGINE.PushTriggerError, match=fragment):
        ENGINE.build_initiation_plan(plan_request)



def test_batch_rejects_non_sha256_event_identity():
    event = ENGINE.normalize_push_event("github", "delivery-bad-id", payload())
    event["event_id"] = "a" * 40
    with pytest.raises(ENGINE.PushTriggerError, match="event.event_id must be a SHA-256"):
        ENGINE.classify_push_batch([event])


def test_initiation_plan_requires_sha256_input_digest():
    request = {
        "provider": "github", "repository": "Owner/Repo",
        "operation": "workflow_dispatch", "ref": "refs/heads/main",
        "expected_before_sha": SHA_A, "proposed_after_sha": SHA_B,
        "workflow_id": "pipeline.yml", "inputs_digest": "d" * 40,
        "reason": "plan only",
    }
    with pytest.raises(ENGINE.PushTriggerError, match="inputs_digest must be a SHA-256"):
        ENGINE.build_initiation_plan(request)


def test_batch_and_plan_never_claim_authorization_or_provider_effects():
    event = ENGINE.normalize_push_event("github", "delivery-final", payload())
    classified = ENGINE.classify_push_batch([event])
    assert classified[0]["execution_authorized"] is False
    assert classified[0]["provider_write_performed"] is False
    plan = ENGINE.build_initiation_plan({
        "provider": "github", "repository": "Owner/Repo", "operation": "native_push_delivery",
        "ref": "refs/heads/main", "expected_before_sha": SHA_A,
        "proposed_after_sha": SHA_B, "reason": "event-delivery plan only",
    })
    assert plan["event_emitted"] is False
    assert plan["provider_write_performed"] is False
