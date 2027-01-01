import copy
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).parents[1]
VALIDATOR = runpy.run_path(str(ROOT / "scripts" / "validate-provider-acquisition-execution.py"))
validate = VALIDATOR["validate"]


def instance(provider="github"):
    commit = "a" * 40
    if provider == "github":
        return {
            "schema_version": "1.0", "provider": provider,
            "provider_origin": "https://api.github.com",
            "repository_url": "https://github.com/acme/widget",
            "expected_commit": commit,
            "archive_url": f"https://github.com/acme/widget/archive/{commit}.tar.gz",
            "request_timeout_seconds": 30, "maximum_response_bytes": 10485760,
            "redirect_policy": "same_origin_only", "credential_mode": "anonymous_read_only",
            "extraction_enabled": False, "source_execution_enabled": False,
            "repository_writes_enabled": False, "mirror_propagation_enabled": False,
        }
    return {
        "schema_version": "1.0", "provider": provider,
        "provider_origin": "https://gitlab.com",
        "repository_url": "https://gitlab.com/acme/group/widget",
        "expected_commit": commit,
        "archive_url": f"https://gitlab.com/acme/group/widget/-/archive/{commit}/widget-{commit}.tar.gz",
        "request_timeout_seconds": 30, "maximum_response_bytes": 10485760,
        "redirect_policy": "same_origin_only", "credential_mode": "anonymous_read_only",
        "extraction_enabled": False, "source_execution_enabled": False,
        "repository_writes_enabled": False, "mirror_propagation_enabled": False,
    }


def test_valid_github_and_nested_gitlab_contracts_are_accepted():
    assert validate(instance("github")) == []
    assert validate(instance("gitlab")) == []


def test_archive_must_bind_exact_repository_and_commit():
    for provider, bad_url in [
        ("github", "https://github.com/other/repo/archive/" + "a" * 40 + ".tar.gz"),
        ("github", "https://github.com/acme/widget/archive/" + "b" * 40 + ".tar.gz"),
        ("gitlab", "https://gitlab.com/acme/other/-/archive/" + "a" * 40 + "/other-" + "a" * 40 + ".tar.gz"),
        ("gitlab", "https://gitlab.com/acme/group/widget/-/archive/" + "b" * 40 + "/widget-" + "b" * 40 + ".tar.gz"),
    ]:
        document = instance(provider)
        document["archive_url"] = bad_url
        assert any("bind exactly" in error for error in validate(document))


def test_rejects_url_credential_redirect_and_query_smuggling():
    for url in [
        "https://user@github.com/acme/widget/archive/" + "a" * 40 + ".tar.gz",
        "https://github.com/acme/widget/archive/" + "a" * 40 + ".tar.gz?redirect=https://evil.example",
        "https://github.com/acme%2Fother/widget/archive/" + "a" * 40 + ".tar.gz",
        "https://attacker.example/acme/widget/archive/" + "a" * 40 + ".tar.gz",
    ]:
        document = instance()
        document["archive_url"] = url
        assert validate(document)


def test_rejects_unsafe_capabilities_and_boolean_resource_limits():
    document = instance()
    document["source_execution_enabled"] = True
    document["request_timeout_seconds"] = True
    document["maximum_response_bytes"] = True
    errors = validate(document)
    assert any("source_execution_enabled" in error for error in errors)
    assert any("request_timeout_seconds" in error for error in errors)
    assert any("maximum_response_bytes" in error for error in errors)


def test_example_contracts_match_exact_repository_commit_archive_binding():
    for name in ("provider-acquisition-execution.github.example.json",
                 "provider-acquisition-execution.gitlab.example.json"):
        document = json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))
        assert validate(document) == []
