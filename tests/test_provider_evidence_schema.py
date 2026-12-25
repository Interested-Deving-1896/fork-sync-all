import json
from pathlib import Path

SCHEMA = Path(__file__).parents[1] / "schema" / "provider-evidence.schema.json"
EXAMPLE = Path(__file__).parents[1] / "config" / "provider-evidence.github.example.json"


def test_provider_evidence_schema_declares_closed_contract():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("/2020-12/schema")
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {
        "provider", "repository_url", "observed_ref", "commit",
        "resolved_commit", "archive_commit", "archive_url",
        "observed_at", "metadata_source",
    }


def test_provider_evidence_example_matches_declared_fields_and_enums():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    example = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert set(example) == set(schema["properties"])
    assert example["provider"] in schema["properties"]["provider"]["enum"]
    assert example["metadata_source"] in schema["properties"]["metadata_source"]["enum"]
    assert schema["properties"]["commit"]["pattern"]
