"""Contract tests for the FSA-to-IES/AIE and BDFS reference envelope."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schema" / "incus-bdfs-execution-profile.schema.json"
FIXTURE_PATH = ROOT / "tests" / "fixtures" / "incus-bdfs-execution-profile.plan-only.json"


def load_contract():
    return (
        json.loads(SCHEMA_PATH.read_text(encoding="utf-8")),
        json.loads(FIXTURE_PATH.read_text(encoding="utf-8")),
    )


def test_fixture_references_canonical_aie_and_bdfs_contracts():
    schema, profile = load_contract()

    assert profile["mode"] == "plan-only"
    assert profile["aie"]["contract_id"] == "aie.target-descriptor"
    assert profile["aie"]["target_ref"]
    assert profile["aie"]["target_digest"].startswith("sha256:")
    assert profile["bdfs"]["contract_id"] == "bdfs.blended-namespace"
    assert profile["bdfs"]["namespace_ref"]
    assert profile["bdfs"]["manifest_digest"].startswith("sha256:")


def test_fsa_envelope_does_not_duplicate_aie_target_or_incus_resource_contract():
    schema, profile = load_contract()

    assert "incus" not in schema["properties"]
    assert "resources" not in schema["properties"]
    assert set(schema["properties"]["aie"]["properties"]) == {
        "contract_id", "contract_version", "target_ref", "target_digest", "provider_id"
    }
    assert "resources" not in profile
    assert "incus" not in profile


def test_execute_mode_requires_existing_authorization_reference():
    schema, _ = load_contract()

    gate = schema["allOf"][0]
    assert gate["if"]["properties"]["mode"]["const"] == "execute"
    assert "authorization_ref" in gate["then"]["required"]


def test_profile_and_schema_are_strict_objects():
    schema, profile = load_contract()

    assert schema["additionalProperties"] is False
    assert set(profile).issubset(schema["properties"])
    assert set(schema["required"]).issubset(profile)
