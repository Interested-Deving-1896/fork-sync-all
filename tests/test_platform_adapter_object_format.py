import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEST_SCRIPT = ROOT / "scripts/tests/test-platform-adapter-object-format.sh"


def test_platform_adapter_git_object_format_contract() -> None:
    result = subprocess.run(
        ["bash", str(TEST_SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "platform-adapter Git object-format contract: ok" in result.stdout

def test_platform_sync_detects_source_before_create_and_verifies_destination() -> None:
    script = (ROOT / "scripts/git-platform-sync.sh").read_text()
    body = script.split("_sync_repo() {", 1)[1].split("\n}", 1)[0]
    assert body.index("git clone --bare") < body.index("pa_local_git_object_format")
    assert body.index("pa_local_git_object_format") < body.index("pa_create_repo")
    assert body.index("pa_repo_object_format") < body.index("_git_push_retry")
    assert "pa_git_object_format_supported" in body


def test_clone_org_detects_and_verifies_format_before_any_push() -> None:
    script = (ROOT / "scripts/clone-org.sh").read_text()
    body = script.split("clone_and_push() {", 1)[1].split("\n}\n\n# ── Main", 1)[0]
    assert body.index("git clone") < body.index("git_repo_object_format")
    assert body.index("git_repo_object_format") < body.index("gh_create_repo")
    assert body.index("gh_repo_hash_algorithm") < body.index("push_branches_encoded")
    assert "object-format mismatch" in body.lower()


def test_platform_adapter_does_not_assume_non_github_format_support() -> None:
    adapter = (ROOT / "scripts/includes/platform-adapter.sh").read_text()
    assert '[[ "$PA_PLATFORM" == "github" && "$PA_HOST" == "https://github.com" ]]' in adapter
    assert '"${PA_API}/repos/${org}/${repo}/hash-algorithm"' in adapter
    assert "No verified Git object-format creation contract" in adapter
    assert '"hash_algorithm":sys.argv[3]' in adapter

def test_platform_sync_distinguishes_missing_from_unknown_destination() -> None:
    script = (ROOT / "scripts/git-platform-sync.sh").read_text()
    adapter = (ROOT / "scripts/includes/platform-adapter.sh").read_text()
    assert "target_exists_rc" in script
    assert '[[ "$PA_LAST_HTTP_CODE" == "404" ]] && return 1' in adapter
    assert "return 2" in adapter
    assert "refusing create" in adapter
