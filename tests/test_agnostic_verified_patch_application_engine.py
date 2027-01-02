from __future__ import annotations

import hashlib
import os
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "avpae", ROOT / "scripts" / "agnostic_verified_patch_application_engine.py"
)
AVPAE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(AVPAE)


def test_verifies_digest_and_exact_length(tmp_path):
    root = tmp_path / "artifacts"
    root.mkdir()
    payload = b"diff --git a/a b/a\n"
    (root / "one.patch").write_bytes(payload)
    result = AVPAE.verify_artifact(
        root, "one.patch", hashlib.sha256(payload).hexdigest(), len(payload), 1024
    )
    assert result == {
        "path": "one.patch",
        "sha256": hashlib.sha256(payload).hexdigest(),
        "byte_length": len(payload),
        "verified": True,
    }


def test_rejects_digest_mismatch(tmp_path):
    root = tmp_path / "artifacts"
    root.mkdir()
    (root / "one.patch").write_bytes(b"tampered")
    with pytest.raises(AVPAE.PatchAdmissionError, match="digest mismatch"):
        AVPAE.verify_artifact(root, "one.patch", "0" * 64, None, 1024)


def test_rejects_byte_length_mismatch(tmp_path):
    root = tmp_path / "artifacts"
    root.mkdir()
    payload = b"patch"
    (root / "one.patch").write_bytes(payload)
    with pytest.raises(AVPAE.PatchAdmissionError, match="byte-length mismatch"):
        AVPAE.verify_artifact(root, "one.patch", hashlib.sha256(payload).hexdigest(), 99, 1024)


def test_rejects_symlink_and_traversal(tmp_path):
    root = tmp_path / "artifacts"
    root.mkdir()
    target = tmp_path / "outside.patch"
    target.write_bytes(b"patch")
    (root / "link.patch").symlink_to(target)
    with pytest.raises(AVPAE.PatchAdmissionError):
        AVPAE.verify_artifact(root, "link.patch", hashlib.sha256(b"patch").hexdigest(), 5, 1024)
    with pytest.raises(AVPAE.PatchAdmissionError, match="unsafe"):
        AVPAE.safe_relative_path("../outside.patch")


def test_rejects_oversized_artifact(tmp_path):
    root = tmp_path / "artifacts"
    root.mkdir()
    (root / "large.patch").write_bytes(b"0123456789")
    with pytest.raises(AVPAE.PatchAdmissionError, match="byte limit"):
        AVPAE.verify_artifact(root, "large.patch", hashlib.sha256(b"0123456789").hexdigest(), None, 4)


def test_rejects_symlinked_parent_directory(tmp_path):
    root = tmp_path / "artifacts"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    payload = b"patch"
    (outside / "one.patch").write_bytes(payload)
    (root / "nested").symlink_to(outside, target_is_directory=True)
    with pytest.raises(AVPAE.PatchAdmissionError):
        AVPAE.verify_artifact(
            root, "nested/one.patch", hashlib.sha256(payload).hexdigest(), len(payload), 1024
        )


def test_rejects_fifo_without_blocking(tmp_path):
    if not hasattr(os, "mkfifo") or not hasattr(os, "O_NONBLOCK"):
        pytest.skip("FIFO non-blocking open is not supported on this platform")
    root = tmp_path / "artifacts"
    root.mkdir()
    os.mkfifo(root / "pipe.patch")
    with pytest.raises(AVPAE.PatchAdmissionError, match="regular file"):
        AVPAE.verify_artifact(root, "pipe.patch", "0" * 64, None, 1024)


