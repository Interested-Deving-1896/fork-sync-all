"""Adversarial tests for deterministic source archive normalization."""
import io
import json
import tarfile

import pytest

from conftest import run_validator


def make_archive(path, entries):
    with tarfile.open(path, "w:gz") as archive:
        for name, payload, kind in entries:
            info = tarfile.TarInfo(name)
            if kind == "file":
                info.size = len(payload)
                archive.addfile(info, io.BytesIO(payload))
            elif kind == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = payload.decode()
                archive.addfile(info)

    return str(path)


def run_digest(path, *args):
    return run_validator("source-archive-digest.py", path, *args)


def test_digest_is_order_and_metadata_independent(tmp_path):
    first = make_archive(tmp_path / "one.tar.gz", [
        ("root/a.txt", b"alpha", "file"), ("root/b.txt", b"beta", "file")])
    second = make_archive(tmp_path / "two.tar.gz", [
        ("root/b.txt", b"beta", "file"), ("root/a.txt", b"alpha", "file")])
    code_a, out_a = run_digest(first, "--strip-root")
    code_b, out_b = run_digest(second, "--strip-root")
    assert code_a == code_b == 0
    assert json.loads(out_a)["digest"] == json.loads(out_b)["digest"]


def test_digest_changes_when_file_bytes_change(tmp_path):
    a = make_archive(tmp_path / "a.tar.gz", [("root/file", b"one", "file")])
    b = make_archive(tmp_path / "b.tar.gz", [("root/file", b"two", "file")])
    assert json.loads(run_digest(a, "--strip-root")[1])["digest"] != json.loads(
        run_digest(b, "--strip-root")[1])["digest"]


@pytest.mark.parametrize("name", ["../escape", "/absolute", "root/../escape", r"root\escape", "root//double", "root/./dot"])
def test_rejects_unsafe_paths(tmp_path, name):
    archive = make_archive(tmp_path / "bad.tar.gz", [(name, b"x", "file")])
    code, output = run_digest(archive)
    assert code == 1 and ("unsafe archive path" in output or "invalid path" in output)


def test_rejects_links(tmp_path):
    archive = make_archive(tmp_path / "link.tar.gz", [("root/link", b"target", "symlink")])
    code, output = run_digest(archive)
    assert code == 1 and "links and special" in output


def test_excludes_git_metadata(tmp_path):
    archive = make_archive(tmp_path / "git.tar.gz", [
        ("root/.git/config", b"metadata", "file"), ("root/src/main.py", b"print('safe')", "file")])
    code, output = run_digest(archive, "--strip-root")
    assert code == 0
    result = json.loads(output)
    assert result["regular_files"] == 1
    assert result["git_metadata_excluded"] is True


def test_rejects_duplicate_paths(tmp_path):
    archive = make_archive(tmp_path / "duplicate.tar.gz", [
        ("root/a", b"one", "file"), ("root/a", b"two", "file")])
    code, output = run_digest(archive, "--strip-root")
    assert code == 1 and "duplicate" in output


def test_rejects_uncompressed_size_over_limit(tmp_path):
    archive = make_archive(tmp_path / "large.tar.gz", [("root/a", b"12345", "file")])
    code, output = run_digest(archive, "--max-bytes", "4")
    assert code == 1 and "size exceeds safety limit" in output


def test_strip_root_requires_common_directory(tmp_path):
    archive = make_archive(tmp_path / "mixed.tar.gz", [
        ("root/a", b"x", "file"), ("other/b", b"y", "file")])
    code, output = run_digest(archive, "--strip-root")
    assert code == 1 and "common top-level" in output
