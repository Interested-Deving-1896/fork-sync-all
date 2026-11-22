import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location(
    "operation_evidence_adapters", ROOT / "scripts" / "operation_evidence_adapters.py"
)
adapters = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(adapters)


def snapshot(adapter_id="github", evidence=None, revision="a" * 40):
    payload = {
        "schema_version": "1.0",
        "adapter_id": adapter_id,
        "source_revision": revision,
        "captured_at": "2026-11-21T12:00:00Z",
        "evidence": evidence if evidence is not None else [{
            "evidence_id": "ev-1",
            "kind": "source_revision" if adapter_id in {"github", "gitlab"} else "provenance",
            "status": "observed",
            "revision": revision,
            "locator": "commit:" + revision,
            "summary": "snapshot assertion",
        }],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["snapshot_digest"] = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return payload


def test_github_adapter_downgrades_unverified_observed_claim():
    result = adapters.adapt_github(snapshot(), "a" * 40)
    assert result[0]["source"] == "github"
    assert result[0]["status"] == "declared"


def test_adapter_preserves_contradiction_and_stales_revision_mismatch():
    contradiction = snapshot(evidence=[{
        "evidence_id": "ev-c", "kind": "source_revision", "status": "contradicted",
        "revision": "a" * 40, "locator": "commit:wrong",
    }])
    assert adapters.adapt_github(contradiction, "a" * 40)[0]["status"] == "contradicted"

    stale = snapshot(evidence=[{
        "evidence_id": "ev-s", "kind": "source_revision", "status": "observed",
        "revision": "b" * 40, "locator": "commit:old",
    }])
    assert adapters.adapt_github(stale, "a" * 40)[0]["status"] == "stale"


def test_all_declared_provider_profiles_have_callable_adapters():
    for adapter_id in adapters.ADAPTERS:
        item = next(iter(adapters.ADAPTERS[adapter_id]["kinds"]))
        payload = snapshot(adapter_id, [{
            "evidence_id": "ev-" + adapter_id, "kind": item,
            "status": "declared", "locator": "fixture:" + adapter_id,
        }])
        assert adapters.adapt_snapshot(adapter_id, payload, "a" * 40)[0]["source"] == adapter_id


def test_digest_tampering_is_rejected():
    payload = snapshot()
    payload["evidence"][0]["summary"] = "tampered"
    with pytest.raises(adapters.AdapterError, match="snapshot_digest"):
        adapters.adapt_github(payload, "a" * 40)


def test_wrong_adapter_and_unknown_evidence_kind_are_rejected():
    with pytest.raises(adapters.AdapterError, match="adapter_id"):
        adapters.adapt_github(snapshot("gitlab"), "a" * 40)
    payload = snapshot(evidence=[{
        "evidence_id": "ev-x", "kind": "arbitrary_claim",
        "status": "declared", "locator": "fixture:x",
    }])
    with pytest.raises(adapters.AdapterError, match="unsupported github evidence kind"):
        adapters.adapt_github(payload, "a" * 40)


def test_duplicate_ids_and_invalid_timestamp_are_rejected():
    duplicate = snapshot(evidence=[
        {"evidence_id": "same", "kind": "source_revision", "locator": "one"},
        {"evidence_id": "same", "kind": "source_revision", "locator": "two"},
    ])
    with pytest.raises(adapters.AdapterError, match="duplicate"):
        adapters.adapt_github(duplicate, "a" * 40)

    invalid_time = snapshot()
    invalid_time["captured_at"] = "not-a-date"
    encoded = json.dumps({k: v for k, v in invalid_time.items() if k != "snapshot_digest"},
                         sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    invalid_time["snapshot_digest"] = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    with pytest.raises(adapters.AdapterError, match="ISO-8601"):
        adapters.adapt_github(invalid_time, "a" * 40)


def test_unsupported_adapter_is_rejected():
    with pytest.raises(adapters.AdapterError, match="unsupported adapter"):
        adapters.adapt_snapshot("random-provider", snapshot(), "a" * 40)
