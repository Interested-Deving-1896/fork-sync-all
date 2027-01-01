import json
import subprocess
import sys

from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "provider-evidence.py"
SHA = "a" * 40


def fixture(provider="github"):
    if provider == "github":
        repo = "https://github.com/acme/widget"
        archive = f"https://github.com/acme/widget/archive/{SHA}.tar.gz"
    else:
        repo = "https://gitlab.com/acme/widget"
        archive = f"https://gitlab.com/acme/widget/-/archive/{SHA}/widget-{SHA}.tar.gz"
    return {
        "provider": provider,
        "repository_url": repo,
        "observed_ref": "refs/heads/main",
        "commit": SHA,
        "resolved_commit": SHA,
        "archive_commit": SHA,
        "archive_url": archive,
        "observed_at": "2026-12-22T12:00:00Z",
        "metadata_source": "provider_api",
    }


def run_doc(tmp_path, doc):
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), str(path)],
                          capture_output=True, text=True)


def test_accepts_github_metadata_without_network(tmp_path):
    result = run_doc(tmp_path, fixture())
    assert result.returncode == 0
    output = json.loads(result.stdout)
    assert output["identity_and_commit_metadata_consistent"] is True
    assert output["network_accessed"] is False
    assert output["archive_downloaded"] is False


def test_accepts_gitlab_metadata_without_network(tmp_path):
    assert run_doc(tmp_path, fixture("gitlab")).returncode == 0


def test_rejects_commit_mismatch(tmp_path):
    doc = fixture()
    doc["archive_commit"] = "b" * 40
    result = run_doc(tmp_path, doc)
    assert result.returncode == 1 and "archive_commit" in result.stderr


def test_rejects_arbitrary_archive_host(tmp_path):
    doc = fixture()
    doc["archive_url"] = "https://attacker.example/acme/widget.tar.gz"
    result = run_doc(tmp_path, doc)
    assert result.returncode == 1 and "archive_url" in result.stderr


def test_rejects_github_archive_for_different_commit(tmp_path):
    doc = fixture()
    doc["archive_url"] = f"https://github.com/acme/widget/archive/{'b' * 40}.tar.gz"
    result = run_doc(tmp_path, doc)
    assert result.returncode == 1 and "exact commit" in result.stderr


def test_rejects_url_credentials_and_query(tmp_path):
    doc = fixture()
    doc["archive_url"] = f"https://user:pass@github.com/acme/widget/archive/{SHA}.tar.gz?x=1"
    result = run_doc(tmp_path, doc)
    assert result.returncode == 1


def test_rejects_secret_material(tmp_path):
    doc = fixture()
    doc["token"] = "never-allow-this"
    result = run_doc(tmp_path, doc)
    assert result.returncode == 1 and "credentials are forbidden" in result.stderr


def test_rejects_non_offset_timestamp(tmp_path):
    doc = fixture()
    doc["observed_at"] = "2026-12-22T12:00:00"
    assert run_doc(tmp_path, doc).returncode == 1


def test_rejects_gitlab_archive_path_for_wrong_project(tmp_path):
    doc = fixture("gitlab")
    doc["archive_url"] = f"https://gitlab.com/acme/other/-/archive/{SHA}/other-{SHA}.tar.gz"
    assert run_doc(tmp_path, doc).returncode == 1


def test_rejects_noncanonical_trailing_slash(tmp_path):
    doc = fixture()
    doc["repository_url"] += "/"
    assert run_doc(tmp_path, doc).returncode == 1
