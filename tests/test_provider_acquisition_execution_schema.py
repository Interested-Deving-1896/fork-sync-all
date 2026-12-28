import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

SCHEMA = Path(__file__).parents[1] / "schema" / "provider-acquisition-execution.schema.json"


def load_schema():
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def valid_instance(provider="github"):
    github = provider == "github"
    return {
        "schema_version": "1.0",
        "provider": provider,
        "provider_origin": "https://api.github.com" if github else "https://gitlab.com",
        "repository_url": "https://github.com/acme/widget" if github else "https://gitlab.com/acme/widget",
        "expected_commit": "a" * 40,
        "archive_url": ("https://github.com/acme/widget/archive/" + "a" * 40 + ".tar.gz") if github else ("https://gitlab.com/acme/widget/-/archive/" + "a" * 40 + "/widget-" + "a" * 40 + ".tar.gz"),
        "request_timeout_seconds": 30,
        "maximum_response_bytes": 10485760,
        "redirect_policy": "same_origin_only",
        "credential_mode": "anonymous_read_only",
        "extraction_enabled": False,
        "source_execution_enabled": False,
        "repository_writes_enabled": False,
        "mirror_propagation_enabled": False,
    }


def validator():
    schema = load_schema()
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def test_execution_contract_is_closed_and_explicitly_bounded():
    schema = load_schema()
    assert schema["$schema"].endswith("/2020-12/schema")
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    props = schema["properties"]
    assert props["request_timeout_seconds"]["minimum"] == 1
    assert props["request_timeout_seconds"]["maximum"] == 120
    assert props["maximum_response_bytes"]["minimum"] == 1
    assert props["maximum_response_bytes"]["maximum"] == 1073741824
    assert props["redirect_policy"]["const"] == "same_origin_only"
    assert props["credential_mode"]["const"] == "anonymous_read_only"


def test_execution_contract_forbids_mutating_or_executing_capabilities():
    props = load_schema()["properties"]
    for field in ("extraction_enabled", "source_execution_enabled",
                  "repository_writes_enabled", "mirror_propagation_enabled"):
        assert props[field]["const"] is False


def test_provider_origins_are_fixed_and_provider_bound():
    schema = load_schema()
    assert schema["properties"]["provider_origin"]["enum"] == [
        "https://api.github.com", "https://gitlab.com"
    ]
    branches = schema["allOf"]
    assert len(branches) == 2
    assert branches[0]["then"]["properties"]["provider_origin"]["const"] == "https://api.github.com"
    assert branches[1]["then"]["properties"]["provider_origin"]["const"] == "https://gitlab.com"


@pytest.mark.parametrize("provider", ["github", "gitlab"])
def test_real_schema_validator_accepts_valid_provider_instances(provider):
    errors = list(validator().iter_errors(valid_instance(provider)))
    assert errors == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider_origin", "https://attacker.example"),
        ("expected_commit", "main"),
        ("request_timeout_seconds", 0),
        ("request_timeout_seconds", 121),
        ("maximum_response_bytes", 0),
        ("maximum_response_bytes", 1073741825),
        ("redirect_policy", "follow_any"),
        ("credential_mode", "token"),
        ("extraction_enabled", True),
        ("source_execution_enabled", True),
        ("repository_writes_enabled", True),
        ("mirror_propagation_enabled", True),
        ("unexpected_permission", "write"),
    ],
)
def test_real_schema_validator_rejects_unsafe_or_malformed_instances(field, value):
    instance = copy.deepcopy(valid_instance())
    instance[field] = value
    assert list(validator().iter_errors(instance))


def test_real_schema_validator_rejects_provider_origin_mismatch():
    instance = valid_instance("github")
    instance["provider_origin"] = "https://gitlab.com"
    assert list(validator().iter_errors(instance))


def test_real_schema_validator_rejects_malformed_archive_uri():
    instance = valid_instance()
    instance["archive_url"] = "not a uri"
    assert list(validator().iter_errors(instance))

@pytest.mark.parametrize(
    ("provider", "archive_url"),
    [
        ("github", "https://attacker.example/acme/widget/archive/" + "a" * 40 + ".tar.gz"),
        ("github", "https://github.com/acme/widget/archive/main.tar.gz"),
        ("gitlab", "https://github.com/acme/widget/archive/" + "a" * 40 + ".tar.gz"),
        ("gitlab", "https://gitlab.com/acme/widget/-/archive/main/widget-main.tar.gz"),
    ],
)
def test_real_schema_validator_rejects_noncanonical_provider_archive_urls(provider, archive_url):
    instance = valid_instance(provider)
    instance["archive_url"] = archive_url
    assert list(validator().iter_errors(instance))
