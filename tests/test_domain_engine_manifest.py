"""Deterministic tests for the versioned engine/capability manifest contract."""
import importlib.util
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("domain_engine_manifest", ROOT / "scripts" / "validate-domain-engine-manifest.py")
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

def engine(**overrides):
    value = {"id":"repo.audit","kind":"engine","owner":"Repository Intelligence","lifecycle":"planned",
             "contract_version":"1.0.0","safety_class":"read_only",
             "provides":["semantic.interpretation-consistency"],"consumes":[]}
    value.update(overrides); return value

def capability(**overrides):
    value = {"id":"semantic.interpretation-consistency","kind":"capability","owner":"Cross-cutting Integrity",
             "lifecycle":"planned","contract_version":"1.0.0","safety_class":"read_only",
             "contract":{"inputs":["validated_observations","evidence_references"],
                         "outputs":["consistent","contradictions","ambiguities","unknowns"],
                         "errors":["invalid_input","unsupported_contract_version"],"side_effects":"none"},
             "implementation_engines":["repo.audit"],"consumer_engines":["repo.audit"]}
    value.update(overrides); return value

def manifest(*entries): return {"schema_version":1,"entries":list(entries)}

def test_reusable_capability_many_to_many_contract_is_valid():
    provider = engine()
    consumer = engine(id="workflow.adapter", provides=[], consumes=["semantic.interpretation-consistency"])
    shared = capability(consumer_engines=["repo.audit", "workflow.adapter"])
    assert MODULE.validate_manifest(manifest(provider, consumer, shared)) == []

def test_duplicate_ids_are_rejected():
    assert any("duplicate entry id" in e for e in MODULE.validate_manifest(manifest(engine(), engine())))

def test_unknown_capability_and_engine_references_are_rejected():
    errors = MODULE.validate_manifest(manifest(engine(provides=["missing.capability"]),
                                               capability(consumer_engines=["missing.engine"])))
    assert any("unknown capability" in e for e in errors)
    assert any("unknown engine" in e for e in errors)

def test_operational_engine_requires_entrypoint_and_real_binding():
    value = engine(lifecycle="operational",provides=[],implementation={"entrypoint":"scripts/audit.py"},
                   workflow_bindings=[{"status":"planned"}])
    errors = MODULE.validate_manifest(manifest(value))
    assert any("no operational workflow binding" in e for e in errors)

def test_operational_binding_requires_invocation_and_verification_fields():
    value = engine(lifecycle="operational",provides=[],implementation={"entrypoint":"scripts/audit.py"},
                   workflow_bindings=[{"status":"operational","workflow_file":".github/workflows/audit.yml"}])
    errors = MODULE.validate_manifest(manifest(value))
    assert any("requires invocation" in e for e in errors)
    assert any("requires verification" in e for e in errors)

def test_operational_engine_accepts_complete_binding():
    value = engine(lifecycle="operational",provides=[],implementation={"entrypoint":"scripts/audit.py"},
                   workflow_bindings=[{"status":"operational","workflow_file":".github/workflows/audit.yml",
                                       "invocation":"python3 scripts/audit.py --check",
                                       "verification":"assert report contains exact-head result"}])
    assert MODULE.validate_manifest(manifest(value)) == []

def test_capability_requires_versioned_typed_contract():
    value = capability(contract={"inputs":[],"outputs":[],"errors":[],"side_effects":"unknown"})
    errors = MODULE.validate_manifest(manifest(value))
    assert any("contract.inputs" in e for e in errors)
    assert any("side_effects" in e for e in errors)

def test_standalone_validator_rejects_malformed_capability_contract_items():
    for field in ("inputs", "outputs", "errors"):
        for malformed in ([None], [""], [1], [{}]):
            contract = {
                "inputs": ["valid_input"],
                "outputs": ["valid_output"],
                "errors": ["valid_error"],
                "side_effects": "none",
            }
            contract[field] = malformed
            errors = MODULE.validate_manifest(manifest(capability(contract=contract)))
            assert any(
                f"contract.{field} must contain only non-empty strings" in error
                for error in errors
            ), (field, malformed, errors)

def test_schema_version_must_be_integer_one():
    assert "schema_version must be integer 1" in MODULE.validate_manifest({"schema_version":"1","entries":[]})

