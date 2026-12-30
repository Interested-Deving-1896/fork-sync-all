import json
import subprocess
import sys
from pathlib import Path

from test_provider_evidence import fixture

SCRIPT = Path(__file__).parents[1] / "scripts" / "provider-acquisition-plan.py"


def run_plan(tmp_path, doc, repository=None, commit=None):
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    repository = repository or doc["repository_url"]
    commit = commit or doc["commit"]
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path),
         "--allow-repository", repository, "--allow-commit", commit],
        capture_output=True, text=True,
    )


def test_builds_offline_plan_for_explicit_repository_and_commit(tmp_path):
    doc = fixture()
    result = run_plan(tmp_path, doc)
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan["expected_commit"] == doc["commit"]
    assert plan["archive_url"] == doc["archive_url"]
    assert plan["status"] == "plan_validated_not_executed"
    assert plan["transport_policy"]["network_access_enabled"] is False
    assert plan["transport_policy"]["credentials_enabled"] is False
    assert plan["execution_policy"]["archive_extraction_enabled"] is False
    assert plan["execution_policy"]["repository_writes_enabled"] is False


def test_rejects_repository_not_on_explicit_allowlist(tmp_path):
    doc = fixture()
    result = run_plan(tmp_path, doc, repository="https://github.com/other/project")
    assert result.returncode == 1 and "allowlist" in result.stderr


def test_rejects_commit_not_on_explicit_allowlist(tmp_path):
    doc = fixture()
    result = run_plan(tmp_path, doc, commit="b" * 40)
    assert result.returncode == 1 and "allowlist" in result.stderr


def test_rejects_invalid_provider_evidence(tmp_path):
    doc = fixture()
    doc["archive_commit"] = "b" * 40
    result = run_plan(tmp_path, doc)
    assert result.returncode == 1 and "provider evidence rejected" in result.stderr


def test_plan_contains_no_executable_transport_defaults(tmp_path):
    result = run_plan(tmp_path, fixture("gitlab"))
    plan = json.loads(result.stdout)
    assert plan["transport_policy"]["redirects_enabled"] is False
    assert plan["transport_policy"]["maximum_response_bytes"] is None
    assert plan["transport_policy"]["request_timeout_seconds"] is None
    assert plan["execution_policy"]["source_execution_enabled"] is False
    assert plan["execution_policy"]["mirror_propagation_enabled"] is False
