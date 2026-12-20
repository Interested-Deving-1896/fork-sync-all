import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from scripts.agnostic_integration_harness import IntegrationError, run_integration, validate_integration

class IntegrationHarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.checkout = self.root / "uaapi"
        self.checkout.mkdir()
        subprocess.run(["git", "-C", str(self.checkout), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(self.checkout), "config", "user.email", "test@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(self.checkout), "config", "user.name", "Test"], check=True)
        (self.checkout / "fixture.txt").write_text("fixture")
        subprocess.run(["git", "-C", str(self.checkout), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.checkout), "commit", "-qm", "fixture"], check=True)
        self.sha = subprocess.run(["git", "-C", str(self.checkout), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        self.component = {"id": "uaapi", "repository": "owner/uaapi", "revision": self.sha, "checkout": "uaapi"}
        self.harness = {"schema_id": "org.fsa.agnostic-harness", "schema_version": "1.0.0",
          "harness_id": "uaapi-contract", "component": {"repository": "owner/uaapi", "revision": self.sha},
          "workspace": ".", "steps": [{"id": "smoke", "argv": ["python3", "-c", "print('ok')"]}]}
        (self.root / "uaapi.json").write_text(json.dumps(self.harness))
        self.spec = {"schema_id": "org.fsa.agnostic-integration-harness", "schema_version": "1.0.0",
          "components": [self.component],
          "harnesses": [{"id": "uaapi-contract", "component_id": "uaapi", "manifest": "uaapi.json"}]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_plan_verifies_actual_checkout_and_reports_pin(self):
        report = run_integration(self.spec, self.root)
        self.assertEqual(report["mode"], "plan")
        self.assertEqual(report["results"][0]["component_revision"], self.sha)
        self.assertEqual(report["results"][0]["verified_checkout_head"], self.sha)
        self.assertTrue(report["results"][0]["checkout_revision_verified"])
        self.assertFalse(report["execution"]["network_fetch"])

    def test_executes_component_harness_after_checkout_verification(self):
        report = run_integration(self.spec, self.root, execute=True)
        self.assertEqual(report["summary"]["passed"], 1)

    def test_mismatched_harness_component_pin_fails(self):
        bad = json.loads(json.dumps(self.harness))
        bad["component"]["revision"] = "c" * 40
        (self.root / "uaapi.json").write_text(json.dumps(bad))
        report = run_integration(self.spec, self.root, execute=True)
        self.assertEqual(report["summary"]["failed"], 1)

    def test_checkout_head_mismatch_fails_closed(self):
        bad = json.loads(json.dumps(self.spec))
        bad["components"][0]["revision"] = "c" * 40
        with self.assertRaises(IntegrationError):
            run_integration(bad, self.root)

    def test_non_git_checkout_fails_closed(self):
        (self.root / "plain").mkdir()
        bad = json.loads(json.dumps(self.spec))
        bad["components"][0]["checkout"] = "plain"
        with self.assertRaises(IntegrationError):
            run_integration(bad, self.root)

    def test_missing_checkout_fails_closed(self):
        bad = json.loads(json.dumps(self.spec))
        bad["components"][0]["checkout"] = "missing"
        with self.assertRaises(IntegrationError):
            run_integration(bad, self.root)

    def test_dependency_order_is_enforced(self):
        bad = json.loads(json.dumps(self.spec))
        bad["harnesses"] = [{"id": "first", "component_id": "uaapi", "manifest": "uaapi.json", "depends_on": ["later"]}]
        with self.assertRaises(IntegrationError):
            validate_integration(bad)

    def test_component_revision_must_be_immutable(self):
        bad = json.loads(json.dumps(self.spec))
        bad["components"][0]["revision"] = "main"
        with self.assertRaises(IntegrationError):
            validate_integration(bad)

if __name__ == "__main__":
    unittest.main()