def test_malformed_entries_fail_without_crashing():
    assert "entries[0] must be an object" in MODULE.validate_manifest(manifest("not-an-object"))

def test_malformed_enum_values_fail_without_crashing():
    value = engine(kind=[], lifecycle={}, safety_class=[])
    errors = MODULE.validate_manifest(manifest(value))
    assert any(".kind must be engine or capability" in e for e in errors)
    assert any(".lifecycle is invalid" in e for e in errors)
    assert any(".safety_class is invalid" in e for e in errors)


def test_json_schema_encodes_operational_engine_requirements():
    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    engine_rules = schema["$defs"]["engine"]["allOf"][1]["allOf"]
    rule = next(item for item in engine_rules if "if" in item and "then" in item)
    assert rule["if"]["properties"]["lifecycle"]["const"] == "operational"
    then = rule["then"]
    assert {"implementation", "workflow_bindings"} <= set(then["required"])
    assert "entrypoint" in then["properties"]["implementation"]["required"]
    binding = then["properties"]["workflow_bindings"]["contains"]
    assert binding["properties"]["status"]["const"] == "operational"
    assert {"workflow_file", "invocation", "verification"} <= set(binding["required"])


def test_json_schema_types_capability_contract_items():
    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    contract = schema["$defs"]["capability"]["allOf"][1]["properties"]["contract"]
    nonblank_pattern = schema["$defs"]["base"]["properties"]["owner"]["pattern"]
    for field in ("inputs", "outputs", "errors"):
        item_schema = contract["properties"][field]["items"]
        assert item_schema["type"] == "string"
        assert item_schema["minLength"] == 1
        assert item_schema["pattern"] == nonblank_pattern


def test_unknown_top_level_properties_are_rejected():
    errors = MODULE.validate_manifest({"schema_version": 1, "entries": [], "unexpected": True})
    assert any("unknown properties" in error for error in errors)

def test_explicit_null_optional_arrays_are_rejected():
    errors = MODULE.validate_manifest(manifest(engine(provides=None)))
    assert any(".provides must be an array" in error for error in errors)

def test_nested_engine_types_are_validated_even_when_not_operational():
    value = engine(implementation="not-an-object",
                   workflow_bindings=[{"status": []}])
    errors = MODULE.validate_manifest(manifest(value))
    assert any(".implementation must be an object" in error for error in errors)
    assert any(".workflow_bindings[0].status is invalid" in error for error in errors)

def test_non_operational_entrypoint_type_is_validated():
    value = engine(implementation={"entrypoint": 42})
    errors = MODULE.validate_manifest(manifest(value))
    assert any(".implementation.entrypoint must be a non-empty string" in error for error in errors)


def test_schema_declares_non_empty_engine_reference_strings_and_nonblank_metadata():
    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    base = schema["$defs"]["base"]["properties"]
    assert "\\S" in base["owner"]["pattern"]
    assert "\\S" in base["contract_version"]["pattern"]
    engine_rules = schema["$defs"]["engine"]["allOf"][1]["properties"]
    for field in ("provides", "consumes"):
        assert engine_rules[field]["items"]["minLength"] == 1


def test_json_schema_draft_2020_12_accepts_valid_manifest_and_rejects_invalid_items():
    import jsonschema

    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    jsonschema.Draft202012Validator.check_schema(schema)
    valid = manifest(engine(provides=["semantic.interpretation-consistency"]),
                     capability())
    assert list(validator.iter_errors(valid)) == []
    invalid = manifest(capability(contract={
        "inputs": [None], "outputs": ["ok"], "errors": ["invalid_input"], "side_effects": "none"
    }))
    assert list(validator.iter_errors(invalid))


