"""Adversarial tests for the shared offline API-key redaction core."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "api_key_redaction.py"
spec = importlib.util.spec_from_file_location("api_key_redaction", MODULE)
redaction = importlib.util.module_from_spec(spec)
spec.loader.exec_module(redaction)

def test_structured_secret_fields_are_redacted_recursively():
    source = {"api_key": "do-not-leak", "nested": [{"Authorization": "Bearer secret-value", "ok": "visible"}]}
    safe, report = redaction.redact(source)
    rendered = str(safe)
    assert "do-not-leak" not in rendered
    assert "secret-value" not in rendered
    assert safe["nested"][0]["ok"] == "visible"
    assert report["redacted_count"] >= 2

def test_provider_tokens_and_signed_urls_are_redacted():
    source = "github_pat_ABCDEFGHIJKLMNOPQRSTUVWXYZ and https://host.invalid/x?X-Amz-Signature=verysecret&ok=1"
    safe, _ = redaction.redact(source)
    assert "github_pat_" not in safe
    assert "verysecret" not in safe
    assert "ok=1" in safe

def test_private_key_and_jwt_are_redacted():
    jwt = "eyJabcdefghijk.eyJabcdefghijk.eyJabcdefghijk"
    pem = "-----BEGIN PRIVATE KEY-----\\nprivate-material\\n-----END PRIVATE KEY-----"
    safe, _ = redaction.redact(jwt + "\\n" + pem)
    assert "eyJabcdefghijk" not in safe
    assert "private-material" not in safe

def test_environment_secret_is_redacted_without_reporting_value():
    secret = "synthetic-secret-987654"
    safe, report = redaction.redact("value=" + secret, {"SERVICE_API_KEY": secret})
    assert secret not in safe
    assert secret not in str(report)

def test_size_limit_fails_closed_without_echoing_input():
    secret = "SENSITIVE-" * 100
    safe, report = redaction.redact(secret, max_input_bytes=8)
    assert secret not in str(safe)
    assert report["coverage"] == "partial"

def test_safe_mode_omits_secret_values():
    safe, _ = redaction.redact({"password": "hidden"}, safe_mode=True)
    assert safe["password"] == "[OMITTED]"

def test_redaction_is_idempotent():
    once, _ = redaction.redact("api_key=secret-value")
    twice, _ = redaction.redact(once)
    assert once == twice

def test_secret_like_material_in_object_keys_is_redacted():
    safe, _ = redaction.redact({"github_pat_ABCDEFGHIJKLMNOPQRSTUVWXYZ": "value"})
    assert "github_pat_" not in str(safe)
