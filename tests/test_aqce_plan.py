import importlib.util
import pathlib
import unittest

MODULE_PATH = pathlib.Path(__file__).parents[1] / "scripts" / "aqce-plan.py"
SPEC = importlib.util.spec_from_file_location("aqce_plan", MODULE_PATH)
aqce = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(aqce)


class AqcePlanTests(unittest.TestCase):
    def request(self, kind="mock"):
        return {
            "schema_version": "1.0",
            "circuit": {"format": "openqasm3", "source": "OPENQASM 3;"},
            "backend": {"id": "aqce.test", "kind": kind,
                        "capabilities": ["openqasm3"]}
        }

    def test_mock_plan_is_deterministic_and_never_executes(self):
        req = self.request()
        first = aqce.plan(req)
        self.assertEqual(first, aqce.plan(req))
        self.assertEqual(first["status"], "planned")
        self.assertEqual(first["execution"], "none")
        self.assertIsNone(first["result"])

    def test_provider_backend_is_blocked(self):
        result = aqce.plan(self.request("provider"))
        self.assertEqual(result["status"], "blocked")
        self.assertIn("remote_execution_disabled_by_policy", result["errors"])
        self.assertEqual(result["execution"], "none")

    def test_missing_capability_fails_closed(self):
        req = self.request()
        req["backend"]["capabilities"] = []
        result = aqce.plan(req)
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(any("backend_missing_required_capabilities" in e
                            for e in result["errors"]))

    def test_unknown_feature_fails_closed(self):
        req = self.request()
        req["circuit"]["features"] = ["dynamic-circuit"]
        result = aqce.plan(req)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("dynamic-circuit", result["missing_capabilities"])

    def test_credentials_are_not_consumed(self):
        req = self.request()
        req["credential_ref"] = "secret://not-used"
        result = aqce.plan(req)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("credential_references_not_consumed_by_offline_planner",
                      result["errors"])

    def test_invalid_shots_are_blocked(self):
        req = self.request()
        req["shots"] = 0
        self.assertIn("shots_must_be_integer_between_1_and_1000000000",
                      aqce.plan(req)["errors"])

    def test_unhashable_format_is_blocked_not_raised(self):
        req = self.request()
        req["circuit"]["format"] = ["openqasm3"]
        self.assertEqual(aqce.plan(req)["status"], "blocked")

    def test_unknown_fields_are_blocked(self):
        req = self.request()
        req["provider_token"] = "never-accept"
        self.assertIn("unknown_request_fields", aqce.plan(req)["errors"])

    def test_source_is_hashed_not_echoed(self):
        result = aqce.plan(self.request())
        self.assertNotIn("OPENQASM 3;", str(result))
        self.assertEqual(len(result["circuit"]["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
