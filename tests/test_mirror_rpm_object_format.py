"""Regression coverage for RPM Pages repository native Git object format."""
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "mirror-rpm.sh"


def test_rpm_pages_repository_creation_requests_sha256():
    text = SCRIPT.read_text(encoding="utf-8")
    create_block = text.split("# 2. Ensure rpm-repo exists", 1)[1].split("# 3. Clone gh-pages", 1)[0]
    assert '"hash_algorithm":"sha256"' in create_block
    assert 'gh_api POST "${API}/orgs/${TARGET_ORG}/repos"' in create_block
    assert '-d "$create_payload"' in create_block


def test_rpm_pages_script_shell_syntax_is_valid():
    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