def test_json_schema_and_validator_reject_incomplete_operational_engines_and_blank_entrypoints():
    import jsonschema

    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    incomplete = manifest(engine(
        lifecycle="operational",
        provides=[],
        implementation={"entrypoint": "scripts/audit.py"},
        workflow_bindings=[{"status": "operational", "workflow_file": ".github/workflows/audit.yml"}],
    ))
    assert list(validator.iter_errors(incomplete))
    assert MODULE.validate_manifest(incomplete)

    blank_entrypoint = manifest(engine(
        lifecycle="operational",
        provides=[],
        implementation={"entrypoint": "   "},
        workflow_bindings=[{
            "status": "operational",
            "workflow_file": ".github/workflows/audit.yml",
            "invocation": "python3 scripts/audit.py --check",
            "verification": "assert exact-head evidence exists",
        }],
    ))
    assert list(validator.iter_errors(blank_entrypoint))
    assert any("operational engine requires implementation.entrypoint" in error
               for error in MODULE.validate_manifest(blank_entrypoint))

def test_schema_declares_non_empty_capability_engine_reference_strings():
    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    capability_rules = schema["$defs"]["capability"]["allOf"][1]["properties"]
    for field in ("implementation_engines", "consumer_engines"):
        assert capability_rules[field]["items"]["minLength"] == 1

def test_whitespace_only_owner_and_contract_version_are_rejected():
    bad_owner = MODULE.validate_manifest(manifest(engine(owner="   ")))
    bad_version = MODULE.validate_manifest(manifest(engine(contract_version=" ")))
    assert any(".owner is required" in error for error in bad_owner)
    assert any(".contract_version is required" in error for error in bad_version)


def test_json_schema_rejects_whitespace_only_required_metadata():
    import jsonschema

    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    for field in ("owner", "contract_version"):
        invalid = manifest(engine(**{field: "   "}))
        assert list(validator.iter_errors(invalid))
        assert MODULE.validate_manifest(invalid)

def test_pending_lifecycle_is_a_valid_unqualified_candidate_state():
    assert MODULE.validate_manifest(manifest(engine(lifecycle="pending", provides=[]))) == []


def test_canonical_manifest_contains_explicitly_qualified_candidates():
    path = ROOT / "config" / "domain-engine-manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(data) == []
    entries = {entry["id"]: entry for entry in data["entries"]}
    assert set(entries) == {"agnostic-git-platform-tracking", "git-platform.state-normalization", "agnostic-appstream", "appstream.metadata-normalization", "agnostic-read-only-protocol-prototype", "protocol.read-only-prototype", "agnostic-dedicated-feature-branch", "git.branch.dedicated-create", "agnostic-appwrite", "appwrite.project.readonly-inspection", "appwrite.openapi.offline-discovery", "commit-incorporation-consolidation", "git.commit-incorporation.plan", "api-key-redaction", "security.api-key-redaction", "claim-calibration", "reporting.claim-calibration", "agnostic-sogi123", "education.sogi123.resource-discovery", "kport-package-engine", "agnostic-release-pipeline", "fsa-release-pipeline-orchestration", "fsa-naming-abbreviation", "registry.naming-alias-resolution", "agnostic-git-repo-installer", "installation.plan-and-adapter-contract", "agnostic-independent-review", "review.independence-and-evidence", "agnostic-bdfs-to-git-lfs", "agnostic-current-disposition-engine", "fsa.subject.current-disposition", "agnostic-pr-mr-preservation", "git.pr-mr.preservation", "agnostic-merged-revision-verification", "git.merged-revision.verification", "agnostic-governance-exception-management", "governance.exception-management"}
    tracking = entries["agnostic-git-platform-tracking"]
    assert tracking["lifecycle"] == "pending"
    assert [item["status"] for item in tracking["workflow_bindings"]] == ["partial", "missing"]
    assert tracking["workflow_bindings"][0]["role"] == "validation_only"
    assert tracking["workflow_bindings"][1]["status"] == "missing"
    normalization = entries["git-platform.state-normalization"]
    assert normalization["lifecycle"] == "partial"
    assert normalization["contract"]["side_effects"] == "none"

def test_requested_appstream_and_read_only_protocol_candidates_remain_pending_and_read_only():
    path = ROOT / "config" / "domain-engine-manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(data) == []
    entries = {entry["id"]: entry for entry in data["entries"]}
    for engine_id, capability_id in (
        ("agnostic-appstream", "appstream.metadata-normalization"),
        ("agnostic-read-only-protocol-prototype", "protocol.read-only-prototype"),
    ):
        engine = entries[engine_id]
        capability = entries[capability_id]
        assert engine["lifecycle"] == "pending"
        assert engine["safety_class"] == "read_only"
        assert engine["provides"] == [capability_id]
        assert "implementation" not in engine
        assert "workflow_bindings" not in engine
        assert capability["lifecycle"] == "pending"
        assert capability["safety_class"] == "read_only"
        assert capability["contract"]["side_effects"] == "none"
        assert capability["implementation_engines"] == [engine_id]


