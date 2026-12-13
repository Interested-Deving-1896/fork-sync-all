import importlib.util
from pathlib import Path
import pytest
MODULE=Path(__file__).resolve().parents[1]/"scripts"/"pr_event_automation.py"
SPEC=importlib.util.spec_from_file_location("pr_event_automation",MODULE)
ENGINE=importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(ENGINE)

def payload(action="opened",number=12):
    return {"action":action,"repository":{"full_name":"Owner/Repo"},
        "pull_request":{"number":number,"user":{"login":"author"},"base":{"repo":{"full_name":"Owner/Repo"},"ref":"main","sha":"base-sha"},"head":{"repo":{"full_name":"Owner/Repo"},"ref":"feature","sha":"head-sha"}},"sender":{"login":"contributor"},
        "created_at":"2026-12-13T12:00:00Z"}

def test_normalization_is_read_only_and_binds_delivery_identity():
    event=ENGINE.normalize_event("pull_request","delivery-1",payload())
    assert event["repository"]=="Owner/Repo"
    assert event["pull_request_number"]==12
    assert event["classification"]=="recognized" and event["handling"]=="record_only"
    assert event["event_id"]==ENGINE.normalize_event("pull_request","delivery-1",payload())["event_id"]
    assert event["execution_authorized"] is False
    assert event["dispatch_performed"] is False
    assert event["provider_write_performed"] is False

def test_delivery_identity_changes_event_identity():
    a=ENGINE.normalize_event("pull_request","delivery-1",payload())
    b=ENGINE.normalize_event("pull_request","delivery-2",payload())
    assert a["event_id"]!=b["event_id"]

def test_missing_delivery_identity_fails_closed():
    with pytest.raises(ENGINE.EventEnvelopeError,match="delivery_id"):
        ENGINE.normalize_event("pull_request"," ",payload())

@pytest.mark.parametrize("event_type,body",[
    ("pull_request",payload("opened")),
    ("pull_request_review",{"action":"submitted","repository":{"full_name":"Owner/Repo"},
      "pull_request":{"number":12},"review":{"submitted_at":"2026-12-13T12:00:00Z"}})])
def test_supported_event_types_normalize(event_type,body):
    assert ENGINE.normalize_event(event_type,"delivery-3",body)["handling"]=="record_only"

def test_unsupported_action_is_deferred_not_executed():
    event=ENGINE.normalize_event("pull_request","delivery-4",payload("mystery"))
    assert event["classification"]=="unsupported_action"
    assert event["handling"]=="defer" and event["execution_authorized"] is False

def test_batch_deduplication_is_explicitly_batch_local():
    event=ENGINE.normalize_event("pull_request","delivery-5",payload())
    batch=ENGINE.classify_batch([event,event])
    assert batch[0]["deduplication"]=="first_in_batch"
    assert batch[1]["deduplication"]=="duplicate_in_batch"
    assert batch[1]["handling"]=="defer"
    assert batch[0]["ordering"]=="unverified"

def test_batch_preserves_order_and_never_grants_execution():
    a=ENGINE.normalize_event("pull_request","delivery-6",payload())
    b=ENGINE.normalize_event("pull_request","delivery-7",payload("closed"))
    batch=ENGINE.classify_batch([a,b])
    assert [x["delivery_id"] for x in batch]==["delivery-6","delivery-7"]
    assert all(x["execution_authorized"] is False for x in batch)
    assert all(x["dispatch_performed"] is False for x in batch)
    assert all(x["provider_write_performed"] is False for x in batch)

@pytest.mark.parametrize("event_type,delivery,body,fragment",[
    ("push","d1",payload(),"unsupported event type"),
    ("pull_request","",payload(),"delivery_id"),
    ("pull_request","d1",{},"repository"),
    ("pull_request","d1",{**payload(),"pull_request":{"number":0}},"positive integer"),
    ("pull_request","d1",{**payload(),"pull_request":{"number":True}},"positive integer")])
def test_invalid_envelopes_fail_closed(event_type,delivery,body,fragment):
    with pytest.raises(ENGINE.EventEnvelopeError,match=fragment):
        ENGINE.normalize_event(event_type,delivery,body)

def test_summary_is_read_only_and_deterministic():
    event=ENGINE.normalize_event("pull_request","delivery-8",payload())
    result=ENGINE.summarize(ENGINE.classify_batch([event]))
    assert result["mode"]=="offline_read_only" and result["event_count"]==1
    assert result["execution_authorized"] is False
    assert result["dispatch_performed"] is False
    assert result["provider_write_performed"] is False


def test_normalization_preserves_exact_base_and_head_revisions():
    event=ENGINE.normalize_event("pull_request","delivery-revisions",payload())
    assert event["base_repository"]=="Owner/Repo" and event["base_ref"]=="main" and event["base_sha"]=="base-sha"
    assert event["head_repository"]=="Owner/Repo" and event["head_ref"]=="feature" and event["head_sha"]=="head-sha"
    assert event["pull_request_author"]=="author" and event["revision_binding"]=="complete"

def test_missing_revision_binding_is_deferred():
    body=payload(); body["pull_request"].pop("head")
    event=ENGINE.normalize_event("pull_request","delivery-missing-head",body)
    assert event["revision_binding"]=="incomplete" and event["handling"]=="defer"
    assert event["head_sha"] is None and event["execution_authorized"] is False
