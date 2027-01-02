"""Safety tests for the opt-in GitHub candidate PR adapter."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("shared_overlay_github_adapter", ROOT / "scripts" / "shared_overlay_github_adapter.py")
A = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(A)

SHA = "a" * 40
BASE_TREE = "b" * 40
COMMIT = "c" * 40
TREE = "d" * 40
BLOB = "e" * 40


def config():
    return {"schema_version": 1, "targets": {
        "Interested-Deving-1896/xnulinux": {
            "base_branch": "main",
            "allowed_path_prefixes": ["common", "docs/shared"]
        }
    }}


def proposal(**changes):
    value = {
        "change_id": "origin:stable-123",
        "repository": "Interested-Deving-1896/xnulinux",
        "plan": {"status": "planned", "operation": "candidate_pull_request"},
        "expected_base_sha": SHA,
        "source_revision": "f" * 40,
        "evidence": {
            "provenance_verified": True,
            "license_review": "approved",
            "conflict": False,
            "target_validation": "passed",
            "paths": ["common/scheduler.c"]
        },
        "files": [{"operation": "modify", "path": "common/scheduler.c", "content": "/* reviewed patch */\n"}]
    }
    value.update(changes)
    return value


class FakeAPI:
    def __init__(self, base_sha=SHA, existing=None):
        self.calls = []
        self.base_sha = base_sha
        self.existing = existing

    def request(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if "/pulls?state=all" in path:
            return self.existing or []
        if path.endswith("/git/ref/heads/fsa/shared-overlay/") or "/git/ref/heads/fsa/shared-overlay/" in path:
            raise A.AdapterError("GitHub API GET returned HTTP 404")
        if path.endswith("/git/ref/heads/main"):
            return {"object": {"sha": self.base_sha}}
        if path.endswith("/git/commits/" + SHA):
            return {"tree": {"sha": BASE_TREE}}
        if path.endswith("/git/blobs"):
            return {"sha": BLOB}
        if path.endswith("/git/trees"):
            return {"sha": TREE}
        if path.endswith("/git/commits"):
            return {"sha": COMMIT}
        if path.endswith("/git/refs"):
            return {"ref": "refs/heads/new"}
        if path.endswith("/pulls"):
            return {"number": 17, "html_url": "https://github.com/example/repo/pull/17"}
        raise AssertionError("unexpected API call: " + method + " " + path)


def test_dry_run_is_default_and_never_calls_api():
    api = FakeAPI()
    result = A.execute_proposal(config(), proposal(), api=api, live=False)
    assert result["status"] == "dry_run"
    assert result["execution"] == "none"
    assert api.calls == []
    assert result["auto_merge"] is False
    assert result["force_push"] is False


def test_rejects_non_planned_or_non_pr_operation():
    bad = proposal(plan={"status": "blocked", "operation": "none"})
    try:
        A.validate_inputs(config(), bad)
    except A.AdapterError:
        return
    raise AssertionError("blocked plan accepted")


def test_rejects_unlisted_repository():
    bad = proposal(repository="attacker/repository")
    try:
        A.validate_inputs(config(), bad)
    except A.AdapterError as exc:
        assert "allowlist" in str(exc)
        return
    raise AssertionError("unlisted target accepted")


def test_rejects_untrusted_evidence_and_path_escape():
    for evidence in (
        {"provenance_verified": False, "license_review": "approved", "conflict": False, "target_validation": "passed", "paths": ["common/scheduler.c"]},
        {"provenance_verified": True, "license_review": "unknown", "conflict": False, "target_validation": "passed", "paths": ["common/scheduler.c"]},
        {"provenance_verified": True, "license_review": "approved", "conflict": True, "target_validation": "passed", "paths": ["common/scheduler.c"]},
    ):
        try:
            A.validate_inputs(config(), proposal(evidence=evidence))
        except A.AdapterError:
            pass
        else:
            raise AssertionError("unsafe evidence accepted")
    bad = proposal(files=[{"operation": "modify", "path": "../escape", "content": "x"}])
    try:
        A.validate_inputs(config(), bad)
    except A.AdapterError:
        return
    raise AssertionError("path traversal accepted")


def test_patch_paths_must_match_evidence_exactly():
    bad = proposal(files=[{"operation": "modify", "path": "common/other.c", "content": "x"}])
    try:
        A.validate_inputs(config(), bad)
    except A.AdapterError as exc:
        assert "exactly match" in str(exc)
        return
    raise AssertionError("mismatched evidence paths accepted")


def test_live_creates_one_candidate_pr_without_merge_or_force_push():
    api = FakeAPI()
    result = A.execute_proposal(config(), proposal(), api=api, live=True)
    assert result["status"] == "created"
    assert result["pull_request_number"] == 17
    methods = [x[0] for x in api.calls]
    assert methods.count("POST") == 5
    assert methods[-1] == "POST" and api.calls[-1][1].endswith("/pulls")
    assert not any("merge" in call[1] for call in api.calls)


def test_existing_pr_is_idempotent():
    api = FakeAPI(existing=[{"number": 9, "html_url": "https://github.com/example/repo/pull/9"}])
    result = A.execute_proposal(config(), proposal(), api=api, live=True)
    assert result["status"] == "already_proposed"
    assert result["pull_request_number"] == 9
    assert len(api.calls) == 1


def test_stale_base_refuses_to_write():
    api = FakeAPI(base_sha="9" * 40)
    try:
        A.execute_proposal(config(), proposal(), api=api, live=True)
    except A.AdapterError as exc:
        assert "base moved" in str(exc)
        return
    raise AssertionError("stale base accepted")


def test_existing_branch_without_pr_is_not_adopted():
    class BranchExists(FakeAPI):
        def request(self, method, path, payload=None):
            if "/git/ref/heads/fsa/shared-overlay/" in path:
                return {"object": {"sha": COMMIT}}
            return super().request(method, path, payload)
    try:
        A.execute_proposal(config(), proposal(), api=BranchExists(), live=True)
    except A.AdapterError as exc:
        assert "refusing to adopt" in str(exc)
        return
    raise AssertionError("pre-existing branch was adopted")


def test_deterministic_branch_name():
    assert A._branch_name("stable-id") == A._branch_name("stable-id")
    assert A._branch_name("stable-id") != A._branch_name("other-id")
