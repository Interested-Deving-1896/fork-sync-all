"""Safety tests for the read-only native Git object-format inventory."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit-git-object-formats.sh"


def test_inventory_script_has_valid_bash_syntax():
    result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_inventory_is_read_only():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "gh_repo_hash_algorithm" in text
    assert "gh_api GET" in text
    assert "gh_api POST" not in text
    assert "gh_api PATCH" not in text
    assert "gh_api DELETE" not in text
    assert "gh_create_repo" not in text
    assert "git push" not in text


def test_inventory_reports_unknown_formats_instead_of_guessing():
    text = SCRIPT.read_text(encoding="utf-8")
    assert 'object_format="unknown"' in text
    assert 'status="unavailable"' in text
    assert "verified" in text
