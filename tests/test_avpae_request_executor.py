from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import avpae_request_executor as boundary


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def fixture(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "-q")
    git(source, "config", "user.email", "avpae@example.invalid")
    git(source, "config", "user.name", "AVPAE test")
    (source / "tracked.txt").write_text("before\n", encoding="utf-8")
    git(source, "add", "tracked.txt")
    git(source, "commit", "-qm", "base")
    git(source, "remote", "add", "origin", "https://github.com/example/project.git")
    base = git(source, "rev-parse", "HEAD")
    tree = git(source, "rev-parse", "HEAD^{tree}")
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    patch_bytes = (
        b"diff --git a/tracked.txt b/tracked.txt\n"
        b"index 3367afd..8b6fa1b 100644\n"
        b"--- a/tracked.txt\n+++ b/tracked.txt\n"
        b"@@ -1 +1 @@\n-before\n+after\n"
    )
    (artifacts / "change.patch").write_bytes(patch_bytes)
    expected = tmp_path / "expected"
    subprocess.run(["git", "clone", "--no-hardlinks", str(source), str(expected)],
                   check=True, capture_output=True)
    git(expected, "apply", "--index", "--binary", str(artifacts / "change.patch"))
    expected_tree = git(expected, "write-tree")
    request = {
        "schema_version": "agnostic-verified-patch-application-request/v1",
        "operation_id": "test-operation-001",
        "workspace": {"repository_identity": "example/project",
                      "workspace_kind": "isolated-copy", "disposable": True,
                      "ownership_marker": "test-owner"},
        "base": {"commit_oid": base, "tree_oid": tree, "object_format": "sha1"},
        "mode": "apply_local",
        "patches": [{"sequence": 0, "artifact_id": "change.patch",
                     "format": "git-unified-diff",
                     "sha256": hashlib.sha256(patch_bytes).hexdigest(),
                     "byte_length": len(patch_bytes)}],
        "path_scope": {"allow": ["tracked.txt"], "deny": []},
        "resource_limits": {"max_patch_bytes": 1024, "max_total_bytes": 1024,
                            "max_files": 5, "timeout_seconds": 30},
        "postconditions": [{"kind": "expected-tree-oid", "value": expected_tree},
                           {"kind": "no-unexpected-paths", "value": True}],
        "authorization": {
            "decision_id": "decision-123",
            "operation_digest_sha256": "0" * 64,
            "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
        },
    }
    request["authorization"]["operation_digest_sha256"] = boundary.canonical_operation_digest(request)
    return source, artifacts, request


def test_apply_local_requires_injected_authorization_verifier(tmp_path):
    source, artifacts, request = fixture(tmp_path)
    try:
        boundary.execute_request(request, source, artifacts)
    except boundary.RequestBoundaryError as exc:
        assert "injected trusted #1011" in str(exc)
    else:
        raise AssertionError("missing authorization verifier must fail closed")


def test_apply_local_binds_authorization_to_exact_operation(tmp_path):
    source, artifacts, request = fixture(tmp_path)
    observed = {}

    def verifier(envelope, digest, context):
        observed.update(envelope=envelope, digest=digest, context=context)
        return envelope["operation_digest_sha256"] == digest

    result = boundary.execute_request(request, source, artifacts, verifier)
    assert result["outcome"] == "applied_verified", result
    assert result["source_repository_unchanged"] == "verified"
    assert result["provider_mutations"] == 0
    assert result["cleanup"]["status"] == "complete"
    assert observed["context"]["repository_identity"] == "example/project"
    assert observed["digest"] == request["authorization"]["operation_digest_sha256"]
    assert (source / "tracked.txt").read_text(encoding="utf-8") == "before\n"


def test_request_mutation_invalidates_authorization_digest(tmp_path):
    source, artifacts, request = fixture(tmp_path)
    request["path_scope"]["deny"] = ["tracked.txt"]

    def verifier(envelope, digest, context):
        return envelope["operation_digest_sha256"] == digest

    try:
        boundary.execute_request(request, source, artifacts, verifier)
    except boundary.RequestBoundaryError as exc:
        assert "operation digest does not match" in str(exc)
    else:
        raise AssertionError("changed operation must not reuse old authorization")


def test_denied_path_is_rejected_before_disposable_workspace_application(tmp_path):
    source, artifacts, request = fixture(tmp_path)
    request["path_scope"]["deny"] = ["tracked.txt"]
    request["authorization"]["operation_digest_sha256"] = boundary.canonical_operation_digest(request)

    try:
        boundary.execute_request(
            request, source, artifacts,
            lambda envelope, digest, context: envelope["operation_digest_sha256"] == digest,
        )
    except boundary.RequestBoundaryError as exc:
        assert "denied path before application" in str(exc)
    else:
        raise AssertionError("denied patch path must be rejected before application")
    assert (source / "tracked.txt").read_text(encoding="utf-8") == "before\\n"


def test_dry_run_is_read_only_and_fails_closed_until_qualified(tmp_path):
    source, artifacts, request = fixture(tmp_path)
    request["mode"] = "dry_run"
    request.pop("authorization")
    before = git(source, "status", "--porcelain")
    result = boundary.execute_request(request, source, artifacts)
    assert result["outcome"] == "blocked"
    assert result["cleanup"]["status"] == "not_required"
    assert result["provider_mutations"] == 0
    assert git(source, "status", "--porcelain") == before


def test_schema_rejects_unknown_fields_before_execution(tmp_path):
    source, artifacts, request = fixture(tmp_path)
    request["unreviewed_override"] = True
    try:
        boundary.execute_request(request, source, artifacts, lambda *_: True)
    except boundary.RequestBoundaryError as exc:
        assert "schema rejected" in str(exc)
    else:
        raise AssertionError("unknown request fields must be rejected")
