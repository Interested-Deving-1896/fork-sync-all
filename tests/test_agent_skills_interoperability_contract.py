"""Contract guards for provider-neutral Agent Skills interoperability."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas/agent-skills-interoperability.schema.json"
DOC_PATH = ROOT / "DOCS/agent-skills-interoperability.md"


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def test_interoperability_schema_is_valid_json_and_versioned() -> None:
    schema = load_schema()

    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["title"] == "FSA Agent Skills Interoperability Contracts"
    assert set(schema["$defs"]) == {
        "sourceReference",
        "capabilityReference",
        "skillDescriptor",
        "agentProfile",
        "compatibilityReport",
        "invocationPlan",
    }


def test_skill_descriptor_pins_package_digest_and_provenance() -> None:
    descriptor = load_schema()["$defs"]["skillDescriptor"]

    assert {"schema_version", "skill_id", "name", "description", "package", "provenance", "capabilities"} <= set(
        descriptor["required"]
    )
    assert descriptor["properties"]["schema_version"]["const"] == "1.0"
    assert "digest" in descriptor["properties"]["package"]["required"]
    assert "source_id" in descriptor["properties"]["provenance"]["required"]


def test_compatibility_states_preserve_unknown_and_unsupported() -> None:
    report = load_schema()["$defs"]["compatibilityReport"]

    assert report["properties"]["status"]["enum"] == [
        "compatible",
        "compatible_with_warnings",
        "unsupported",
        "blocked",
        "unknown",
    ]
    assert "evidence" in report["properties"]


def test_agent_profile_declares_negotiable_capabilities_and_tool_semantics() -> None:
    profile = load_schema()["$defs"]["agentProfile"]

    assert "supported_capabilities" in profile["properties"]
    assert "tool_call_semantics" in profile["properties"]


def test_invocation_plan_is_non_executing_and_not_authorized_by_default() -> None:
    plan = load_schema()["$defs"]["invocationPlan"]

    assert plan["properties"]["mode"]["const"] == "plan_only"
    assert plan["properties"]["dispatch"]["properties"]["state"]["const"] == "not_dispatched"
    assert plan["properties"]["dispatch"]["properties"]["owner"]["const"] == "FSA-Workflow-Dispatch"
    assert "authorization" in plan["required"]
    assert {
        "capability_id", "engine_id", "workflow_binding_id", "inputs",
        "expected_outputs", "operation_id", "safety_class", "budget_class",
    } <= set(plan["required"])
    assert plan["properties"]["authorization"]["properties"]["decision"]["enum"] == [
        "not_requested",
        "pending",
        "approved",
        "denied",
        "not_applicable",
    ]


def test_documentation_declares_canonical_owners_and_execution_boundary() -> None:
    document = DOC_PATH.read_text(encoding="utf-8")

    for reference in ("#1168", "#1175", "#1136", "#1011", "#1237", "#962", "#1324"):
        assert reference in document
    assert "must not execute skill instructions" in document
    assert "never a dispatch request or authorization grant" in document