def _git_run(cwd, *args):
    import subprocess
    subprocess.run(["git", "-C", str(cwd), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _source_repo(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    _git_run(source, "init", "-q")
    _git_run(source, "config", "user.email", "avpae@example.invalid")
    _git_run(source, "config", "user.name", "AVPAE test")
    (source / "tracked.txt").write_text("before\n", encoding="utf-8")
    _git_run(source, "add", "tracked.txt")
    _git_run(source, "commit", "-qm", "base")
    return source, _git_run_output(source, "rev-parse", "HEAD")


def _git_run_output(cwd, *args):
    import subprocess
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def _write_patch(root, name, content):
    root.mkdir(exist_ok=True)
    path = root / name
    path.write_text(content, encoding="utf-8")
    raw = path.read_bytes()
    return {"path": name, "sha256": hashlib.sha256(raw).hexdigest(), "byte_length": len(raw)}


def _expected_tree(source, patch_paths):
    import subprocess
    target = source.parent / "expected-tree"
    subprocess.run(
        ["git", "clone", "--no-hardlinks", str(source), str(target)],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    for patch_path in patch_paths:
        _git_run(target, "apply", "--index", "--binary", str(patch_path))
    return _git_run_output(target, "write-tree")


def test_applies_patch_in_fresh_clone_and_preserves_source(tmp_path):
    source, base = _source_repo(tmp_path)
    artifacts = tmp_path / "artifacts"
    patch = _write_patch(
        artifacts, "one.patch",
        "diff --git a/tracked.txt b/tracked.txt\n"
        "index 3367afd..8b6fa1b 100644\n"
        "--- a/tracked.txt\n+++ b/tracked.txt\n"
        "@@ -1 +1 @@\n-before\n+after\n",
    )
    before = _git_run_output(source, "status", "--porcelain")
    expected_tree = _expected_tree(source, [artifacts / "one.patch"])
    result = AVPAE._apply_patch_sequence_unchecked(
        source, artifacts, [patch], base, ["tracked.txt"], expected_tree=expected_tree
    )
    assert result["outcome"] == "applied_verified", result
    assert result["source_repository_unchanged"] is True
    assert result["cleanup"] == "complete"
    assert result["provider_mutations"] == 0
    assert result["patches_applied"][0]["sequence"] == 0
    assert _git_run_output(source, "status", "--porcelain") == before
    assert (source / "tracked.txt").read_text(encoding="utf-8") == "before\n"


def test_stops_at_first_conflicting_patch(tmp_path):
    source, base = _source_repo(tmp_path)
    artifacts = tmp_path / "artifacts"
    first = _write_patch(
        artifacts, "one.patch",
        "diff --git a/tracked.txt b/tracked.txt\n"
        "index 3367afd..8b6fa1b 100644\n"
        "--- a/tracked.txt\n+++ b/tracked.txt\n"
        "@@ -1 +1 @@\n-before\n+after\n",
    )
    second = _write_patch(
        artifacts, "two.patch",
        "diff --git a/tracked.txt b/tracked.txt\n"
        "--- a/tracked.txt\n+++ b/tracked.txt\n"
        "@@ -1 +1 @@\n-not-the-current-content\n+bad\n",
    )
    expected_tree = _expected_tree(source, [artifacts / "one.patch"])
    result = AVPAE._apply_patch_sequence_unchecked(
        source, artifacts, [first, second], base, ["tracked.txt"], expected_tree=expected_tree
    )
    assert result["outcome"] in ("conflict", "partial")
    assert len(result["patches_applied"]) == 1
    assert result["cleanup"] == "complete"
    assert result["source_repository_unchanged"] is True



def test_applies_verified_descriptor_bytes_if_artifact_path_is_replaced(tmp_path, monkeypatch):
    source, base = _source_repo(tmp_path)
    artifacts = tmp_path / "artifacts"
    patch = _write_patch(
        artifacts, "one.patch",
        "diff --git a/tracked.txt b/tracked.txt\n"
        "index 3367afd..8b6fa1b 100644\n"
        "--- a/tracked.txt\n+++ b/tracked.txt\n"
        "@@ -1 +1 @@\n-before\n+after\n",
    )
    original_open = AVPAE.open_verified_artifact_fd
    replaced = {"done": False}

    def replace_after_open(root, relative):
        fd = original_open(root, relative)
        if relative == "one.patch" and not replaced["done"]:
            replacement = root / "replacement.patch"
            replacement.write_bytes(b"tampered patch bytes")
            os.replace(replacement, root / "one.patch")
            replaced["done"] = True
        return fd

    expected_tree = _expected_tree(source, [artifacts / "one.patch"])
    monkeypatch.setattr(AVPAE, "open_verified_artifact_fd", replace_after_open)
    result = AVPAE._apply_patch_sequence_unchecked(
        source, artifacts, [patch], base, ["tracked.txt"], expected_tree=expected_tree
    )
    assert replaced["done"] is True
    assert result["outcome"] == "applied_verified", result
    assert result["patches_applied"][0]["sha256"] == patch["sha256"]
    assert (artifacts / "one.patch").read_bytes() == b"tampered patch bytes"
    assert (source / "tracked.txt").read_text(encoding="utf-8") == "before\n"


def test_refuses_verified_success_without_expected_tree(tmp_path):
    source, base = _source_repo(tmp_path)
    artifacts = tmp_path / "artifacts"
    patch = _write_patch(
        artifacts, "one.patch",
        "diff --git a/tracked.txt b/tracked.txt\n"
        "index 3367afd..8b6fa1b 100644\n"
        "--- a/tracked.txt\n+++ b/tracked.txt\n"
        "@@ -1 +1 @@\n-before\n+after\n",
    )
    with pytest.raises(AVPAE.PatchAdmissionError, match="expected_tree"):
        AVPAE._apply_patch_sequence_unchecked(source, artifacts, [patch], base, ["tracked.txt"])
    assert (source / "tracked.txt").read_text(encoding="utf-8") == "before\n"


def test_rejects_resulting_tree_mismatch(tmp_path):
    source, base = _source_repo(tmp_path)
    artifacts = tmp_path / "artifacts"
    patch = _write_patch(
        artifacts, "one.patch",
        "diff --git a/tracked.txt b/tracked.txt\n"
        "index 3367afd..8b6fa1b 100644\n"
        "--- a/tracked.txt\n+++ b/tracked.txt\n"
        "@@ -1 +1 @@\n-before\n+after\n",
    )
    result = AVPAE._apply_patch_sequence_unchecked(
        source, artifacts, [patch], base, ["tracked.txt"], expected_tree="0" * 40
    )
    assert result["outcome"] == "blocked"
    assert result["cleanup"] == "complete"
    assert result["source_repository_unchanged"] is True


def _authorized_request(source):
    import datetime
    base = _git_run_output(source, "rev-parse", "HEAD")
    tree = _git_run_output(source, "rev-parse", "HEAD^{tree}")
    request = {
        "schema_version": "agnostic-verified-patch-application-request/v1",
        "operation_id": "test-operation-1",
        "workspace": {
            "repository_identity": "repo://unit-test/source",
            "workspace_kind": "isolated-copy",
            "disposable": True,
        },
        "base": {
            "commit_oid": base,
            "tree_oid": tree,
            "object_format": _git_run_output(source, "rev-parse", "--show-object-format"),
        },
        "mode": "apply_local",
        "patches": [{
            "sequence": 0,
            "artifact_id": "one.patch",
            "format": "git-unified-diff",
            "sha256": "a" * 64,
            "byte_length": 5,
        }],
        "path_scope": {"allow": ["tracked.txt"], "deny": ["secrets"]},
        "resource_limits": {
            "max_patch_bytes": 100,
            "max_total_bytes": 100,
            "max_files": 10,
            "timeout_seconds": 10,
        },
        "postconditions": [{"kind": "expected-tree-oid", "value": "1" * len(tree)}],
        "authorization": {
            "decision_id": "decision-test-1",
            "operation_digest_sha256": "",
            "expires_at": (
                datetime.datetime.now(datetime.timezone.utc)
                + datetime.timedelta(hours=1)
            ).isoformat(),
        },
    }
    request["authorization"]["operation_digest_sha256"] = AVPAE._canonical_request_digest(request)
    return request


def test_public_executor_rejects_missing_authorization_verifier_before_execution(tmp_path, monkeypatch):
    source, _ = _source_repo(tmp_path)
    request = _authorized_request(source)
    called = {"executor": False}

    def forbidden(*args, **kwargs):
        called["executor"] = True
        raise AssertionError("executor must not be reached")

    monkeypatch.setattr(AVPAE, "_apply_patch_sequence_unchecked", forbidden)
    with pytest.raises(AVPAE.PatchAdmissionError, match="verifier is required"):
        AVPAE.apply_patch_sequence(
            request, source, tmp_path, "repo://unit-test/source", None
        )
    assert called["executor"] is False


def test_public_executor_rejects_operation_digest_mismatch_before_resolution(tmp_path, monkeypatch):
    source, _ = _source_repo(tmp_path)
    request = _authorized_request(source)
    request["patches"][0]["byte_length"] = 6
    called = {"resolver": False, "executor": False}

    def resolver(*args):
        called["resolver"] = True
        return True

    def executor(*args, **kwargs):
        called["executor"] = True
        return {}

    monkeypatch.setattr(AVPAE, "_apply_patch_sequence_unchecked", executor)
    with pytest.raises(AVPAE.PatchAdmissionError, match="operation digest"):
        AVPAE.apply_patch_sequence(
            request, source, tmp_path, "repo://unit-test/source", resolver
        )
    assert called == {"resolver": False, "executor": False}


def test_public_executor_binds_exact_context_and_blocks_denied_result_paths(tmp_path, monkeypatch):
    source, _ = _source_repo(tmp_path)
    request = _authorized_request(source)
    captured = {}

    def resolver(authorization, context):
        captured["authorization"] = authorization
        captured["context"] = context
        return True

    def executor(*args, **kwargs):
        return {
            "outcome": "applied_verified",
            "changed_paths": ["tracked.txt", "secrets/token"],
            "provider_mutations": 0,
        }

    monkeypatch.setattr(AVPAE, "_apply_patch_sequence_unchecked", executor)
    result = AVPAE.apply_patch_sequence(
        request, source, tmp_path, "repo://unit-test/source", resolver
    )
    assert captured["authorization"]["decision_id"] == "decision-test-1"
    assert captured["context"]["operation_digest_sha256"] == request["authorization"]["operation_digest_sha256"]
    assert captured["context"]["base_commit_oid"] == request["base"]["commit_oid"]
    assert result["outcome"] == "blocked"
    assert "denied paths" in result["error"]
    assert result["authorization"]["resolved"] is True


def test_public_executor_rejects_non_authorized_decision_before_execution(tmp_path, monkeypatch):
    source, _ = _source_repo(tmp_path)
    request = _authorized_request(source)
    called = {"executor": False}

    def executor(*args, **kwargs):
        called["executor"] = True
        return {}

    monkeypatch.setattr(AVPAE, "_apply_patch_sequence_unchecked", executor)
    with pytest.raises(AVPAE.PatchAdmissionError, match="did not authorize"):
        AVPAE.apply_patch_sequence(
            request, source, tmp_path, "repo://unit-test/source",
            lambda authorization, context: False,
        )
    assert called["executor"] is False


def test_public_executor_applies_only_after_request_and_authorization_validation(tmp_path):
    source, _ = _source_repo(tmp_path)
    artifacts = tmp_path / "artifacts"
    patch = _write_patch(
        artifacts, "one.patch",
        "diff --git a/tracked.txt b/tracked.txt\n"
        "index 3367afd..8b6fa1b 100644\n"
        "--- a/tracked.txt\n+++ b/tracked.txt\n"
        "@@ -1 +1 @@\n-before\n+after\n",
    )
    expected_tree = _expected_tree(source, [artifacts / "one.patch"])
    request = _authorized_request(source)
    request["resource_limits"]["max_patch_bytes"] = 4096
    request["resource_limits"]["max_total_bytes"] = 4096
    request["patches"][0].update({
        "sha256": patch["sha256"],
        "byte_length": patch["byte_length"],
    })
    request["postconditions"][0]["value"] = expected_tree
    request["authorization"]["operation_digest_sha256"] = AVPAE._canonical_request_digest(request)

    result = AVPAE.apply_patch_sequence(
        request, source, artifacts, "repo://unit-test/source",
        lambda authorization, context: True,
    )
    assert result["outcome"] == "applied_verified", result
    assert result["source_repository_unchanged"] is True
    assert result["provider_mutations"] == 0
    assert result["authorization"]["resolved"] is True
    assert (source / "tracked.txt").read_text(encoding="utf-8") == "before\n"


def test_public_executor_rejects_expired_authorization_before_resolution(tmp_path, monkeypatch):
    import datetime
    source, _ = _source_repo(tmp_path)
    request = _authorized_request(source)
    request["authorization"]["expires_at"] = (
        datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1)
    ).isoformat()
    request["authorization"]["operation_digest_sha256"] = AVPAE._canonical_request_digest(request)
    called = {"resolver": False, "executor": False}

    def resolver(*args):
        called["resolver"] = True
        return True

    def executor(*args, **kwargs):
        called["executor"] = True
        return {}

    monkeypatch.setattr(AVPAE, "_apply_patch_sequence_unchecked", executor)
    with pytest.raises(AVPAE.PatchAdmissionError, match="expired"):
        AVPAE.apply_patch_sequence(
            request, source, tmp_path, "repo://unit-test/source", resolver
        )
    assert called == {"resolver": False, "executor": False}


def test_public_executor_rejects_unimplemented_postconditions_before_resolution(tmp_path, monkeypatch):
    source, _ = _source_repo(tmp_path)
    request = _authorized_request(source)
    request["postconditions"].append({
        "kind": "expected-path",
        "value": "tracked.txt",
    })
    request["authorization"]["operation_digest_sha256"] = AVPAE._canonical_request_digest(request)
    called = {"resolver": False, "executor": False}

    def resolver(*args):
        called["resolver"] = True
        return True

    def executor(*args, **kwargs):
        called["executor"] = True
        return {}

    monkeypatch.setattr(AVPAE, "_apply_patch_sequence_unchecked", executor)
    with pytest.raises(AVPAE.PatchAdmissionError, match="unsupported postconditions"):
        AVPAE.apply_patch_sequence(
            request, source, tmp_path, "repo://unit-test/source", resolver
        )
    assert called == {"resolver": False, "executor": False}



def test_preflight_rejects_out_of_scope_paths_before_workspace_creation(tmp_path, monkeypatch):
    source, base = _source_repo(tmp_path)
    artifacts = tmp_path / "artifacts"
    patch = _write_patch(
        artifacts, "one.patch",
        "diff --git a/secret.txt b/secret.txt\n"
        "--- a/secret.txt\n+++ b/secret.txt\n"
        "@@ -0,0 +1 @@\n+blocked\n",
    )
    def forbidden_workspace(*args, **kwargs):
        raise AssertionError("workspace must not be created for an out-of-scope patch")
    monkeypatch.setattr(AVPAE.tempfile, "mkdtemp", forbidden_workspace)
    with pytest.raises(AVPAE.PatchAdmissionError, match="outside the allowlist"):
        AVPAE._apply_patch_sequence_unchecked(
            source, artifacts, [patch], base, ["src"], expected_tree="0" * 40
        )


def test_preflight_enforces_denied_prefix_and_max_files_before_workspace(tmp_path, monkeypatch):
    source, base = _source_repo(tmp_path)
    artifacts = tmp_path / "artifacts"
    patch = _write_patch(
        artifacts, "one.patch",
        "diff --git a/tracked.txt b/tracked.txt\n"
        "--- a/tracked.txt\n+++ b/tracked.txt\n"
        "@@ -1 +1 @@\n-before\n+after\n",
    )
    def forbidden_workspace(*args, **kwargs):
        raise AssertionError("workspace must not be created when preflight rejects")
    monkeypatch.setattr(AVPAE.tempfile, "mkdtemp", forbidden_workspace)
    with pytest.raises(AVPAE.PatchAdmissionError, match="denied"):
        AVPAE._apply_patch_sequence_unchecked(
            source, artifacts, [patch], base, ["tracked.txt"],
            expected_tree="0" * 40, denied_paths=["tracked.txt"],
        )
    with pytest.raises(AVPAE.PatchAdmissionError, match="max_files"):
        AVPAE._apply_patch_sequence_unchecked(
            source, artifacts, [patch], base, ["tracked.txt"],
            expected_tree="0" * 40, max_files=0,
        )


def test_patch_path_inventory_rejects_rename_copy_and_mode_changes():
    rename = (
        b"diff --git a/old.txt b/new.txt\n"
        b"similarity index 100%\nrename from old.txt\nrename to new.txt\n"
    )
    with pytest.raises(AVPAE.PatchAdmissionError, match="rename and copy"):
        AVPAE._patch_path_inventory(rename, 5)
    mode = b"diff --git a/file b/file\nold mode 100644\nnew mode 100755\n"
    with pytest.raises(AVPAE.PatchAdmissionError, match="file-mode transitions"):
        AVPAE._patch_path_inventory(mode, 5)


def test_patch_path_inventory_uses_git_nul_delimited_parser():
    payload = (
        b"diff --git a/tracked.txt b/tracked.txt\n"
        b"--- a/tracked.txt\n+++ b/tracked.txt\n"
        b"@@ -1 +1 @@\n-before\n+after\n"
    )
    assert AVPAE._patch_path_inventory(payload, 5) == ["tracked.txt"]



def test_preflight_enforces_positive_max_files_count_before_workspace(tmp_path, monkeypatch):
    source, base = _source_repo(tmp_path)
    artifacts = tmp_path / "artifacts"
    patch = _write_patch(
        artifacts, "two-files.patch",
        "diff --git a/tracked.txt b/tracked.txt\n"
        "--- a/tracked.txt\n+++ b/tracked.txt\n"
        "@@ -1 +1 @@\n-before\n+after\n"
        "diff --git a/second.txt b/second.txt\n"
        "--- /dev/null\n+++ b/second.txt\n"
        "@@ -0,0 +1 @@\n+second\n",
    )
    def forbidden_workspace(*args, **kwargs):
        raise AssertionError("workspace must not be created after max_files is exceeded")
    monkeypatch.setattr(AVPAE.tempfile, "mkdtemp", forbidden_workspace)
    with pytest.raises(AVPAE.PatchAdmissionError, match="max_files"):
        AVPAE._apply_patch_sequence_unchecked(
            source, artifacts, [patch], base, ["tracked.txt", "second.txt"],
            expected_tree="0" * 40, max_files=1,
        )


def test_patch_path_inventory_allows_normal_100644_file_addition():
    payload = (
        b"diff --git a/new.txt b/new.txt\n"
        b"new file mode 100644\n"
        b"--- /dev/null\n+++ b/new.txt\n"
        b"@@ -0,0 +1 @@\n+new\n"
    )
    assert AVPAE._patch_path_inventory(payload, 5) == ["new.txt"]


def test_path_inventory_rejects_casefold_and_unicode_normalization_collisions():
    with pytest.raises(AVPAE.PatchAdmissionError, match="case/Unicode-folding collision"):
        AVPAE._validate_path_inventory_collisions(["Readme.txt", "README.txt"])
    with pytest.raises(AVPAE.PatchAdmissionError, match="case/Unicode-folding collision"):
        AVPAE._validate_path_inventory_collisions(["caf\u00e9.txt", "cafe\u0301.txt"])


def test_path_inventory_rejects_file_directory_collisions():
    with pytest.raises(AVPAE.PatchAdmissionError, match="file/directory collision"):
        AVPAE._validate_path_inventory_collisions(["config", "config/settings.ini"])
    with pytest.raises(AVPAE.PatchAdmissionError, match="file/directory collision"):
        AVPAE._validate_path_inventory_collisions(["src/lib", "src/lib/module.py"])


def test_path_inventory_allows_repeated_exact_path_across_patch_sequence():
    AVPAE._validate_path_inventory_collisions(["tracked.txt", "tracked.txt"])


def test_preflight_rejects_casefold_collision_before_workspace_creation(tmp_path, monkeypatch):
    source, base = _source_repo(tmp_path)
    artifacts = tmp_path / "artifacts"
    payload = (
        "diff --git a/Readme.txt b/Readme.txt\n"
        "--- /dev/null\n+++ b/Readme.txt\n"
        "@@ -0,0 +1 @@\n+one\n"
        "diff --git a/README.txt b/README.txt\n"
        "--- /dev/null\n+++ b/README.txt\n"
        "@@ -0,0 +1 @@\n+two\n"
    )
    patch = _write_patch(artifacts, "collision.patch", payload)

    def forbidden_workspace(*args, **kwargs):
        raise AssertionError("workspace must not be created for colliding paths")

    monkeypatch.setattr(AVPAE.tempfile, "mkdtemp", forbidden_workspace)
    with pytest.raises(AVPAE.PatchAdmissionError, match="case/Unicode-folding collision"):
        AVPAE._apply_patch_sequence_unchecked(
            source, artifacts, [patch], base, ["Readme.txt", "README.txt"],
            expected_tree="0" * 40,
        )


def _valid_evidence_record():
    return {
        "schema_version": "agnostic-verified-patch-evidence/v1",
        "operation_id": "avpae-evidence-test-1",
        "observed_at": "2027-01-02T00:00:00Z",
        "engine": {
            "id": "agnostic-verified-patch-application",
            "version": "0.1.0",
            "git_version": "git version test",
            "platform": "linux",
        },
        "base": {
            "repository_identity": "repo://unit-test/source",
            "commit_oid": "a" * 40,
            "tree_oid": "b" * 40,
            "object_format": "sha1",
        },
        "artifacts": [{
            "sequence": 0,
            "artifact_id": "one.patch",
            "sha256": "c" * 64,
            "byte_length": 12,
            "status": "digest_verified",
        }],
        "verification": {
            "applicability_check": "passed",
            "postconditions": "passed",
            "source_repository_invariant": "verified",
            "provider_mutations": 0,
            "pre_tree_oid": "b" * 40,
            "post_tree_oid": "d" * 40,
            "unexpected_paths": [],
        },
        "provenance": {
            "source": "offline-unit-test",
            "completeness": "complete",
            "limitations": [],
        },
    }


def test_evidence_seal_is_deterministic_and_does_not_mutate_input():
    import copy
    original = _valid_evidence_record()
    before = copy.deepcopy(original)
    first = AVPAE.seal_evidence_record(original)
    second = AVPAE.seal_evidence_record(original)
    assert first == second
    assert original == before
    assert AVPAE.verify_evidence_record(first) is True


def test_evidence_verification_rejects_tampering():
    sealed = AVPAE.seal_evidence_record(_valid_evidence_record())
    sealed["verification"]["provider_mutations"] = 1
    with pytest.raises(AVPAE.PatchAdmissionError, match="evidence digest mismatch"):
        AVPAE.verify_evidence_record(sealed)


def test_evidence_verification_rejects_missing_or_malformed_digest():
    sealed = AVPAE.seal_evidence_record(_valid_evidence_record())
    del sealed["provenance"]["evidence_digest_sha256"]
    with pytest.raises(AVPAE.PatchAdmissionError, match="missing or malformed"):
        AVPAE.verify_evidence_record(sealed)
    sealed = AVPAE.seal_evidence_record(_valid_evidence_record())
    sealed["provenance"]["evidence_digest_sha256"] = "not-a-digest"
    with pytest.raises(AVPAE.PatchAdmissionError, match="missing or malformed"):
        AVPAE.verify_evidence_record(sealed)


def test_evidence_seal_rejects_schema_invalid_record():
    record = _valid_evidence_record()
    record["verification"]["provider_mutations"] = 1
    with pytest.raises(AVPAE.PatchAdmissionError, match="evidence schema validation failed"):
        AVPAE.seal_evidence_record(record)

def test_authorization_verifier_cannot_mutate_executor_inputs(tmp_path, monkeypatch):
    source, _ = _source_repo(tmp_path)
    request = _authorized_request(source)
    captured = {}

    def resolver(authorization, context):
        authorization["decision_id"] = "substituted-decision"
        context["patches"][0]["path"] = "../outside.patch"
        context["path_scope"]["allow"].clear()
        context["operation_digest_sha256"] = "0" * 64
        return True

    def executor(source_repo, artifact_root, patches, base_commit, allowed_paths, **kwargs):
        captured["patches"] = patches
        captured["allowed_paths"] = allowed_paths
        return {
            "outcome": "blocked",
            "changed_paths": [],
            "provider_mutations": 0,
        }

    monkeypatch.setattr(AVPAE, "_apply_patch_sequence_unchecked", executor)
    result = AVPAE.apply_patch_sequence(
        request, source, tmp_path, "repo://unit-test/source", resolver
    )

    assert captured["patches"][0]["path"] == request["patches"][0]["artifact_id"]
    assert captured["allowed_paths"] == ["tracked.txt"]
    assert result["authorization"]["decision_id"] == "decision-test-1"
    assert result["authorization"]["operation_digest_sha256"] == (
        request["authorization"]["operation_digest_sha256"]
    )
