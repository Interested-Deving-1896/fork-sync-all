"""Canonical FSA mode must not depend on a PAT or repository variable."""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "scripts" / "includes" / "fsa-mode.sh"

def test_canonical_repository_is_managed_without_credentials():
    env = os.environ.copy()
    for key in ("GH_TOKEN", "FSA_MANAGED", "REPO_OWNER", "GITHUB_REPOSITORY_OWNER"):
        env.pop(key, None)
    env["GITHUB_REPOSITORY"] = "Interested-Deving-1896/fork-sync-all"
    result = subprocess.run(
        ["bash", "-c", 'source "$1"; fsa_is_managed', "_", str(HELPER)],
        env=env, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert "Canonical control plane" in result.stderr

def test_noncanonical_repository_without_token_remains_autonomous():
    env = os.environ.copy()
    for key in ("GH_TOKEN", "FSA_MANAGED", "REPO_OWNER", "GITHUB_REPOSITORY_OWNER"):
        env.pop(key, None)
    env["GITHUB_REPOSITORY"] = "example-consumer/project"
    result = subprocess.run(
        ["bash", "-c", 'source "$1"; fsa_is_managed', "_", str(HELPER)],
        env=env, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    assert "No GH_TOKEN" in result.stderr
