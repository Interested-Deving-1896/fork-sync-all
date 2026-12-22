"""Offline tests for reproducible source consumption and source-tree assembly."""
import json
from conftest import run_validator


def lock_fixture():
    return {
        "schema_version": "1.0",
        "lock_id": "test-lock",
        "sources": [
            {
                "source_id": "runtime-a", "vcs": "git",
                "url": "https://github.com/example/runtime-a.git",
                "ref": "refs/heads/main",
                "commit": "0123456789abcdef0123456789abcdef01234567",
                "source_digest": "sha256:" + "a" * 64,
                "license_status": "review_required"
            },
            {
                "source_id": "library-b", "vcs": "git",
                "url": "https://gitlab.com/example/library-b.git",
                "ref": "refs/tags/v1",
                "commit": "abcdef0123456789abcdef0123456789abcdef01",
                "source_digest": "sha256:" + "b" * 64,
                "license_status": "identified",
                "license_expression": "MIT"
            }
        ]
    }


def assembly_fixture():
    return {
        "schema_version": "1.0",
        "assembly_id": "test-assembly",
        "target": {
            "repository": "org/monorepo", "branch": "fsa/test",
            "layout_contract": "fsa-managed"
        },
        "conflict_policy": "reject",
        "entries": [
            {
                "source_id": "runtime-a", "destination": "components/runtime",
                "order": 10, "integration_mode": "snapshot",
                "include": ["**"], "exclude": [".git/**"]
            },
            {
                "source_id": "library-b", "destination": "components/library",
                "order": 20, "integration_mode": "subtree"
            }
        ]
    }


def write_json(tmp_path, name, value):
    path = tmp_path / name
    path.write_text(json.dumps(value))
    return str(path)


def run_consume(tmp_path, lock):
    return run_validator("source-pipeline.py", "consume", write_json(tmp_path, "lock.json", lock))


def run_assemble(tmp_path, lock, assembly):
    return run_validator(
        "source-pipeline.py", "assemble",
        write_json(tmp_path, "lock.json", lock),
        write_json(tmp_path, "assembly.json", assembly)
    )


def test_consumption_plan_is_deterministic_and_non_mutating(tmp_path):
    lock = lock_fixture()
    code, output = run_consume(tmp_path, lock)
    assert code == 0
    plan = json.loads(output)
    assert plan["engine"] == "agnostic-reproducible-source-consumption"
    assert plan["network_accessed"] is False
    assert plan["mutation_enabled"] is False
    assert [s["source_id"] for s in plan["sources"]] == ["library-b", "runtime-a"]


def test_consumption_rejects_moving_ref_without_full_commit(tmp_path):
    lock = lock_fixture()
    lock["sources"][0]["commit"] = "main"
    code, output = run_consume(tmp_path, lock)
    assert code == 1 and "immutable Git object ID" in output


def test_consumption_rejects_missing_source_digest(tmp_path):
    lock = lock_fixture()
    del lock["sources"][0]["source_digest"]
    code, output = run_consume(tmp_path, lock)
    assert code == 1 and "source_digest" in output


def test_consumption_rejects_raw_credentials(tmp_path):
    lock = lock_fixture()
    lock["sources"][0]["token"] = "never-store"
    code, output = run_consume(tmp_path, lock)
    assert code == 1 and "raw credentials are forbidden" in output


def test_consumption_rejects_duplicate_source_ids(tmp_path):
    lock = lock_fixture()
    lock["sources"][1]["source_id"] = "runtime-a"
    code, output = run_consume(tmp_path, lock)
    assert code == 1 and "duplicate source_id" in output


def test_assembly_plan_orders_sources_and_stays_non_mutating(tmp_path):
    code, output = run_assemble(tmp_path, lock_fixture(), assembly_fixture())
    assert code == 0
    plan = json.loads(output)
    assert plan["engine"] == "agnostic-source-tree-assembly"
    assert plan["execution_enabled"] is False
    assert plan["repository_writes_enabled"] is False
    assert [e["source_id"] for e in plan["entries"]] == ["runtime-a", "library-b"]


