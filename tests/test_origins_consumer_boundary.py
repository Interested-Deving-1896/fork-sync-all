"""Regression tests for the FSA/BDFS Origins propagation boundary."""
import re
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_origins_inventory_schema_and_validator_workflow_are_globally_excluded():
    script = (ROOT / "scripts/sync-template.sh").read_text(encoding="utf-8")
    match = re.search(r"EXCLUDED_PATHS=\(\s*(.*?)\n\)", script, re.S)
    assert match, "sync-template.sh must expose its global EXCLUDED_PATHS array"
    excluded = set(re.findall(r'^\s*"([^"]+)"', match.group(1), re.M))
    assert {
        "config/origins-source-manifest.json",
        "schemas/origins-source-manifest.schema.json",
        ".github/workflows/validate-origins-source-manifest.yml",
    } <= excluded


def test_bdfs_consumer_remains_in_infra_core_profile_without_origins_overrides():
    consumers = yaml.safe_load(
        (ROOT / "config/template-consumers.yml").read_text(encoding="utf-8")
    )
    bdfs = next(
        item for item in consumers["consumers"]
        if item["name"] == "btrfs-dwarfs-framework"
    )
    assert bdfs["profile"] == "infra-core"
    assert "include_paths" not in bdfs or not {
        "config/origins-source-manifest.json",
        "schemas/origins-source-manifest.schema.json",
        ".github/workflows/validate-origins-source-manifest.yml",
    }.intersection(bdfs.get("include_paths", []))


def test_fsa_specific_api_routes_remain_globally_excluded():
    script = (ROOT / "scripts/sync-template.sh").read_text(encoding="utf-8")
    for path in (
        "fsa-api/core",
        "fsa-api/config/fsa-routes.yml",
        "fsa-api/config/fsa-toggles.yml",
    ):
        assert f'"{path}"' in script
