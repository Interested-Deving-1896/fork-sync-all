"""Offline tests for canonical alias validation, resolution and glossary output."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "fsa_naming_abbreviation", ROOT / "scripts" / "fsa_naming_abbreviation.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def engine(identifier, aliases=None, bindings=None, owner="FSA Naming Tests", display_name=None):
    value = {
        "id": identifier,
        "kind": "engine",
        "owner": owner,
        "lifecycle": "pending",
        "contract_version": "1.0",
        "safety_class": "read_only",
        "provides": [],
    }
    if display_name is not None:
        value["display_name"] = display_name
    if aliases is not None:
        value["aliases"] = aliases
    if bindings is not None:
        value["workflow_bindings"] = bindings
    return value


def alias(value, status="active", **extra):
    return {
        "value": value,
        "status": status,
        "provenance": "fixture:test",
        **extra,
    }


def manifest(*entries):
    return {"schema_version": 1, "entries": list(entries)}


def test_active_alias_resolves_case_insensitively_and_collapses_whitespace():
    data = manifest(engine("release.pipeline", [alias("ARPE")]))
    result = MODULE.resolve_name(data, "  arpe  ")
    assert result["status"] == "active_alias"
    assert result["canonical_id"] == "release.pipeline"
    assert result["matched_name"] == "ARPE"


def test_proposed_alias_is_visible_but_never_resolves_as_active():
    data = manifest(engine("fsa.naming-abbreviation", [alias("FSA-NAE", "proposed")]))
    result = MODULE.resolve_name(data, "fsa-nae")
    assert result["status"] == "proposed_not_resolvable"
    assert result["matches"][0]["canonical_id"] == "fsa.naming-abbreviation"


def test_deprecated_alias_resolves_to_original_owner_with_warning():
    data = manifest(engine(
        "release.pipeline",
        [alias("old-arpe", "deprecated", introduced_at="2026-12-01", deprecated_at="2026-12-20")],
    ))
    result = MODULE.resolve_name(data, "OLD-ARPE")
    assert result["status"] == "deprecated_alias"
    assert result["canonical_id"] == "release.pipeline"
    assert result["introduced_at"] == "2026-12-01"
    assert "historical alias" in result["warning"]


def test_alias_collisions_are_case_and_whitespace_insensitive():
    data = manifest(
        engine("release.pipeline", [alias("ARPE")]),
        engine("release.adapter", [alias(" arpe ")]),
    )
    errors = MODULE.validate_input(data)
    assert any("alias collision" in error for error in errors)


def test_alias_cannot_shadow_a_canonical_identifier():
    data = manifest(
        engine("release.pipeline", [alias("release.adapter")]),
        engine("release.adapter"),
    )
    errors = MODULE.validate_input(data)
    assert any("alias collision" in error for error in errors)


def test_workflow_alias_resolves_to_its_engine_and_workflow_file():
    data = manifest(engine(
        "release.pipeline",
        bindings=[{
            "status": "planned",
            "workflow_file": ".github/workflows/arpe.yml",
            "aliases": [alias("ARPE CI")],
        }],
    ))
    result = MODULE.resolve_name(data, "arpe ci")
    assert result["status"] == "active_alias"
    assert result["canonical_id"] == "release.pipeline"
    assert result["kind"] == "workflow"
    assert result["entity_ref"] == ".github/workflows/arpe.yml"


def test_glossary_is_deterministic_and_preserves_owner_and_provenance():
    data = manifest(
        engine("release.pipeline", [alias("ARPE")]),
        engine("fsa.naming-abbreviation", [alias("FSA-NAE", "proposed")]),
    )
    first = MODULE.build_glossary(data)
    second = MODULE.build_glossary(data)
    assert first == second
    assert [entry["id"] for entry in first["entries"]] == [
        "fsa.naming-abbreviation", "release.pipeline"
    ]
    assert first["entries"][1]["owner"] == "FSA Naming Tests"
    assert first["entries"][1]["aliases"][0]["provenance"] == "fixture:test"


def test_malformed_aliases_and_unknown_replacement_ids_fail_closed():
    data = manifest(engine("release.pipeline", [
        {"value": " ", "status": "active", "provenance": "fixture:test"},
        alias("old-name", "deprecated", replaced_by="missing.engine"),
        alias("new-name", "active", replaced_by="release.pipeline"),
    ]))
    errors = MODULE.validate_input(data)
    assert any(".value must be a trimmed" in error for error in errors)
    assert any("unknown canonical id" in error for error in errors)
    assert any("only valid for deprecated aliases" in error for error in errors)


def test_malformed_alias_status_type_is_rejected_without_validator_crash():
    data = manifest(engine("release.pipeline", [{
        "value": "ARPE",
        "status": [],
        "provenance": "fixture:test",
    }]))
    errors = MODULE.validate_input(data)
    assert any(".status must be proposed, active, or deprecated" in error for error in errors)


def test_unknown_name_is_not_guessed_or_fuzzy_matched():
    result = MODULE.resolve_name(manifest(engine("release.pipeline")), "ARPE")
    assert result == {"status": "not_found", "query": "ARPE"}


def test_suggestions_are_deterministic_collision_checked_and_never_activated():
    data = manifest(
        engine("release.pipeline", [alias("ARPE")]),
        engine(
            "kport.package-engine",
            owner="KPort package team",
            display_name="KPort Package Engine",
            bindings=[{
                "status": "planned",
                "workflow_file": ".github/workflows/arpe.yml",
            }],
        ),
    )
    first = MODULE.suggest_aliases(data)
    second = MODULE.suggest_aliases(data)
    assert first == second
    assert first["proposed_only"] is True
    assert first["automatic_activation"] is False
    arpe = [item for item in first["suggestions"] if item["suggested_alias"] == "ARPE"]
    assert arpe
    assert all(item["status"] == "needs_review" for item in arpe)
    assert all(item["activation"] == "never_automatic" for item in arpe)
    assert any(
        item["suggested_alias"] == "KPE" and item["status"] == "proposed"
        for item in first["suggestions"]
    )


def test_candidate_manifest_registers_naming_engine_as_pending_and_read_only():
    data = json.loads((ROOT / "config" / "domain-engine-manifest.json").read_text())
    assert MODULE.validate_input(data) == []
    entries = {entry["id"]: entry for entry in data["entries"]}
    candidate = entries["fsa-naming-abbreviation"]
    assert candidate["lifecycle"] == "pending"
    assert candidate["safety_class"] == "read_only"
    assert candidate["aliases"][0]["status"] == "proposed"
    assert entries["registry.naming-alias-resolution"]["contract"]["side_effects"] == "none"
