import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("domain_engine_workflow_binding",
    ROOT / "scripts" / "validate-domain-engine-manifest.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def base_manifest(binding):
    return {"schema_version": 1, "entries": [{
        "id": "engine.example", "kind": "engine", "owner": "test owner",
        "lifecycle": "operational", "contract_version": "1.0.0",
        "safety_class": "read_only", "provides": [],
        "implementation": {"entrypoint": "scripts/example.py"},
        "workflow_bindings": [binding],
    }]}


def valid_binding():
    return {
        "status": "operational", "repository": "owner/project",
        "workflow_file": ".github/workflows/example.yml",
        "invocation_type": "workflow_dispatch", "role": "operator",
        "invocation": "workflow_dispatch invokes scripts/example.py --check",
        "management": ["discover", "inspect", "validate", "dry_run", "monitor", "verify", "report"],
        "verification": "Compare exact-head report digest with expected fixture digest.",
        "workflow_group": "Audit", "full_pipeline": False,
    }


def test_operational_binding_requires_complete_provenance_and_controls():
    assert MODULE.validate_manifest(base_manifest(valid_binding())) == []
    for field in ("repository", "workflow_file", "invocation_type", "role", "invocation", "management", "verification"):
        binding = valid_binding()
        del binding[field]
        assert any("operational binding requires" in error
                   for error in MODULE.validate_manifest(base_manifest(binding)))


def test_binding_rejects_unknown_invocation_role_and_management_actions():
    binding = valid_binding()
    binding.update(invocation_type="guessed_trigger", role="admin", management=["dispatch_anything"])
    errors = MODULE.validate_manifest(base_manifest(binding))
    assert any("invocation_type is invalid" in error for error in errors)
    assert any("role is invalid" in error for error in errors)
    assert any("management must be a non-empty list" in error for error in errors)


def test_binding_rejects_malformed_repository_and_non_boolean_full_pipeline():
    binding = valid_binding()
    binding.update(repository="owner project", full_pipeline="yes")
    errors = MODULE.validate_manifest(base_manifest(binding))
    assert any("repository must be a namespace/project path" in error for error in errors)
    assert any("full_pipeline must be a boolean" in error for error in errors)


def test_existing_partial_bindings_remain_valid_without_operational_claims():
    manifest = json.loads((ROOT / "config" / "domain-engine-manifest.json").read_text())
    assert MODULE.validate_manifest(manifest) == []
    tracking = next(x for x in manifest["entries"] if x["id"] == "agnostic-git-platform-tracking")
    assert [x["status"] for x in tracking["workflow_bindings"]] == ["partial", "missing"]


def test_json_schema_matches_operational_binding_contract():
    import jsonschema
    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text())
    validator = jsonschema.Draft202012Validator(schema)
    assert list(validator.iter_errors(base_manifest(valid_binding()))) == []
    invalid = valid_binding()
    del invalid["repository"]
    assert list(validator.iter_errors(base_manifest(invalid)))