def test_three_evidence_engines_are_registered_as_pending_read_only_candidates():
    path = ROOT / "config" / "domain-engine-manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(data) == []
    entries = {entry["id"]: entry for entry in data["entries"]}
    candidates = (
        ("commit-incorporation-consolidation", "git.commit-incorporation.plan", "scripts/commit_incorporation_planner.py"),
        ("api-key-redaction", "security.api-key-redaction", "scripts/api_key_redaction.py"),
        ("claim-calibration", "reporting.claim-calibration", "scripts/claim_calibration.py"),
    )
    for engine_id, capability_id, entrypoint in candidates:
        engine = entries[engine_id]
        capability = entries[capability_id]
        assert engine["lifecycle"] == "pending"
        assert engine["safety_class"] == "read_only"
        assert engine["provides"] == [capability_id]
        assert engine["implementation"]["entrypoint"] == entrypoint
        expected_bindings = ["partial", "partial"] if engine_id == "claim-calibration" else ["missing"]
        assert [binding["status"] for binding in engine["workflow_bindings"]] == expected_bindings
        assert capability["lifecycle"] == "pending"
        assert capability["safety_class"] == "read_only"
        assert capability["contract"]["side_effects"] == "none"
        assert capability["implementation_engines"] == [engine_id]


def test_engine_dependencies_and_supported_interfaces_are_validated():
    producer = engine(id="engine.core", provides=[])
    consumer = engine(id="engine.adapter", provides=[], dependencies=[
        {"id": "engine.core", "kind": "engine", "reason": "shared implementation"},
        {"id": "semantic.contract", "kind": "capability"},
    ], supported_interfaces=["python-api:v1", "cli:v1"])
    cap = capability(id="semantic.contract", implementation_engines=["engine.core"], consumer_engines=["engine.adapter"])
    assert MODULE.validate_manifest(manifest(producer, consumer, cap)) == []


def test_engine_dependencies_reject_unknown_refs_self_refs_and_duplicates():
    value = engine(id="engine.self", provides=[], dependencies=[
        {"id": "missing.engine", "kind": "engine"},
        {"id": "engine.self", "kind": "engine"},
        {"id": "missing.engine", "kind": "engine"},
    ])
    errors = MODULE.validate_manifest(manifest(value))
    assert any("unknown engine dependency" in error for error in errors)
    assert any("cannot depend on itself" in error for error in errors)
    assert any("duplicates dependency" in error for error in errors)


def test_engine_dependency_and_interface_shapes_are_checked():
    value = engine(provides=[], dependencies=[None, {"id": "bad id", "kind": "unknown"},
                                               {"id": "engine.x", "kind": "engine", "reason": " "}],
                   supported_interfaces=["ok", ""])
    errors = MODULE.validate_manifest(manifest(value))
    assert any("dependencies[0] must be an object" in error for error in errors)
    assert any("dependencies[1].id" in error for error in errors)
    assert any("dependencies[1].kind" in error for error in errors)
    assert any("reason must be a non-empty string" in error for error in errors)
    assert any("supported_interfaces must be an array of non-empty strings" in error for error in errors)


def test_json_schema_declares_typed_engine_dependencies_and_interfaces():
    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    properties = schema["$defs"]["engine"]["allOf"][1]["properties"]
    assert properties["dependencies"]["items"]["required"] == ["id", "kind"]
    assert properties["dependencies"]["items"]["properties"]["kind"]["enum"] == ["engine", "capability"]
    assert properties["supported_interfaces"]["items"]["type"] == "string"
    assert properties["supported_interfaces"]["items"]["minLength"] == 1
    assert properties["supported_interfaces"]["items"]["pattern"] == schema["$defs"]["base"]["properties"]["owner"]["pattern"]


