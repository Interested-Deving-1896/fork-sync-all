import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "verify-source-archive.py"
SHA = "a" * 40
DIGEST = "sha256:"


def write_archive(path, files):
    with tarfile.open(path, "w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def documents(digest):
    lock = {
        "schema_version": "1.0", "lock_id": "test-lock",
        "sources": [{
            "source_id": "widget", "vcs": "git",
            "url": "https://github.com/acme/widget.git",
            "ref": "refs/heads/main", "commit": SHA,
            "source_digest": digest, "license_status": "review_required",
        }],
    }
    evidence = {
        "provider": "github", "repository_url": "https://github.com/acme/widget",
        "observed_ref": "refs/heads/main", "commit": SHA,
        "resolved_commit": SHA, "archive_commit": SHA,
        "archive_url": f"https://github.com/acme/widget/archive/{SHA}.tar.gz",
        "observed_at": "2026-12-22T12:00:00Z", "metadata_source": "provider_api",
    }
    return lock, evidence


def run(tmp_path, lock, evidence, archive, *extra):
    lock_path = tmp_path / "lock.json"
    evidence_path = tmp_path / "evidence.json"
    lock_path.write_text(json.dumps(lock), encoding="utf-8")
    evidence_path.write_text(json.dumps(evidence), encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(lock_path), str(evidence_path),
         str(archive), "--source-id", "widget", *extra],
        capture_output=True, text=True,
    )


def test_verifies_matching_local_archive_and_metadata(tmp_path):
    archive = write_archive(tmp_path / "source.tar.gz", {"root/a.txt": b"alpha"})
    # Obtain the normative digest using the existing read-only normalizer.
    from conftest import run_validator
    code, output = run_validator("source-archive-digest.py", str(archive), "--strip-root")
    assert code == 0, output
    digest = json.loads(output)["digest"]
    lock, evidence = documents(digest)
    result = run(tmp_path, lock, evidence, archive, "--strip-root")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["archive_digest_matches_lock"] is True
    assert report["lock_identity_matches_evidence"] is True
    assert report["network_accessed"] is False
    assert report["archive_extracted"] is False
    assert report["provenance_authentication_established"] is False


def test_rejects_digest_mismatch(tmp_path):
    archive = write_archive(tmp_path / "source.tar.gz", {"root/a.txt": b"alpha"})
    lock, evidence = documents(DIGEST + "b" * 64)
    result = run(tmp_path, lock, evidence, archive, "--strip-root")
    assert result.returncode == 1
    assert "digest does not match" in result.stderr


def test_rejects_commit_mismatch(tmp_path):
    archive = write_archive(tmp_path / "source.tar.gz", {"root/a.txt": b"alpha"})
    lock, evidence = documents(DIGEST + "b" * 64)
    evidence["commit"] = "c" * 40
    evidence["resolved_commit"] = "c" * 40
    evidence["archive_commit"] = "c" * 40
    evidence["archive_url"] = f"https://github.com/acme/widget/archive/{'c' * 40}.tar.gz"
    result = run(tmp_path, lock, evidence, archive, "--strip-root")
    assert result.returncode == 1
    assert "does not match the locked source commit" in result.stderr


def test_rejects_repository_mismatch(tmp_path):
    archive = write_archive(tmp_path / "source.tar.gz", {"root/a.txt": b"alpha"})
    lock, evidence = documents(DIGEST + "b" * 64)
    evidence["repository_url"] = "https://github.com/other/widget"
    evidence["archive_url"] = f"https://github.com/other/widget/archive/{SHA}.tar.gz"
    result = run(tmp_path, lock, evidence, archive, "--strip-root")
    assert result.returncode == 1
    assert "does not match the locked source URL" in result.stderr


def test_rejects_unlocked_source_id(tmp_path):
    archive = write_archive(tmp_path / "source.tar.gz", {"root/a.txt": b"alpha"})
    lock, evidence = documents(DIGEST + "b" * 64)
    result = run(tmp_path, lock, evidence, archive, "--source-id", "missing")
    assert result.returncode == 1
    assert "exactly one locked source" in result.stderr
