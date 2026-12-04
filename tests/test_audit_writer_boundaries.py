"""Contract tests for the read-only writer candidate inventory."""
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit-writer-boundaries.py"

def run_scan(root: Path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        check=False, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)

def test_detects_provider_writer_candidates_with_line_and_blob_provenance(tmp_path):
    source = tmp_path / "scripts" / "writer.sh"
    source.parent.mkdir()
    source.write_text(
        "# harmless comment\n"
        "gh api repos/acme/demo/actions/workflows/build.yml/dispatches -X POST\n"
        "git push origin HEAD\n"
    )
    report = run_scan(tmp_path)
    assert report["finding_count"] == 3
    assert report["repository_revision"] is None
    assert report["inventory_complete"] is False
    assert report["authorization_conclusion"] == "none"
    assert [item["line"] for item in report["findings"]] == [2, 2, 3]
    assert {item["rule"] for item in report["findings"]} == {
        "github-cli-write", "git-push", "provider-endpoint-write"
    }
    for item in report["findings"]:
        assert item["path"] == "scripts/writer.sh"
        assert item["authorization_coverage"] == "unverified"
        assert item["readback_verification"] == "unverified"
        assert item["content_sha256"]

def test_detects_http_and_sdk_candidates(tmp_path):
    source = tmp_path / "service.py"
    source.write_text(
        "requests.post(url, json=payload)\n"
        "client.repositories.create(name='demo')\n"
        "urllib.request.Request(url, data=body, method='PATCH')\n"
    )
    report = run_scan(tmp_path)
    rules = {item["rule"] for item in report["findings"]}
    assert "python-http-client-write" in rules
    assert "provider-sdk-write" in rules
    assert "python-urllib-write" in rules

def test_report_discloses_static_scan_limitations(tmp_path):
    (tmp_path / "workflow.yml").write_text(
        "jobs:\n  deploy:\n    steps:\n      - run: curl -X DELETE https://example.invalid/resource\n"
    )
    report = run_scan(tmp_path)
    assert report["finding_count"] == 1
    assert any("Dynamic code" in item for item in report["limitations"])
    assert any("not proof" in item for item in report["limitations"])
    assert report["inventory_complete"] is False

def test_excluded_vendor_tree_is_not_scanned(tmp_path):
    vendor = tmp_path / "vendor"
    vendor.mkdir()
    (vendor / "write.sh").write_text("git push origin HEAD\n")
    report = run_scan(tmp_path)
    assert report["scanned_file_count"] == 0
    assert report["finding_count"] == 0
