import importlib.util
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "github-app-token-management.py"
spec = importlib.util.spec_from_file_location("github_app_token_management", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = module
spec.loader.exec_module(module)


def snapshot():
    return {
        "schema_version": "1.0", "app_id": 123, "installation_id": 456,
        "account": "example-owner", "repository_selection": "selected",
        "repositories": ["repo-a"],
        "permissions": {"metadata": "read", "contents": "read", "administration": "write"},
        "events": ["push"], "features": {"oauth": True, "device_flow": True, "webhook": True},
        "credential_refs": [{"credential_ref": "secret://github/app-key", "kind": "app_private_key", "status": "present"}],
    }


def test_permission_reduction_and_expansion_are_plan_only():
    current = snapshot()
    desired = snapshot()
    desired["permissions"] = {"metadata": "read", "contents": "read", "actions": "read"}
    plan = module.build_plan(current, desired)
    changes = {(x["kind"], x["target"]): x for x in plan["changes"]}
    assert changes[("permission", "administration")]["after"] == "unknown"
    assert changes[("permission", "actions")]["after"] == "read"
    assert all(x["execution_enabled"] is False for x in plan["changes"])
    assert plan["authorization_required"] is True


def test_repo_event_and_feature_changes_are_reported():
    current, desired = snapshot(), snapshot()
    desired["repositories"] = ["repo-a", "repo-b"]
    desired["events"] = []
    desired["features"]["webhook"] = False
    plan = module.build_plan(current, desired)
    kinds = {x["kind"] for x in plan["changes"]}
    assert {"repository_access", "webhook_event", "app_feature"} <= kinds


def test_rejects_secret_material_in_reference_without_echoing_it():
    current, desired = snapshot(), snapshot()
    current["credential_refs"][0]["credential_ref"] = "ghp_abcdefghijklmnopqrstuvwxyz012345"
    try:
        module.build_plan(current, desired)
    except module.PlanError as exc:
        assert "ghp_" not in str(exc)
    else:
        raise AssertionError("secret-like credential reference must be rejected")


def test_rejects_identity_mismatch():
    current, desired = snapshot(), snapshot()
    desired["installation_id"] = 999
    try:
        module.build_plan(current, desired)
    except module.PlanError as exc:
        assert "same App installation" in str(exc)
    else:
        raise AssertionError("mismatched installation must be rejected")


def test_cli_apply_is_unavailable(tmp_path):
    current, desired = tmp_path / "current.json", tmp_path / "desired.json"
    current.write_text(json.dumps(snapshot()), encoding="utf-8")
    desired.write_text(json.dumps(snapshot()), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--current", str(current), "--desired", str(desired), "--apply"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "not implemented" in result.stderr
