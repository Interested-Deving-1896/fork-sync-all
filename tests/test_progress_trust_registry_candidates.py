"""Registry contract tests for the three progress/trust candidates."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_progress_and_trust_candidates_are_pending_and_have_typed_contracts():
    data = json.loads((ROOT / "config" / "domain-engine-manifest.json").read_text(encoding="utf-8"))
    entries = {entry["id"]: entry for entry in data["entries"]}
    pairs = {
        "agnostic-next-meaningful-milestone": "agnostic-progress.next-meaningful-milestone",
        "agnostic-objective-completion": "agnostic-progress.objective-completion",
        "agnostic-live-trust-evidence": "agnostic-trust.live-evidence-envelope-validation",
    }
    for engine_id, capability_id in pairs.items():
        engine = entries[engine_id]
        capability = entries[capability_id]
        assert engine["kind"] == "engine"
        assert engine["lifecycle"] == "pending"
        assert engine["safety_class"] == "read_only"
        assert engine["provides"] == [capability_id]
        assert "implementation" not in engine
        assert "workflow_bindings" not in engine
        assert capability["kind"] == "capability"
        assert capability["lifecycle"] == "pending"
        assert capability["safety_class"] == "read_only"
        assert capability["implementation_engines"] == [engine_id]
        assert capability["contract"]["side_effects"] == "none"
        for field in ("inputs", "outputs", "errors"):
            assert capability["contract"][field]
            assert all(isinstance(item, str) and item.strip() for item in capability["contract"][field])


def test_live_trust_candidate_does_not_claim_authentication_or_authorization():
    data = json.loads((ROOT / "config" / "domain-engine-manifest.json").read_text(encoding="utf-8"))
    engine = next(x for x in data["entries"] if x["id"] == "agnostic-live-trust-evidence")
    capability = next(x for x in data["entries"] if x["id"] == "agnostic-trust.live-evidence-envelope-validation")
    combined = " ".join([engine["notes"], capability["notes"]]).lower()
    assert "does not collect live evidence" in combined
    assert "does not authenticate issuers" in combined
    assert "does not grant authorization" in combined
