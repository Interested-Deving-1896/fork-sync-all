"""Tests for the offline, evidence-conservative three-way snapshot auditor."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "fsa-three-way-audit.py"


def snapshot(role, digit):
    return {
        "role": role, "status": "captured", "ref": "main",
        "commit_sha": digit * 40, "tree_sha": digit * 40,
        "evidence_sources": ["fixture"], "complete": True,
        "history_shallow": False, "history_rewritten": False,
    }


def manifest():
    return {
        "schema_version": "1.0.0",
        "repository": {"platform": "github", "host": "github.com",
                       "immutable_id": "12345", "canonical_name": "org/repo"},
        "audit_cutoff": "2026-12-25T00:00:00Z",
        "snapshots": {
            "pre_template": snapshot("pre_template", "1"),
            "post_first_template_run": snapshot("post_first_template_run", "2"),
            "current_live": snapshot("current_live", "3"),
        },
        "comparisons": {}, "path_dispositions": [],
    }


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def run(tmp_path, doc, trees):
    m = write_json(tmp_path / "manifest.json", doc)
    args = [sys.executable, str(SCRIPT), str(m)]
    for role, tree in zip(("pre-template", "post-first-template-run", "current-live"), trees):
        if tree is not None:
            args.extend(["--" + role, str(write_json(tmp_path / (role + ".json"), tree))])
    return subprocess.run(args, text=True, capture_output=True)


def test_reports_three_pairwise_diffs_and_unknown_ownership(tmp_path):
    trees = [
        {"entries": {"keep.txt": {"blob_sha": "a", "mode": "100644"}}},
        {"entries": {"keep.txt": {"blob_sha": "a", "mode": "100644"},
                     "added.txt": {"blob_sha": "b", "mode": "100644"}}},
        {"entries": {"keep.txt": {"blob_sha": "c", "mode": "100644"},
                     "added.txt": {"blob_sha": "b", "mode": "100644"}}},
    ]
    result = run(tmp_path, manifest(), trees)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["comparisons"]["pre_to_post"]["added"] == 1
    assert report["comparisons"]["post_to_current"]["modified"] == 1
    assert report["comparisons"]["pre_to_current"]["added"] == 1
    assert all(x["disposition"] == "unknown_insufficient_evidence" for x in report["path_dispositions"])
    assert report["audit_result"]["execution_enabled"] is False


def test_unknown_snapshot_withholds_comparisons_instead_of_using_empty_tree(tmp_path):
    doc = manifest()
    doc["snapshots"]["pre_template"]["status"] = "unknown"
    doc["snapshots"]["pre_template"]["unknown_reason"] = "historical object unavailable"
    result = run(tmp_path, doc, [None, {"entries": {}}, {"entries": {}}])
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["audit_result"]["status"] == "unknown"
    assert report["comparisons"]["pre_to_post"]["status"] == "unknown"
    assert report["path_dispositions"] == []
    assert report["audit_result"]["path_count"] == 0




def test_complete_snapshots_require_all_three_tree_inventories(tmp_path):
    result = run(tmp_path, manifest(), [None, {"entries": {}}, {"entries": {}}])
    assert result.returncode == 2
    assert "complete snapshots require tree inventories" in result.stderr


def test_rejects_incomplete_snapshot(tmp_path):
    doc = manifest()
    doc["snapshots"]["current_live"]["complete"] = False
    result = run(tmp_path, doc, [{"entries": {}}, {"entries": {}}, {"entries": {}}])
    assert result.returncode == 2
    assert "must be complete" in result.stderr


def test_rejects_unsafe_tree_path(tmp_path):
    result = run(tmp_path, manifest(), [
        {"entries": {"../escape": {"blob_sha": "a", "mode": "100644"}}},
        {"entries": {}}, {"entries": {}},
    ])
    assert result.returncode == 2
    assert "unsafe repository path" in result.stderr


def test_preserves_evidence_backed_disposition(tmp_path):
    doc = manifest()
    doc["path_dispositions"] = [{
        "path": "new.txt", "disposition": "introduced_by_first_template_run",
        "evidence": ["workflow-run:987", "commit:abcdef"],
    }]
    result = run(tmp_path, doc, [
        {"entries": {}},
        {"entries": {"new.txt": {"blob_sha": "b", "mode": "100644"}}},
        {"entries": {"new.txt": {"blob_sha": "b", "mode": "100644"}}},
    ])
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    item = next(x for x in report["path_dispositions"] if x["path"] == "new.txt")
    assert item["disposition"] == "introduced_by_first_template_run"

def test_shallow_history_is_reported_unknown_not_compared(tmp_path):
    doc = manifest()
    doc["snapshots"]["post_first_template_run"]["history_shallow"] = True
    result = run(tmp_path, doc, [{"entries": {}}, {"entries": {}}, {"entries": {}}])
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["audit_result"]["status"] == "unknown"
    assert report["comparisons"]["pre_to_post"]["status"] == "unknown"
