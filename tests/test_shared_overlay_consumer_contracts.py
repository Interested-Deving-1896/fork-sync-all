"""Cross-consumer contract fixtures for the canonical Base-Overlay engine."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "shared-overlay-consumers"


def load_fixture(family):
    payload = json.loads((FIXTURES / f"{family}.json").read_text(encoding="utf-8"))
    assert payload["fixture_schema_version"] == 1
    source = payload["source"]
    assert source["repository"].endswith("/" + family)
    assert source["path"] == "overlays/manifest.json"
    assert len(source["blob_sha"]) in {40, 64}
    assert all(char in "0123456789abcdef" for char in source["blob_sha"])
    return payload["manifest"]


def test_all_consumer_fixtures_share_fail_closed_contract():
    for family in ("xnulinux", "ntlinux", "gkilinux"):
        manifest = load_fixture(family)
        policy = manifest["overlay_policy"]
        assert manifest["contract_version"] == 1
        assert manifest["engine"] == "shared-overlay-engine"
        assert manifest["family"] == family
        assert policy["inheritance"] == "base_contract_only"
        assert policy["kernel_and_binary_sharing"] is False
        assert policy["unknown_capabilities"] == "fail_closed"
        assert all(item.get("isolated_artifacts", True) for item in manifest["overlays"])


def test_xnulinux_targets_remain_separate_and_unvalidated_where_unproven():
    manifest = load_fixture("xnulinux")
    overlays = {item["id"]: item for item in manifest["overlays"]}
    assert set(overlays) == {"macos", "ios", "ipados"}
    assert overlays["macos"]["status"] == "existing_project_target"
    for target in ("ios", "ipados"):
        assert overlays[target]["status"] == "design_only"
        assert overlays[target]["validation"] == "not_run"


def test_ntlinux_targets_remain_separate():
    manifest = load_fixture("ntlinux")
    overlays = {item["id"]: item for item in manifest["overlays"]}
    assert set(overlays) == {"windows", "reactos", "libernt"}
    assert all(item["validation"] == "not_run" for item in overlays.values())


def test_gkilinux_unresolved_base_pin_does_not_create_fabricated_overlays():
    manifest = load_fixture("gkilinux")
    assert manifest["status"] == "inventory_pending"
    assert manifest["base"]["source"]["revision"] is None
    assert manifest["base"]["source"]["pin_status"] == "unresolved"
    assert manifest["overlays"] == []
    assert manifest["overlay_policy"]["artifact_isolation"] is True
    assert manifest["overlay_policy"]["target_validation_required"] is True


def test_fixture_provenance_is_explicit_and_reviewable():
    for family in ("xnulinux", "ntlinux", "gkilinux"):
        payload = json.loads((FIXTURES / f"{family}.json").read_text(encoding="utf-8"))
        source = payload["source"]
        assert source["pull_request"] > 0
        assert source["branch"]
        assert source["purpose"].startswith("Pinned review snapshot")
