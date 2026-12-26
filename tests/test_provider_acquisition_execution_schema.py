import json
from pathlib import Path

SCHEMA = Path(__file__).parents[1] / "schema" / "provider-acquisition-execution.schema.json"


def test_execution_contract_is_closed_and_explicitly_bounded():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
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
    props = json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]
    for field in ("extraction_enabled", "source_execution_enabled",
                  "repository_writes_enabled", "mirror_propagation_enabled"):
        assert props[field]["const"] is False


def test_provider_origins_are_fixed_and_provider_bound():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    assert schema["properties"]["provider_origin"]["enum"] == [
        "https://api.github.com", "https://gitlab.com"
    ]
    branches = schema["allOf"]
    assert len(branches) == 2
    assert branches[0]["then"]["properties"]["provider_origin"]["const"] == "https://api.github.com"
    assert branches[1]["then"]["properties"]["provider_origin"]["const"] == "https://gitlab.com"
