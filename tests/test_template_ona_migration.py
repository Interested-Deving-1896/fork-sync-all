"""Regression tests for retiring the legacy Ona automation template fan-out."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_legacy_ona_automation_template_is_not_in_any_consumer_profile():
    manifest = yaml.safe_load((ROOT / "config/template-manifest.yml").read_text(encoding="utf-8"))
    includes = [
        entry
        for profile in (manifest.get("profiles") or {}).values()
        for entry in (profile.get("include") or [])
    ]
    legacy = ".devcontainer/automations.template.yaml"
    assert not any(legacy in entry for entry in includes)


def test_provider_neutral_devcontainer_template_remains_in_a_profile():
    manifest = yaml.safe_load((ROOT / "config/template-manifest.yml").read_text(encoding="utf-8"))
    includes = [
        entry
        for profile in (manifest.get("profiles") or {}).values()
        for entry in (profile.get("include") or [])
    ]
    assert any(".devcontainer/devcontainer.template.json" in entry for entry in includes)


def test_legacy_source_is_retained_but_not_deleted():
    assert (ROOT / ".devcontainer/automations.template.yaml").is_file()
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "it is no longer included in" in agents
    assert "Existing consumer `.ona/automations.yaml` files" in agents


def test_manifest_only_policy_change_is_not_a_push_propagation_trigger():
    workflow = (ROOT / ".github/workflows/sync-template.yml").read_text(encoding="utf-8")
    assert "      - 'config/template-manifest.yml'" not in workflow
