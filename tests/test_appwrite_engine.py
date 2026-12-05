"""Tests for the offline Appwrite Engine configuration contract."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "appwrite_engine.py"
spec = importlib.util.spec_from_file_location("appwrite_engine", MODULE)
appwrite = importlib.util.module_from_spec(spec)
spec.loader.exec_module(appwrite)


def config():
    return {
        "schema_version": "1.0",
        "provider": "appwrite",
        "instance": {
            "target": "self_hosted",
            "endpoint": "http://127.0.0.1:8080/v1",
            "project_id": "fixture-project",
            "server_version": "2.7.2",
        },
        "auth": {
            "mode": "api_key",
            "credential_ref": "env:APPWRITE_API_KEY",
            "scopes": ["project.read", "databases.read"],
        },
        "capabilities": {
            "auth": "unknown",
            "databases": "supported",
            "storage": "unavailable",
            "functions": "unknown",
            "sites": "unknown",
            "messaging": "unknown",
            "realtime": "unknown",
            "firewall": "unknown",
            "mcp": "unknown",
        },
        "execution": {"network_accessed": False, "mutation_enabled": False},
    }


def test_valid_self_hosted_loopback_profile_is_offline_only():
    report = appwrite.build_report(config())
    assert report["validation"] == "valid"
    assert report["read_only"] is True
    assert report["network_accessed"] is False
    assert report["mutation_enabled"] is False
    assert report["execution_performed"] is False


def test_cloud_requires_https():
    data = config()
    data["instance"] = {"target": "cloud", "endpoint": "http://cloud.example/v1"}
    assert any("endpoint" in error for error in appwrite.validate_config(data))


def test_self_hosted_non_loopback_http_is_rejected():
    data = config()
    data["instance"]["endpoint"] = "http://appwrite.internal/v1"
    assert any("endpoint" in error for error in appwrite.validate_config(data))


def test_endpoint_userinfo_query_and_fragment_are_rejected():
    for endpoint in (
        "https://user:password@appwrite.example/v1",
        "https://appwrite.example/v1?token=secret",
        "https://appwrite.example/v1#fragment",
    ):
        data = config()
        data["instance"]["endpoint"] = endpoint
        assert any("endpoint" in error for error in appwrite.validate_config(data))


def test_secret_values_are_never_accepted_as_config_fields():
    data = config()
    data["auth"]["api_key"] = "do-not-store-this"
    errors = appwrite.validate_config(data)
    assert any("secret-like literal field" in error for error in errors)
    assert all("do-not-store-this" not in error for error in errors)


def test_credential_reference_is_required_and_must_be_a_reference():
    data = config()
    data["auth"].pop("credential_ref")
    assert any("credential_ref is required" in error for error in appwrite.validate_config(data))
    data["auth"]["credential_ref"] = "actual-secret-value"
    assert any("credential_ref must be" in error for error in appwrite.validate_config(data))


def test_unknown_service_and_capability_state_fail_closed():
    data = config()
    data["capabilities"]["made_up_service"] = "supported"
    data["capabilities"]["databases"] = "probably"
    errors = appwrite.validate_config(data)
    assert any("unknown service" in error for error in errors)
    assert any("capabilities.databases" in error for error in errors)


def test_live_network_or_mutation_declaration_is_rejected():
    data = config()
    data["execution"]["network_accessed"] = True
    data["execution"]["mutation_enabled"] = True
    errors = appwrite.validate_config(data)
    assert any("network_accessed must be false" in error for error in errors)
    assert any("mutation_enabled must be false" in error for error in errors)


def test_declared_capability_is_not_reported_as_provider_verified():
    report = appwrite.build_report(config())
    assert report["capability_states"]["databases"] == "supported"
    assert "capability states are declarations" in report["limitations"][1]


def test_missing_or_invalid_provider_identity_is_rejected():
    data = config()
    data["provider"] = "github"
    assert any("provider must be appwrite" in error for error in appwrite.validate_config(data))



def test_malformed_json_types_return_validation_errors_instead_of_type_errors():
    data = config()
    data["instance"]["target"] = []
    data["auth"]["mode"] = {"unexpected": "object"}
    data["capabilities"]["databases"] = ["supported"]
    errors = appwrite.validate_config(data)
    assert any("instance.target must be cloud or self_hosted" in error for error in errors)
    assert any("auth.mode must be none, api_key, or oauth" in error for error in errors)
    assert any("capabilities.databases must be one of" in error for error in errors)


def test_non_string_endpoint_is_reported_as_invalid():
    data = config()
    data["instance"]["endpoint"] = {"url": "https://example.invalid/v1"}
    errors = appwrite.validate_config(data)
    assert any("instance.endpoint must be an absolute HTTPS URL" in error for error in errors)
