""""Regression guards for bootstrap repository object-format parity."""
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "bootstrap-org.sh"


def test_bootstrap_checks_source_and_checkout_object_format_before_fork():
    text = SCRIPT.read_text(encoding="utf-8")
    body = text.split("fork_or_push_repo() {", 1)[1].split("\n}\n", 1)[0]
    source_check = body.index('gh_repo_hash_algorithm "${SOURCE_ORG}/${SOURCE_REPO}"')
    checkout_check = body.index('git_repo_object_format "$REPO_ROOT"')
    fork_request = body.index('"${API}/repos/${SOURCE_ORG}/${SOURCE_REPO}/forks"')
    assert source_check < checkout_check < fork_request


def test_bootstrap_verifies_fork_and_fallback_repository_format():
    text = SCRIPT.read_text(encoding="utf-8")
    body = text.split("fork_or_push_repo() {", 1)[1].split("\n}\n", 1)[0]
    assert 'gh_repo_hash_algorithm "${target_org}/${target_repo}"' in body
    assert '"hash_algorithm": sys.argv[3]' in body
    assert 'create_payload=$(python3 -c' in body
    assert '"$source_format")' in body
    assert 'gh_api POST "${API}/orgs/${target_org}/repos"' in body
    assert '-d "$create_payload"' in body
    assert 'Created repo object-format mismatch:' in body


def test_bootstrap_verifies_existing_target_before_skipping():
    text = SCRIPT.read_text(encoding="utf-8")
    body = text.split("fork_or_push_repo() {", 1)[1].split("\n}\n", 1)[0]
    target_check = body.index('gh_repo_hash_algorithm "${target_org}/${target_repo}"')
    skip = body.index("already exists with verified Git object format")
    assert target_check < skip
    assert "Existing target object-format mismatch:" in body


def test_bootstrap_shell_syntax_is_valid():
    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
"