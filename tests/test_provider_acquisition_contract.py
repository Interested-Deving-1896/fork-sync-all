import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "validate-provider-acquisition-contract.py"
SHA = "a" * 40


def contract(provider="github"):
    github = provider == "github"
    return {
        "schema_version": "1.0",
        "provider": provider,
        "provider_origin": "https://api.github.com" if github else "https://gitlab.com",
        "repository_url": "https://github.com/acme/widget" if github else "https://gitlab.com/acme/group/widget",
        "expected_commit": SHA,
        "archive_url": (
            f"https://github.com/acme/widget/archive/{SHA}.tar.gz"
            if github else f"https://gitlab.com/acme/group/widget/-/archive/{SHA}/widget-{SHA}.tar.gz"
        ),
        "request_timeout_seconds": 30,
        "maximum_response_bytes": 10485760,
        "redirect_policy": "same_origin_only",
        "credential_mode": "anonymous_read_only",
        "extraction_enabled": False,
        "source_execution_enabled": False,
        "repository_writes_enabled": False,
        "mirror_propagation_enabled": False,
    }


def run(tmp_path, doc):
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)


@pytest.mark.parametrize("provider", ["github", "gitlab"])
def test_accepts_exact_provider_repository_and_commit_binding(tmp_path, provider):
    result = run(tmp_path, contract(provider))
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["provider_identity_bound"] is True
    assert report["repository_identity_bound"] is True
    assert report["immutable_commit_bound"] is True
    assert report["network_accessed"] is False
    assert report["provenance_authenticated"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider_origin", "https://attacker.example"),
        ("expected_commit", "main"),
        ("repository_url", "https://github.com/other/widget"),
        ("archive_url", f"https://github.com/acme/other/archive/{SHA}.tar.gz"),
        ("archive_url", f"https://github.com/acme/widget/archive/{'b' * 40}.tar.gz"),
        ("archive_url", f"https://attacker.example/acme/widget/archive/{SHA}.tar.gz"),
        ("archive_url", f"https://github.com/acme/widget/archive/{SHA}.tar.gz?token=secret"),
        ("repository_url", "https://user:pass@github.com/acme/widget"),
    ],
)
def test_rejects_identity_or_url_mismatch(tmp_path, field, value):
    doc = contract()
    doc[field] = value
    result = run(tmp_path, doc)
    assert result.returncode == 1
    assert "rejected" in result.stderr


def test_rejects_gitlab_archive_commit_or_project_mismatch(tmp_path):
    doc = contract("gitlab")
    doc["archive_url"] = f"https://gitlab.com/acme/group/other/-/archive/{SHA}/other-{SHA}.tar.gz"
    result = run(tmp_path, doc)
    assert result.returncode == 1
    assert "bind exactly" in result.stderr


def test_rejects_noncanonical_repository_paths(tmp_path):
    doc = contract()
    doc["repository_url"] = "https://github.com/acme/../widget"
    result = run(tmp_path, doc)
    assert result.returncode == 1
    assert "unsafe path" in result.stderr
