import importlib.util
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "context_continuity", ROOT / "scripts" / "context-continuity.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def valid_bundle():
    return {
        "schema_version": "1.0",
        "context_id": "ctx-demo-001",
        "task_id": "task-demo-001",
        "scope": "repository:owner/repo",
        "owner": "operator",
        "created_at": "2026-12-03T12:00:00Z",
        "goal": "Preserve implementation state across agent handoff.",
        "constraints": ["Do not merge without separate approval."],
        "approvals": [{"decision": "not_approved", "scope": "merge"}],
        "decisions": [{"decision": "Use offline-first bundle", "rationale": "No provider dependency."}],
        "unresolved": [{"question": "Which remote store adapter is approved?", "status": "open"}],
        "records": [
            {"id": "critical-1", "kind": "approval", "text": "Merge remains unapproved.",
             "state": "blocked", "priority": 100, "critical": True,
             "source_refs": ["https://github.com/owner/repo/pull/1"],
             "provenance": {"class": "user_instruction"}},
            {"id": "detail-1", "kind": "implementation", "text": "x" * 400,
             "state": "implemented", "priority": 10, "critical": False,
             "source_refs": [], "provenance": {"class": "tool_observation"}},
            {"id": "detail-2", "kind": "note", "text": "y" * 400,
             "state": "unknown", "priority": 5, "critical": False,
             "source_refs": [], "provenance": {"class": "model_summary"}},
        ],
    }


def test_validates_bundle_and_digest():
    bundle = valid_bundle()
    bundle["content_digest"] = MODULE.digest_bundle(bundle)
    assert MODULE.validate_bundle(bundle) is bundle


def test_rejects_unknown_work_state():
    bundle = valid_bundle()
    bundle["records"][0]["state"] = "done-ish"
    try:
        MODULE.validate_bundle(bundle)
    except ValueError as exc:
        assert "state is unsupported" in str(exc)
    else:
        raise AssertionError("unsupported state accepted")


def test_rejects_duplicate_record_ids():
    bundle = valid_bundle()
    bundle["records"][1]["id"] = bundle["records"][0]["id"]
    try:
        MODULE.validate_bundle(bundle)
    except ValueError as exc:
        assert "unique" in str(exc)
    else:
        raise AssertionError("duplicate record ID accepted")


def test_rejects_credentials_in_sensitive_fields():
    bundle = valid_bundle()
    bundle["extensions"] = {"github_token": "ghp_" + "A" * 36}
    try:
        MODULE.validate_bundle(bundle)
    except ValueError as exc:
        assert "sensitive field" in str(exc)
    else:
        raise AssertionError("credential-bearing field accepted")


def test_rejects_credential_patterns_in_text():
    bundle = valid_bundle()
    bundle["records"][1]["text"] = "Authorization: Bearer " + "A" * 24
    try:
        MODULE.validate_bundle(bundle)
    except ValueError as exc:
        assert "credential-like" in str(exc)
    else:
        raise AssertionError("credential-like text accepted")


def test_rejects_digest_tampering():
    bundle = valid_bundle()
    bundle["content_digest"] = MODULE.digest_bundle(bundle)
    bundle["goal"] = "tampered"
    try:
        MODULE.validate_bundle(bundle)
    except ValueError as exc:
        assert "content_digest" in str(exc)
    else:
        raise AssertionError("tampered digest accepted")


def test_compaction_preserves_critical_and_records_omissions():
    bundle = valid_bundle()
    compacted = MODULE.compact_bundle(bundle, 1500)
    assert any(item["id"] == "critical-1" for item in compacted["records"])
    assert compacted["compaction"]["lossy"] is True
    assert compacted["compaction"]["omitted_record_ids"]
    assert MODULE.validate_bundle(compacted)


def test_compaction_refuses_to_drop_critical_context():
    bundle = valid_bundle()
    bundle["goal"] = "g" * 1200
    try:
        MODULE.compact_bundle(bundle, 256)
    except ValueError as exc:
        assert "critical context exceeds" in str(exc)
    else:
        raise AssertionError("critical context was silently discarded")


def test_import_export_round_trip_is_canonical(tmp_path):
    bundle = valid_bundle()
    bundle["content_digest"] = MODULE.digest_bundle(bundle)
    path = tmp_path / "bundle.json"
    path.write_bytes(MODULE.canonical_bytes(bundle))
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert MODULE.canonical_bytes(MODULE.validate_bundle(loaded)) == path.read_bytes()


def test_compaction_is_deterministic_for_same_input_and_budget():
    bundle = valid_bundle()
    first = MODULE.compact_bundle(bundle, 1500)
    second = MODULE.compact_bundle(bundle, 1500)
    assert MODULE.canonical_bytes(first) == MODULE.canonical_bytes(second)
