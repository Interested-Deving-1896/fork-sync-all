"""Offline contract checks for the initial FSA-AI declaration schemas."""

import json
from pathlib import Path

ROOT = Path(__file__).parents[1] / "fsa-ai"
SCHEMAS = ROOT / "schemas"
FIXTURES = ROOT / "fixtures"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_fsa_ai_schemas_are_strict_json_schema_documents():
    for path in sorted(SCHEMAS.glob("*.schema.json")):
        schema = load_json(path)
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
        assert set(schema["required"]).issubset(schema["properties"])


def test_provider_fixture_is_declaration_only():
    fixture = load_json(FIXTURES / "provider-declaration.json")
    assert fixture["availability"] == "offline_fixture"
    assert fixture["execution"] == "disabled"
    assert "api_key" not in fixture
    assert "endpoint" not in fixture


def test_agent_task_fixture_cannot_authorize_or_execute():
    fixture = load_json(FIXTURES / "agent-task.json")
    assert fixture["execution_mode"] == "offline_plan_only"
    assert fixture["side_effects"] is False
    assert fixture["authorization"] == {
        "authority": "#1011",
        "decision": "not_requested",
    }
    assert 1 <= fixture["constraints"]["max_steps"] <= 64
    assert 1 <= fixture["constraints"]["max_depth"] <= 8


def test_tool_fixture_is_non_invocable_and_network_disabled():
    fixture = load_json(FIXTURES / "tool-declaration.json")
    assert fixture["invocation"] == "disabled"
    assert fixture["network_access"] is False
    assert fixture["side_effect_class"] == "none"
    assert fixture["sandbox_profile"] == "disposable_vm_required"
