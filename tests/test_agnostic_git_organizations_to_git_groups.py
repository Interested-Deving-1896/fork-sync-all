from __future__ import annotations
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("orgs_to_groups", ROOT / "scripts" / "agnostic_git_organizations_to_git_groups.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def fixture():
    import json
    return json.loads((ROOT / "tests" / "fixtures" / "org-group-mapping-valid.json").read_text())


def test_directional_engine_uses_shared_contract_and_github_source_identity():
    report = MODULE.run(fixture())
    assert report["direction"] == "github_to_gitlab"
    assert report["status"] == "unverified"
    assert report["results"][0]["status"] == "matched_unverified"
    assert report["results"][0]["source_identity"]["id"] == 10001
    assert report["results"][0]["target_identity"]["id"] == 20001


def test_directional_engine_never_creates_group_or_syncs_permissions():
    report = MODULE.run(fixture())
    assert report["provider_mutations"] == 0
    assert report["member_or_permission_sync"] is False
    assert report["results"][0]["action"] == "none"
