import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts" / "integration_sequence.py"
spec = importlib.util.spec_from_file_location("integration_sequence", MODULE)
seq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seq)


def component(cid, dependencies=(), *, state="ready", revision=None, contracts=None, requires=None):
    revision = revision or (cid[0] * 40)
    readiness = {"state": state}
    if state == "ready":
        readiness.update({"source_revision": revision, "evidence_refs": [f"evidence:{cid}:1"]})
    return {
        "id": cid, "revision": revision, "dependencies": list(dependencies),
        "contract_versions": contracts or {}, "requires_contracts": requires or {},
        "readiness": readiness,
    }


def document(components=None):
    return {"schema_version": "1.0", "policy_revision": "policy-sha-123",
            "components": components or [
                component("core", contracts={"provider-api": "2.0"}),
                component("adapter", ["core"], requires={"provider-api": "2.0"}),
                component("ui", ["core"]),
            ]}


def test_builds_deterministic_topological_waves_and_identity():
    first = seq.build_plan(document())
    assert first["status"] == "ready_to_validate"
    assert first["waves"] == [["core"], ["adapter", "ui"]]
    assert first == seq.build_plan(document())
    assert seq.validate_plan_identity(first)


def test_component_input_order_does_not_change_plan():
    data = document()
    data["components"].reverse()
    assert seq.build_plan(data) == seq.build_plan(document())


def test_missing_dependency_blocks_plan():
    result = seq.build_plan(document([component("core", ["absent"])]))
    assert result["status"] == "blocked"
    assert any("missing dependency absent" in item for item in result["blockers"])


def test_cycle_blocks_plan_without_inventing_order():
    result = seq.build_plan(document([component("a", ["b"]), component("b", ["a"])]))
    assert result["status"] == "blocked"
    assert any("dependency cycle" in item for item in result["blockers"])


def test_contract_version_mismatch_blocks_plan():
    result = seq.build_plan(document([component("provider", contracts={"api": "1"}),
                                                component("adapter", ["provider"], requires={"api": "2"})]))
    assert result["status"] == "blocked"
    assert any("requires exactly 2" in item for item in result["blockers"])


def test_dependency_contract_mismatch_blocks_plan():
    result = seq.build_plan(document([
        component("provider", contracts={"api": "1.0"}),
        component("consumer", ["provider"], requires={"api": "2.0"}),
    ]))
    assert result["status"] == "blocked"
    assert any("dependency contract api requires exactly 2.0" in item for item in result["blockers"])


def test_conflicting_dependency_contract_versions_block_plan():
    result = seq.build_plan(document([
        component("provider-a", contracts={"api": "2.0"}),
        component("provider-b", contracts={"api": "3.0"}),
        component("consumer", ["provider-a", "provider-b"], requires={"api": "2.0"}),
    ]))
    assert result["status"] == "blocked"
    assert any("found 2.0, 3.0" in item for item in result["blockers"])


def test_unknown_readiness_blocks_plan():
    assert seq.build_plan(document([component("core", state="unknown")]))["status"] == "blocked"


def test_blocked_readiness_blocks_plan():
    assert seq.build_plan(document([component("core", state="blocked")]))["status"] == "blocked"


def test_ready_evidence_must_pin_exact_component_revision():
    item = component("core")
    item["readiness"]["source_revision"] = "wrong-revision"
    result = seq.build_plan(document([item]))
    assert result["status"] == "blocked"
    assert any("exact source_revision" in item for item in result["blockers"])


def test_duplicate_component_ids_block_plan():
    result = seq.build_plan(document([component("core"), component("core")]))
    assert result["status"] == "blocked"
    assert any("duplicate component id" in item for item in result["blockers"])


def test_duplicate_dependencies_block_plan():
    result = seq.build_plan(document([component("core"), component("ui", ["core", "core"])]))
    assert result["status"] == "blocked"


def test_invalid_document_fails_closed():
    result = seq.build_plan({"schema_version": "2.0", "components": []})
    assert result["status"] == "blocked"
    assert result["plan_digest"] is None


def test_plan_identity_detects_tampering():
    result = seq.build_plan(document())
    result["waves"].append(["unregistered"])
    assert not seq.validate_plan_identity(result)


def test_lifecycle_domains_are_not_conflated_or_activated():
    result = seq.build_plan(document())
    assert set(result["lifecycle_gates"]) == {
        "source_integration", "runtime_deployment", "workflow_activation",
        "writer_activation", "downstream_propagation",
    }
    assert set(result["lifecycle_gates"].values()) == {"not_started"}
    assert result["execution"] == "not_performed"
    assert result["authorization"] == "not_requested"
