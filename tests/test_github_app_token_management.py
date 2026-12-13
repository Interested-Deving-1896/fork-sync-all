import importlib.util
import json
import subprocess
import sys
import unittest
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


class GitHubAppTokenManagementTests(unittest.TestCase):
    def test_permission_reduction_and_expansion_are_plan_only(self):
        current = snapshot()
        desired = snapshot()
        desired["permissions"] = {"metadata": "read", "contents": "read", "actions": "read"}
        plan = module.build_plan(current, desired)
        changes = {(x["kind"], x["target"]): x for x in plan["changes"]}
        self.assertEqual(changes[("permission", "administration")]["after"], "none")
        self.assertEqual(changes[("permission", "actions")]["after"], "read")
        self.assertTrue(all(x["execution_enabled"] is False for x in plan["changes"]))
        self.assertTrue(plan["authorization_required"])

    def test_repo_event_and_feature_changes_are_reported(self):
        current, desired = snapshot(), snapshot()
        desired["repositories"] = ["repo-a", "repo-b"]
        desired["events"] = []
        desired["features"]["webhook"] = False
        plan = module.build_plan(current, desired)
        kinds = {x["kind"] for x in plan["changes"]}
        self.assertTrue({"repository_access", "webhook_event", "app_feature"} <= kinds)

    def test_rejects_secret_material_in_reference_without_echoing_it(self):
        current, desired = snapshot(), snapshot()
        current["credential_refs"][0]["credential_ref"] = "ghp_abcdefghijklmnopqrstuvwxyz012345"
        with self.assertRaises(module.PlanError) as caught:
            module.build_plan(current, desired)
        self.assertNotIn("ghp_", str(caught.exception))

    def test_rejects_identity_mismatch(self):
        current, desired = snapshot(), snapshot()
        desired["installation_id"] = 999
        with self.assertRaisesRegex(module.PlanError, "same App installation"):
            module.build_plan(current, desired)

    def test_cli_apply_is_unavailable(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            current = Path(directory) / "current.json"
            desired = Path(directory) / "desired.json"
            current.write_text(json.dumps(snapshot()), encoding="utf-8")
            desired.write_text(json.dumps(snapshot()), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--current", str(current), "--desired", str(desired), "--apply"],
                capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 2)
        self.assertIn("not implemented", result.stderr)


if __name__ == "__main__":
    unittest.main()
