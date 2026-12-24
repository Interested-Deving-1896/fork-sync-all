"""Offline tests for the Incus + BDFS plan-only contract."""
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLANNER = ROOT / "scripts" / "incus-bdfs-plan.py"
FIXTURE = ROOT / "tests" / "fixtures" / "incus-bdfs-execution-profile.plan-only.json"


def run_profile(tmp_path, profile):
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(profile), encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(PLANNER), str(path)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_fixture_produces_deterministic_plan_without_side_effects():
    profile = load_fixture()
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first_dir.mkdir()
    second_dir.mkdir()
    first = run_profile(first_dir, profile)
    second = run_profile(second_dir, profile)

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert first.stdout == second.stdout
    plan = json.loads(first.stdout)
    assert plan["execution_state"] == "not_started"
    assert plan["side_effects"] is False
    assert plan["mode"] == "plan-only"
    assert plan["profile_id"] == profile["profile_id"]


def test_execute_mode_is_rejected_even_with_authorization_reference(tmp_path):
    profile = load_fixture()
    profile["mode"] = "execute"
    profile["authorization_ref"] = "fixture://authorization/approved"

    result = run_profile(tmp_path, profile)

    assert result.returncode == 2
    assert "only mode=plan-only is supported" in result.stderr
    assert result.stdout == ""


def test_invalid_bdfs_manifest_digest_is_rejected(tmp_path):
    profile = load_fixture()
    profile["bdfs"]["manifest_digest"] = "sha256:not-a-digest"

    result = run_profile(tmp_path, profile)

    assert result.returncode == 2
    assert "bdfs.manifest_digest" in result.stderr


def test_boolean_resource_limit_is_not_accepted_as_integer(tmp_path):
    profile = load_fixture()
    profile["resources"]["cpu"] = True

    result = run_profile(tmp_path, profile)

    assert result.returncode == 2
    assert "resources.cpu" in result.stderr