def test_whitespace_only_supported_interfaces_are_rejected_by_validator_and_schema():
    import jsonschema

    invalid = manifest(engine(provides=[], supported_interfaces=["python-api:v1", "   "]))
    assert any("supported_interfaces must be an array of non-empty strings" in error
               for error in MODULE.validate_manifest(invalid))
    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    assert list(validator.iter_errors(invalid))
    valid = manifest(engine(provides=[], supported_interfaces=["python-api:v1", "cli:v1"]))
    assert not list(validator.iter_errors(valid))


def test_appwrite_candidate_remains_pending_and_read_only_until_integrated():
    path = ROOT / "config" / "domain-engine-manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(data) == []
    entries = {entry["id"]: entry for entry in data["entries"]}
    engine = entries["agnostic-appwrite"]
    assert engine["lifecycle"] == "pending"
    assert engine["safety_class"] == "read_only"
    assert engine["provides"] == [
        "appwrite.project.readonly-inspection",
        "appwrite.openapi.offline-discovery",
    ]
    assert [binding["status"] for binding in engine["workflow_bindings"]] == [
        "partial", "missing"
    ]
    assert engine["workflow_bindings"][0]["role"] == "validation_only"
    for capability_id in engine["provides"]:
        capability = entries[capability_id]
        assert capability["kind"] == "capability"
        assert capability["lifecycle"] == "pending"
        assert capability["safety_class"] == "read_only"
        assert capability["implementation_engines"] == ["agnostic-appwrite"]
    assert entries["appwrite.project.readonly-inspection"]["contract"]["side_effects"] == "read_only"
    assert entries["appwrite.openapi.offline-discovery"]["contract"]["side_effects"] == "none"


