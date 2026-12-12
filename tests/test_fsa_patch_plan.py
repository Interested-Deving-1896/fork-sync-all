"""Offline tests for the read-only FSA patch planner."""
import hashlib
import importlib.util
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "fsa_patch_plan", ROOT / "scripts" / "fsa_patch_plan.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def git(*args, cwd):
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    )


def worktree(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git("init", "-q", cwd=root)
    git("config", "user.email", "fsa-tests@example.invalid", cwd=root)
    git("config", "user.name", "FSA Tests", cwd=root)
    (root / "README.md").write_text("before\n", encoding="utf-8")
    git("add", "README.md", cwd=root)
    git("commit", "-qm", "fixture", cwd=root)
    head = git("rev-parse", "HEAD", cwd=root).stdout.strip()
    return root, head


def request_for(root, head, path="README.md", replacement="after\n"):
    old = (root / path).read_bytes()
    return {
        "base_sha": head,
        "changes": [{
            "path": path,
            "expected_sha256": hashlib.sha256(old).hexdigest(),
            "replacement": replacement,
        }],
    }


def test_plan_is_deterministic_and_does_not_mutate_worktree(tmp_path):
    root, head = worktree(tmp_path)
    before = {p.relative_to(root).as_posix(): p.read_bytes()
              for p in root.rglob("*") if p.is_file() and ".git" not in p.parts}
    request = request_for(root, head)

    first = MODULE.build_plan(root, request)
    second = MODULE.build_plan(root, request)

    assert first == second
    assert first["mode"] == "plan_only"
    assert first["mutations_performed"] == 0
    assert first["write_capability"] is False
    assert first["base_sha"] == head
    assert first["changes"][0]["path"] == "README.md"
    assert "--- a/README.md" in first["changes"][0]["unified_diff"]
    after = {p.relative_to(root).as_posix(): p.read_bytes()
             for p in root.rglob("*") if p.is_file() and ".git" not in p.parts}
    assert after == before
    assert git("rev-parse", "HEAD", cwd=root).stdout.strip() == head


def test_plan_sorts_paths_before_digest(tmp_path):
    root, head = worktree(tmp_path)
    (root / "a.txt").write_text("a\n", encoding="utf-8")
    (root / "z.txt").write_text("z\n", encoding="utf-8")
    git("add", "a.txt", "z.txt", cwd=root)
    git("commit", "-qm", "more fixtures", cwd=root)
    head = git("rev-parse", "HEAD", cwd=root).stdout.strip()
    req_a = request_for(root, head, "a.txt", "A\n")
    req_z = request_for(root, head, "z.txt", "Z\n")
    one = {"base_sha": head, "changes": req_z["changes"] + req_a["changes"]}
    two = {"base_sha": head, "changes": req_a["changes"] + req_z["changes"]}
    assert MODULE.build_plan(root, one) == MODULE.build_plan(root, two)


def test_rejects_stale_base_revision(tmp_path):
    root, head = worktree(tmp_path)
    request = request_for(root, "0" * 40)
    try:
        MODULE.build_plan(root, request)
    except MODULE.PlanError as exc:
        assert "stale base revision" in str(exc)
    else:
        raise AssertionError("stale base revision was accepted")


def test_rejects_stale_file_content(tmp_path):
    root, head = worktree(tmp_path)
    request = request_for(root, head)
    request["changes"][0]["expected_sha256"] = "0" * 64
    try:
        MODULE.build_plan(root, request)
    except MODULE.PlanError as exc:
        assert "stale content" in str(exc)
    else:
        raise AssertionError("stale file content was accepted")


def test_rejects_path_traversal_and_non_normalized_paths(tmp_path):
    root, head = worktree(tmp_path)
    for unsafe in ("../outside", "/etc/passwd", ".", "README.md/../README.md",
                   "README.md\\\\escape", "README.md//child"):
        request = request_for(root, head)
        request["changes"][0]["path"] = unsafe
        try:
            MODULE.build_plan(root, request)
        except MODULE.PlanError:
            pass
        else:
            raise AssertionError(f"unsafe path accepted: {unsafe!r}")


def test_rejects_symlink_components_and_targets(tmp_path):
    root, head = worktree(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret\n", encoding="utf-8")
    (root / "escape").symlink_to(outside, target_is_directory=True)
    request = request_for(root, head)
    request["changes"][0]["path"] = "escape/secret.txt"
    try:
        MODULE.build_plan(root, request)
    except MODULE.PlanError as exc:
        assert "symlink" in str(exc)
    else:
        raise AssertionError("symlinked parent was accepted")

    (root / "linked.txt").symlink_to(outside / "secret.txt")
    request["changes"][0]["path"] = "linked.txt"
    try:
        MODULE.build_plan(root, request)
    except MODULE.PlanError as exc:
        assert "symlink" in str(exc)
    else:
        raise AssertionError("symlink target was accepted")


def test_rejects_duplicate_paths_and_noop_changes(tmp_path):
    root, head = worktree(tmp_path)
    request = request_for(root, head)
    request["changes"].append(dict(request["changes"][0]))
    try:
        MODULE.build_plan(root, request)
    except MODULE.PlanError as exc:
        assert "duplicate target path" in str(exc)
    else:
        raise AssertionError("duplicate target paths were accepted")

    request = request_for(root, head, replacement="before\n")
    try:
        MODULE.build_plan(root, request)
    except MODULE.PlanError as exc:
        assert "no-op" in str(exc)
    else:
        raise AssertionError("no-op patch was accepted")


def test_rejects_malformed_request_and_change_limits(tmp_path):
    root, head = worktree(tmp_path)
    for request in (None, {}, {"base_sha": head, "changes": []}):
        try:
            MODULE.build_plan(root, request)
        except MODULE.PlanError:
            pass
        else:
            raise AssertionError(f"malformed request accepted: {request!r}")

    request = request_for(root, head)
    request["changes"] = request["changes"] * (MODULE.MAX_CHANGES + 1)
    try:
        MODULE.build_plan(root, request)
    except MODULE.PlanError as exc:
        assert "exceeds the limit" in str(exc)
    else:
        raise AssertionError("oversized change set was accepted")
