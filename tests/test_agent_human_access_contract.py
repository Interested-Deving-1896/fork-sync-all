"""Structural conformance checks for the agent/human access contract schema."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas/agent-human-access-contract.schema.json"


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def test_contract_separates_human_and_ai_agent_principals() -> None:
    schema = load_schema()
    principal = schema["$defs"]["principal"]
    assert principal["additionalProperties"] is False
    assert principal["properties"]["principal_class"]["enum"] == ["ai_agent", "human"]
    assert principal["properties"]["tier"]["enum"] == [
        "admin",
        "management",
        "guest_read_only",
    ]


def test_guest_tier_is_read_only_and_other_tiers_are_bounded() -> None:
    schema = load_schema()
    tier_capabilities = {}
    for rule in schema["allOf"]:
        tier = rule["if"]["properties"]["principal"]["properties"]["tier"]["const"]
        capability = rule["then"]["properties"]["request"]["properties"]["capability"]
        tier_capabilities[tier] = capability.get("const", capability.get("enum"))

    assert tier_capabilities == {
        "guest_read_only": "read",
        "management": ["read", "coordinate_work", "propose_operation"],
        "admin": ["read", "propose_admin_change"],
    }


def test_authorization_is_referenced_to_global_gate_not_decided_here() -> None:
    schema = load_schema()
    authorization = schema["$defs"]["authorization"]
    assert authorization["properties"]["authority"]["const"] == "#1011"
    assert authorization["properties"]["outcome"]["enum"] == [
        "pending",
        "denied",
        "authorized",
    ]
    assert authorization["required"] == [
        "authority",
        "outcome",
        "decision_ref",
        "policy_revision",
    ]


def test_secret_values_and_unbounded_extensions_are_not_contract_fields() -> None:
    schema = load_schema()
    assert schema["additionalProperties"] is False
    for definition in schema["$defs"].values():
        assert definition["additionalProperties"] is False
    principal_properties = schema["$defs"]["principal"]["properties"]
    assert "credential_ref" in principal_properties
    assert "token" not in principal_properties
    assert "password" not in principal_properties
    assert "private_key" not in principal_properties
    assert "secret" not in principal_properties
    assert "expires_at" in principal_properties


def test_read_requests_carry_explicit_scope_and_evidence_provenance() -> None:
    schema = load_schema()
    request = schema["$defs"]["request"]
    evidence = schema["$defs"]["evidence"]
    assert "resource_scope" in request["required"]
    assert "purpose" in request["required"]
    assert "data_classification" in request["required"]
    assert "field_allowlist" in request["properties"]
    assert evidence["required"] == ["source_refs", "observed_at", "freshness"]
    assert evidence["properties"]["freshness"]["enum"] == [
        "current",
        "stale",
        "unknown",
        "conflicting",
    ]
