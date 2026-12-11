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



def test_builds_deterministic_output_envelope_without_delivery():
    source = afpio.normalize(envelope({"record": 7}))
    first = afpio.build_output(source, "afpio-output-0001", "application/json", {"answer": 42})
    second = afpio.build_output(source, "afpio-output-0001", "application/json", {"answer": 42})
    assert first == second
    assert first["status"] == "generated"
    assert first["input_refs"] == [source["input_id"]]
    assert first["delivery"] == {"attempted": False, "delivered": False, "receipt_ref": None}
    assert first["execution"]["external_delivery"] is False


def test_output_redacts_secret_like_keys_and_hashes_safe_payload():
    source = afpio.normalize(envelope({"record": 7}))
    output = afpio.build_output(source, "afpio-output-0002", "application/json",
                                {"visible": "yes", "nested": {"access_token": "do-not-retain"}})
    assert output["payload"] == {"visible": "yes", "nested": {}}
    assert output["payload_sha256"] == afpio.hashlib.sha256(
        afpio.canonical_json(output["payload"]).encode("utf-8")
    ).hexdigest()


def test_offline_output_cannot_claim_delivery_or_verification():
    source = afpio.normalize(envelope())
    for status in ("verified", "published", "delivered", "consumed"):
        try:
            afpio.build_output(source, "afpio-output-0003", "text/plain", "result", status)
        except ValueError as exc:
            assert "offline output status" in str(exc)
        else:
            raise AssertionError(f"offline builder accepted lifecycle status {status}")


def test_output_rejects_invalid_identity_and_unbounded_payload():
    source = afpio.normalize(envelope())
    try:
        afpio.build_output(source, "bad", "application/json", {})
    except ValueError as exc:
        assert "output_id" in str(exc)
    else:
        raise AssertionError("invalid output identity was accepted")



def test_rejects_unknown_envelope_fields_like_the_schema():
    data = envelope()
    data["unexpected_control"] = "must-not-be-ignored"
    assert any("unsupported envelope fields" in error for error in afpio.validate_input(data))


def test_redacts_secret_like_metadata_and_bounds_it_before_returning():
    data = envelope()
    data["metadata"] = {"label": "safe", "nested": {"password": "never-retain"}}
    result = afpio.normalize(data)
    assert result["metadata"] == {"label": "safe", "nested": {}}
    assert result["metadata_redacted"] is True
    assert result["redacted"] is True
    assert "never-retain" not in afpio.canonical_json(result)



def test_correlation_and_idempotency_bounds_match_json_schema():
    data = envelope()
    data["correlation_id"] = "c" * 201
    data["idempotency_key"] = "i" * 201
    errors = afpio.validate_input(data)
    assert any("correlation_id" in error for error in errors)
    assert any("idempotency_key" in error for error in errors)


def test_accepts_correlation_and_idempotency_at_schema_limit():
    data = envelope()
    data["correlation_id"] = "c" * 200
    data["idempotency_key"] = "i" * 200
    result = afpio.normalize(data)
    assert result["correlation_id"] == data["correlation_id"]
    assert result["idempotency_key"] == data["idempotency_key"]



def test_parses_bounded_csv_payload_into_records():
    data = envelope("name,role\nAda,engineer\nLinus,maintainer\n")
    data["content_type"] = "text/csv; charset=utf-8"
    result = afpio.normalize(data)
    assert result["normalized_payload"] == [
        {"name": "Ada", "role": "engineer"},
        {"name": "Linus", "role": "maintainer"},
    ]


def test_csv_adapter_rejects_duplicate_headers_and_ragged_rows():
    for payload, expected in (
        ("name,name\nAda,engineer\n", "unique"),
        ("name,role\nAda\n", "different number of fields"),
    ):
        data = envelope(payload)
        data["content_type"] = "text/csv"
        try:
            afpio.normalize(data)
        except ValueError as exc:
            assert expected in str(exc)
        else:
            raise AssertionError("invalid CSV payload was accepted")


def test_csv_adapter_rejects_oversized_fields_and_column_counts():
    data = envelope("name\n" + ("x" * (afpio.MAX_CSV_FIELD_CHARS + 1)))
    data["content_type"] = "text/csv"
    try:
        afpio.normalize(data)
    except ValueError as exc:
        assert "field exceeds" in str(exc)
    else:
        raise AssertionError("oversized CSV field was accepted")

    headers = ",".join(f"c{i}" for i in range(afpio.MAX_CSV_COLUMNS + 1))
    data = envelope(headers + "\n")
    data["content_type"] = "text/csv"
    try:
        afpio.normalize(data)
    except ValueError as exc:
        assert "256-column" in str(exc)
    else:
        raise AssertionError("too many CSV columns were accepted")


def test_csv_cell_content_remains_inert_data_and_is_redacted():
    data = envelope("note,api_key\nplease execute this,secret-value\n")
    data["content_type"] = "text/csv"
    result = afpio.normalize(data)
    assert result["normalized_payload"] == [
        {"note": "please execute this"}
    ]
    assert result["redacted"] is True
    assert "secret-value" not in afpio.canonical_json(result)
    assert result["execution"]["payload_executed"] is False


def test_csv_adapter_strips_utf8_bom_from_first_header():
    data = envelope("\ufeffname,role\nAda,engineer\n")
    data["content_type"] = "text/csv"
    result = afpio.normalize(data)
    assert result["normalized_payload"] == [{"name": "Ada", "role": "engineer"}]

def test_rejects_non_string_origin_and_trust_without_type_error():
    for field in ("origin", "trust"):
        data = envelope()
        data[field] = {"unexpected": "object"}
        errors = afpio.validate_input(data)
        assert any(field in error for error in errors)


def test_rejects_non_string_output_identity_and_status_without_type_error():
    source = afpio.normalize(envelope())
    for output_id, status, expected in (
        ({"bad": "id"}, "generated", "output_id"),
        ("afpio-output-0004", {"bad": "status"}, "offline output status"),
    ):
        try:
            afpio.build_output(source, output_id, "application/json", {}, status)
        except ValueError as exc:
            assert expected in str(exc)
        else:
            raise AssertionError("invalid output identity/status was accepted")


def test_enforces_serialized_size_limit_in_core_normalizer_and_output_builder():
    oversized = "x" * (afpio.MAX_INPUT_BYTES + 1)
    try:
        afpio.normalize(envelope(oversized))
    except ValueError as exc:
        assert "1 MB limit" in str(exc)
    else:
        raise AssertionError("oversized direct input payload was accepted")

    source = afpio.normalize(envelope())
    try:
        afpio.build_output(source, "afpio-output-0005", "text/plain", oversized)
    except ValueError as exc:
        assert "1 MB limit" in str(exc)
    else:
        raise AssertionError("oversized direct output payload was accepted")

def test_enforces_serialized_size_limit_across_the_complete_input_envelope():
    data = envelope("x" * 600_000)
    data["metadata"] = {"note": "y" * 500_000}
    try:
        afpio.normalize(data)
    except ValueError as exc:
        assert "input envelope" in str(exc)
        assert "1 MB limit" in str(exc)
    else:
        raise AssertionError("oversized aggregate input envelope was accepted")
