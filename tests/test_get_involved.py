"""Offline tests for the Get Involved catalog and discovery core."""
from __future__ import annotations
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from get_involved import discover, validate_catalog  # noqa: E402

def sample():
    return {"schema_version": 1, "projects": [{
        "id": "demo", "name": "Demo", "provider": "github",
        "url": "https://github.com/example/demo",
        "opportunities": [{
            "id": "docs", "mode": "documentation", "title": "Docs",
            "url": "https://github.com/example/demo/blob/main/CONTRIBUTING.md",
            "status": "open", "freshness": "current", "completeness": "complete",
            "observed_at": "2026-11-25T00:00:00Z", "source_revision": "abc123",
            "skills": ["writing"], "prerequisites": []
        }]
    }]}

def test_valid_catalog_and_discovery_are_deterministic():
    catalog = sample()
    assert validate_catalog(catalog) == []
    assert [row["id"] for row in discover(catalog)] == ["docs"]
    assert [row["id"] for row in discover(catalog, mode="documentation")] == ["docs"]

def test_unknown_stale_partial_and_closed_are_not_advertised_as_open():
    catalog = sample()
    catalog["projects"][0]["opportunities"][0].update(status="unknown", freshness="stale", completeness="partial")
    assert discover(catalog) == []
    assert len(discover(catalog, include_unavailable=True)) == 1

def test_current_requires_revision_and_https_urls():
    catalog = sample()
    item = catalog["projects"][0]["opportunities"][0]
    item["source_revision"] = ""
    item["url"] = "http://example.com/task"
    errors = validate_catalog(catalog)
    assert any("source_revision is required" in error for error in errors)
    assert any("absolute HTTPS URL" in error for error in errors)

def test_duplicate_project_and_opportunity_ids_are_rejected():
    catalog = sample()
    duplicate = dict(catalog["projects"][0])
    duplicate["opportunities"] = [dict(catalog["projects"][0]["opportunities"][0])]
    catalog["projects"].append(duplicate)
    errors = validate_catalog(catalog)
    assert "duplicate project id: demo" in errors
    assert "duplicate opportunity id: docs" in errors

def test_malformed_evidence_timestamp_is_rejected():
    catalog = sample()
    catalog["projects"][0]["opportunities"][0]["observed_at"] = "yesterday"
    assert any("ISO-8601" in error for error in validate_catalog(catalog))

def test_cli_validate_and_discover_use_only_local_fixture(tmp_path: Path):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(sample()), encoding="utf-8")
    validate = subprocess.run([sys.executable, str(ROOT / "scripts/get-involved.py"), "validate", "--input", str(path)], cwd=ROOT, capture_output=True, text=True, check=False)
    assert validate.returncode == 0, validate.stderr
    result = subprocess.run([sys.executable, str(ROOT / "scripts/get-involved.py"), "discover", "--input", str(path)], cwd=ROOT, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)[0]["id"] == "docs"

def test_checked_in_catalog_is_valid_and_does_not_claim_an_open_task():
    from get_involved import load_catalog

    catalog = load_catalog(ROOT / "config" / "get-involved.json")
    assert len(catalog["projects"]) == 1
    assert discover(catalog) == []
    assert discover(catalog, include_unavailable=True)[0]["status"] == "not_listed"
