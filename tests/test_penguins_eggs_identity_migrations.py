"""Regression tests for the Penguins-Eggs identity and offline migration package."""
import json
from pathlib import Path

from conftest import run_validator

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "config" / "penguins-eggs-repository-identity.json"
SCHEMA_PATH = ROOT / "schema" / "penguins-eggs-repository-identity.schema.json"
MIGRATION_ROOT = ROOT / "migration" / "penguins-eggs"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_identity_registry_uses_unique_immutable_ids_and_distinct_roles():
    registry = load_json(REGISTRY_PATH)
    schema = load_json(SCHEMA_PATH)
    repositories = [
        registry["control_plane"],
        *registry["generation_backends"],
        *registry["code_sources"],
        *registry["distribution_feeds"],
    ]
    ids = [item["repository_id"] for item in repositories]
    assert len(ids) == len(set(ids))
    assert all(item.isdigit() for item in ids)
    assert all(len(item["observed_head"]) in (40, 64) for item in repositories)
    assert {item["generation"] for item in registry["generation_backends"]} == {"legacy", "next"}
    assert {item["role"] for item in registry["distribution_feeds"]} == {
        "native_package_distribution",
        "ubuntu_ppa_distribution",
    }
    assert registry["policy"]["rename_execution_enabled"] is False
    assert registry["policy"]["documentation_write_enabled"] is False
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert "gitObjectId" in schema["$defs"]


def test_both_rename_manifests_produce_non_executable_plans():
    paths = [
        MIGRATION_ROOT / "rename" / "legacy-penguins-eggs-to-legacy.json",
        MIGRATION_ROOT / "rename" / "next-oa-tools-to-penguins-eggs.json",
    ]
    plans = []
    for path in paths:
        code, output = run_validator("repository-rename-plan.py", str(path))
        assert code == 0, output
        plan = json.loads(output)
        assert plan["dry_run"] is True
        assert plan["execution_enabled"] is False
        assert plan["provider_calls_performed"] == 0
        assert plan["provider_writes_performed"] == 0
        plans.append(plan)
    assert plans[0]["source"]["name"] == plans[1]["target"]["name"] == "penguins-eggs"
    assert plans[0]["target"]["name"] == "penguins-eggs-legacy"


def test_readme_migration_manifests_are_read_only_and_scoped(tmp_path):
    for name in ("legacy-docs-migration.json", "next-docs-migration.json"):
        manifest = MIGRATION_ROOT / "docs" / name
        root = tmp_path / name.removesuffix(".json")
        root.mkdir()
        original = "See the current repository link in the README.\\n"
        readme = root / "README.md"
        readme.write_text(original, encoding="utf-8")
        code, output = run_validator(
            "docs-migration-plan.py", str(manifest), "--root", str(root)
        )
        assert code == 0, output
        plan = json.loads(output)
        assert plan["dry_run"] is True
        assert plan["execution_enabled"] is False
        assert plan["files_scanned"] == 1
        assert plan["preservation"]["writes_performed"] == 0
        assert readme.read_text(encoding="utf-8") == original