def test_assembly_rejects_unlocked_source(tmp_path):
    assembly = assembly_fixture()
    assembly["entries"][0]["source_id"] = "not-locked"
    code, output = run_assemble(tmp_path, lock_fixture(), assembly)
    assert code == 1 and "not present in the source lock" in output


def test_assembly_rejects_destination_collision(tmp_path):
    assembly = assembly_fixture()
    assembly["entries"][1]["destination"] = assembly["entries"][0]["destination"]
    code, output = run_assemble(tmp_path, lock_fixture(), assembly)
    assert code == 1 and "destination collision" in output


def test_assembly_rejects_path_traversal(tmp_path):
    assembly = assembly_fixture()
    assembly["entries"][0]["destination"] = "../outside"
    code, output = run_assemble(tmp_path, lock_fixture(), assembly)
    assert code == 1 and "safe relative path" in output


def test_assembly_rejects_duplicate_order(tmp_path):
    assembly = assembly_fixture()
    assembly["entries"][1]["order"] = assembly["entries"][0]["order"]
    code, output = run_assemble(tmp_path, lock_fixture(), assembly)
    assert code == 1 and "duplicate assembly order" in output


def test_assembly_rejects_overlay_without_base(tmp_path):
    assembly = assembly_fixture()
    assembly["entries"][0]["integration_mode"] = "overlay"
    code, output = run_assemble(tmp_path, lock_fixture(), assembly)
    assert code == 1 and "overlay_on is required" in output


def test_assembly_rejects_missing_lock_file(tmp_path):
    missing = str(tmp_path / "missing.json")
    code, output = run_validator("source-pipeline.py", "consume", missing)
    assert code == 2 and "cannot read source lock" in output


def test_assembly_rejects_nested_destination_overlap(tmp_path):
    assembly = assembly_fixture()
    assembly["entries"][1]["destination"] = "components/runtime/vendor"
    code, output = run_assemble(tmp_path, lock_fixture(), assembly)
    assert code == 1 and "destination collision or overlap" in output


def test_assembly_allows_explicit_ordered_overlay(tmp_path):
    assembly = assembly_fixture()
    assembly["entries"][1].update({
        "destination": assembly["entries"][0]["destination"],
        "integration_mode": "overlay",
        "overlay_on": "runtime-a"
    })
    code, output = run_assemble(tmp_path, lock_fixture(), assembly)
    assert code == 0
    plan = json.loads(output)
    assert plan["entries"][1]["integration_mode"] == "overlay"


def test_assembly_rejects_self_overlay(tmp_path):
    assembly = assembly_fixture()
    assembly["entries"][0].update({
        "integration_mode": "overlay",
        "overlay_on": "runtime-a"
    })
    code, output = run_assemble(tmp_path, lock_fixture(), assembly)
    assert code == 1 and "cannot refer to the overlay source itself" in output


def test_assembly_rejects_unhashable_source_id_without_crashing(tmp_path):
    assembly = assembly_fixture()
    assembly["entries"][0]["source_id"] = ["runtime-a"]
    code, output = run_assemble(tmp_path, lock_fixture(), assembly)
    assert code == 1 and "not present in the source lock" in output


def test_consumption_rejects_unhashable_license_status_without_crashing(tmp_path):
    lock = lock_fixture()
    lock["sources"][0]["license_status"] = {"state": "identified"}
    code, output = run_consume(tmp_path, lock)
    assert code == 1 and "license_status" in output


def test_consumption_allows_explicit_repository_root_subdirectory(tmp_path):
    lock = lock_fixture()
    lock["sources"][0]["subdirectory"] = "."
    code, output = run_consume(tmp_path, lock)
    assert code == 0