def test_schema_and_validator_have_nested_shape_and_unknown_property_parity():
    import copy
    import jsonschema

    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    schema_validator = jsonschema.Draft202012Validator(schema)
    canonical = json.loads((ROOT / "config" / "domain-engine-manifest.json").read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(canonical) == []
    assert not list(schema_validator.iter_errors(canonical))

    cases = []
    bad_engine = engine(provides=[], unexpected_engine_field=True)
    cases.append(manifest(bad_engine))
    bad_implementation = engine(provides=[], implementation={"entrypoint": "scripts/audit.py", "unexpected": True})
    cases.append(manifest(bad_implementation))
    bad_binding = engine(provides=[], workflow_bindings=[{"status": "planned", "unexpected": True}])
    cases.append(manifest(bad_binding))
    bad_dependency = engine(provides=[], dependencies=[{"id": "engine.core", "kind": "engine", "unexpected": True}])
    cases.append(manifest(bad_dependency))
    bad_capability = capability()
    bad_capability["contract"]["unexpected"] = True
    cases.append(manifest(bad_capability))
    malformed_contract = capability(contract={
        "inputs": [{"name": "not-a-string"}],
        "outputs": ["ok"],
        "errors": ["bad"],
        "side_effects": "none",
    })
    cases.append(manifest(malformed_contract))
    bad_capability_field = capability(unexpected_capability_field=True)
    cases.append(manifest(bad_capability_field))

    for candidate in cases:
        assert MODULE.validate_manifest(candidate), candidate
        assert list(schema_validator.iter_errors(candidate)), candidate


def test_schema_and_validator_agree_on_operational_binding_and_all_capability_item_shapes():
    import jsonschema

    schema = json.loads((ROOT / "schemas" / "domain-engine-manifest.schema.json").read_text(encoding="utf-8"))
    schema_validator = jsonschema.Draft202012Validator(schema)

    complete_operational = manifest(engine(
        lifecycle="operational",
        provides=[],
        implementation={"entrypoint": "scripts/audit.py", "scope": "read-only audit"},
        workflow_bindings=[{
            "status": "operational",
            "workflow_file": ".github/workflows/audit.yml",
            "invocation": "python3 scripts/audit.py --check",
            "verification": "assert exact-head evidence exists",
        }],
    ))
    assert MODULE.validate_manifest(complete_operational) == []
    assert not list(schema_validator.iter_errors(complete_operational))

    for field in ("inputs", "outputs", "errors"):
        invalid = capability()
        invalid["contract"][field] = [{"malformed": "item"}]
        candidate = manifest(invalid)
        assert MODULE.validate_manifest(candidate), field
        assert list(schema_validator.iter_errors(candidate)), field

        whitespace = capability()
        whitespace["contract"][field] = ["   "]
        candidate = manifest(whitespace)
        assert MODULE.validate_manifest(candidate), field
        assert list(schema_validator.iter_errors(candidate)), field

def test_agnostic_git_repo_installer_candidate_is_pending_and_not_operational():
    path = ROOT / "config" / "domain-engine-manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(data) == []
    entries = {entry["id"]: entry for entry in data["entries"]}
    engine = entries["agnostic-git-repo-installer"]
    capability = entries["installation.plan-and-adapter-contract"]
    assert engine["kind"] == "engine"
    assert engine["lifecycle"] == "pending"
    assert engine["safety_class"] == "planned_mutation"
    assert engine["provides"] == ["installation.plan-and-adapter-contract"]
    assert [binding["status"] for binding in engine["workflow_bindings"]] == ["missing"]
    assert "implementation" not in engine
    assert capability["kind"] == "capability"
    assert capability["lifecycle"] == "pending"
    assert capability["safety_class"] == "planned_mutation"
    assert capability["contract"]["side_effects"] == "declared"
    assert capability["implementation_engines"] == ["agnostic-git-repo-installer"]


def test_agnostic_independent_review_engine_is_pending_and_read_only():
    path = ROOT / "config" / "domain-engine-manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(data) == []
    entries = {entry["id"]: entry for entry in data["entries"]}
    engine = entries["agnostic-independent-review"]
    capability = entries["review.independence-and-evidence"]
    assert engine["lifecycle"] == "pending"
    assert engine["safety_class"] == "read_only"
    assert engine["provides"] == ["review.independence-and-evidence"]
    assert [binding["status"] for binding in engine["workflow_bindings"]] == ["partial", "missing"]
    assert engine["workflow_bindings"][0]["workflow_file"] == ".github/workflows/validate-config.yml"
    assert engine["workflow_bindings"][0]["role"] == "validation_only"
    assert engine["workflow_bindings"][1]["status"] == "missing"
    assert engine["implementation"]["entrypoint"] == "scripts/independent_review.py"
    assert capability["lifecycle"] == "pending"
    assert capability["safety_class"] == "read_only"
    assert capability["contract"]["side_effects"] == "none"
    assert capability["implementation_engines"] == ["agnostic-independent-review"]
    assert any("self-review" in item.lower() for item in capability["contract"]["errors"])
    assert any("#1011" in item for item in capability["contract"]["inputs"])
    assert any("no merge" in item.lower() for item in capability["contract"]["outputs"])



def test_current_disposition_candidate_remains_pending_read_only_and_non_authorizing():
    path = ROOT / "config" / "domain-engine-manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(data) == []
    entries = {entry["id"]: entry for entry in data["entries"]}
    engine = entries["agnostic-current-disposition-engine"]
    capability = entries["fsa.subject.current-disposition"]
    assert engine["lifecycle"] == "pending"
    assert engine["safety_class"] == "read_only"
    assert engine["provides"] == ["fsa.subject.current-disposition"]
    assert engine["workflow_bindings"][0]["status"] == "missing"
    assert capability["lifecycle"] == "pending"
    assert capability["safety_class"] == "read_only"
    assert capability["contract"]["side_effects"] == "none"
    assert capability["implementation_engines"] == [engine["id"]]
    assert "authorization" in " ".join(capability["contract"]["outputs"])

def test_three_governance_evidence_engine_candidates_remain_pending_and_unbound():
    path = ROOT / "config" / "domain-engine-manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(data) == []
    entries = {entry["id"]: entry for entry in data["entries"]}
    pairs = (
        ("agnostic-pr-mr-preservation", "git.pr-mr.preservation", "FSA #1852"),
        ("agnostic-merged-revision-verification", "git.merged-revision.verification", "FSA #1853"),
        ("agnostic-governance-exception-management", "governance.exception-management", "FSA #1854"),
    )
    for engine_id, capability_id, owner_prefix in pairs:
        engine = entries[engine_id]
        capability = entries[capability_id]
        assert engine["kind"] == "engine"
        assert engine["lifecycle"] == "pending"
        assert engine["safety_class"] == "read_only"
        assert engine["provides"] == [capability_id]
        assert engine["owner"].startswith(owner_prefix)
        assert [binding["status"] for binding in engine["workflow_bindings"]] == ["missing"]
        assert "implementation" not in engine
        assert capability["kind"] == "capability"
        assert capability["lifecycle"] == "pending"
        assert capability["safety_class"] == "read_only"
        assert capability["contract"]["side_effects"] == "none"
        assert capability["implementation_engines"] == [engine_id]
        assert capability["contract"]["inputs"]
        assert capability["contract"]["outputs"]
        assert capability["contract"]["errors"]


def test_claim_calibration_is_registered_pending_with_partial_real_workflow_bindings():
    path = ROOT / "config" / "domain-engine-manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert MODULE.validate_manifest(data) == []
    entries = {entry["id"]: entry for entry in data["entries"]}
    engine = entries["claim-calibration"]
    capability = entries["reporting.claim-calibration"]
    assert engine["lifecycle"] == "pending"
    assert engine["safety_class"] == "read_only"
    assert engine["implementation"]["entrypoint"] == "scripts/claim_calibration.py"
    bindings = {item["workflow_file"]: item for item in engine["workflow_bindings"]}
    assert set(bindings) == {
        ".github/workflows/claim-calibration.yml",
        ".github/workflows/xnulinux-evidence-gate.yml",
    }
    assert all(item["status"] == "partial" for item in bindings.values())
    assert bindings[".github/workflows/claim-calibration.yml"]["role"] == "reusable_evaluator"
    assert bindings[".github/workflows/xnulinux-evidence-gate.yml"]["role"] == "evidence_producer_caller"
    assert all(item["invocation"].strip() and item["verification"].strip() for item in bindings.values())
    assert capability["lifecycle"] == "pending"
    assert capability["safety_class"] == "read_only"
    assert capability["contract"]["side_effects"] == "none"


def test_claim_calibration_manifest_bindings_match_real_read_only_workflow_handoff():
    reusable_path = ROOT / ".github" / "workflows" / "claim-calibration.yml"
    caller_path = ROOT / ".github" / "workflows" / "xnulinux-evidence-gate.yml"
    assert reusable_path.is_file()
    assert caller_path.is_file()
    reusable = reusable_path.read_text(encoding="utf-8")
    caller = caller_path.read_text(encoding="utf-8")
    assert "workflow_call:" in reusable
    assert "permissions:" in reusable
    assert "contents: read" in reusable
    assert "name: claim-calibration-report" in reusable
    assert "retention-days: 7" in reusable
    assert "uses: ./.github/workflows/claim-calibration.yml" in caller
    assert "payload_json: ${{ needs.collect-and-reconcile.outputs.claim_payload }}" in caller
    assert "claim_payload: ${{ steps.claim-payload.outputs.payload }}" in caller
    assert "900 * 1024" in caller
    assert "if: github.event_name == 'workflow_dispatch'" in caller
    assert "workflow_dispatch" in caller
    assert "secrets." not in reusable


def test_dispatch_connection_qualification_is_registered_as_pending_offline_subsystem():
    data = json.loads((ROOT / "config" / "domain-engine-manifest.json").read_text(encoding="utf-8"))
    entries = {entry["id"]: entry for entry in data["entries"]}
    engine = entries["agnostic-git-platform-dispatch-connection"]
    capability = entries["git-platform.dispatch-connection-qualification"]
    assert engine["kind"] == "engine"
    assert engine["lifecycle"] == "pending"
    assert engine["implementation"]["entrypoint"] == "scripts/dispatch_connection_qualification.py"
    assert engine["provides"] == [capability["id"]]
    assert engine["workflow_bindings"][0]["status"] == "partial"
    assert engine["workflow_bindings"][0]["role"] == "validation_only"
    assert any(binding["status"] == "missing" for binding in engine["workflow_bindings"])
    assert capability["kind"] == "capability"
    assert capability["lifecycle"] == "partial"
    assert capability["contract"]["side_effects"] == "none"
    assert capability["contract"]["outputs"][-1] == "Explicit execution_authorized=false and dispatch_executed=false"
    assert capability["implementation_engines"] == [engine["id"]]
