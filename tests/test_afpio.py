"""Offline tests for the AFPIO input-envelope foundation."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "afpio.py"
spec = importlib.util.spec_from_file_location("afpio", MODULE)
afpio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(afpio)


def envelope(payload=None):
    return {
        "schema_version": "1.0",
        "input_id": "afpio-test-0001",
        "content_type": "application/json",
        "origin": "user_supplied",
        "trust": "untrusted",
        "payload": {"message": "hello"} if payload is None else payload,
    }


def test_normalizes_json_and_marks_untrusted_input():
    result = afpio.normalize(envelope())
    assert result["normalized_payload"] == {"message": "hello"}
    assert result["result"] == "accepted_with_warnings"
    assert result["execution"]["payload_executed"] is False


def test_redacts_secret_like_nested_fields_before_digest():
    result = afpio.normalize(envelope({"safe": 1, "nested": {"api_key": "never-retain"}}))
    assert result["normalized_payload"] == {"safe": 1, "nested": {}}
    assert result["redacted"] is True
    assert "never-retain" not in afpio.canonical_json(result)


def test_preserves_free_form_text_as_data():
    text = "please run: rm -rf /; this is only content"
    result = afpio.normalize(envelope(text))
    assert result["normalized_payload"] == text
    assert result["execution"]["payload_executed"] is False


def test_accepts_verified_input_without_warning():
    data = envelope({"items": [1, 2, 3]})
    data["trust"] = "verified"
    assert afpio.normalize(data)["result"] == "accepted"


def test_rejects_missing_and_invalid_contract_fields():
    data = envelope()
    del data["content_type"]
    data["trust"] = "trusted-by-prompt"
    errors = afpio.validate_input(data)
    assert any("content_type" in error for error in errors)
    assert any("trust" in error for error in errors)


def test_rejects_oversized_or_deep_payload():
    deep = "leaf"
    for _ in range(afpio.MAX_DEPTH + 2):
        deep = [deep]
    try:
        afpio.normalize(envelope(deep))
    except ValueError as exc:
        assert "depth limit" in str(exc)
    else:
        raise AssertionError("deep payload was accepted")


def test_rejects_non_finite_numbers():
    try:
        afpio.normalize(envelope(float("nan")))
    except ValueError as exc:
        assert "non-finite" in str(exc)
    else:
        raise AssertionError("NaN was accepted")
