import tempfile
import unittest
from pathlib import Path

from scripts.fsa_api_route_contract_audit import audit, default_route_manifests, load_routes


class ApiRouteContractAuditTests(unittest.TestCase):
    def test_auth_and_method_requirements_hold_for_shell2http(self):
        report = audit(
            [{"path": "/mutate", "script": "adapter.sh", "method": "POST", "auth": True}],
            "shell2http",
        )
        self.assertEqual(report["status"], "hold")
        self.assertFalse(report["startup_allowed_for_declared_contract"])
        self.assertIn("bearer_auth_requirement_not_enforced", report["routes"][0]["errors"])
        self.assertIn("http_method_requirement_not_enforced", report["routes"][0]["errors"])

    def test_webhook_secret_does_not_satisfy_bearer_auth_contract(self):
        report = audit(
            [{
                "path": "/mutate",
                "script": "adapter.sh",
                "method": "POST",
                "auth": True,
                "secret": "fixture-secret",
            }],
            "webhook",
        )
        route = report["routes"][0]
        self.assertEqual(route["webhook_secret_status"], "configured_header_secret")
        self.assertEqual(route["auth_status"], "not_enforced")
        self.assertIn("bearer_auth_requirement_not_enforced", route["errors"])

    def test_webhook_missing_secret_is_reported(self):
        report = audit(
            [{"path": "/hook", "script": "hook.sh", "secret": ""}],
            "webhook",
        )
        self.assertEqual(report["routes"][0]["webhook_secret_status"], "invalid_or_empty_secret")
        self.assertIn("webhook_secret_empty_or_invalid", report["routes"][0]["errors"])

    def test_duplicate_path_method_is_held(self):
        route = {"path": "/same", "script": "a.sh", "method": "POST"}
        report = audit([route, dict(route)], "cgi")
        self.assertIn("duplicate_path_method", report["routes"][1]["errors"])

    def test_unknown_backend_fails_closed(self):
        report = audit([], "unknown")
        self.assertEqual(report["status"], "unknown_backend_hold")
        self.assertFalse(report["startup_allowed_for_declared_contract"])

    def test_undeclared_requirements_are_not_reported_as_enforced(self):
        report = audit([{"path": "/health", "script": "health.sh"}], "cgi")
        self.assertEqual(report["status"], "no_declared_requirements")
        self.assertTrue(report["startup_allowed_for_declared_contract"])
        self.assertEqual(report["routes"][0]["auth_status"], "not_required")
        self.assertEqual(report["routes"][0]["method_status"], "not_declared")

    def test_missing_routes_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "routes.yml"
            manifest.write_text("version: 1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "routes list"):
                load_routes([manifest])

    def test_empty_routes_list_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "routes.yml"
            manifest.write_text("routes: []\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no routes declared"):
                load_routes([manifest])

    def test_malformed_auth_type_is_held(self):
        report = audit(
            [{"path": "/mutate", "script": "adapter.sh", "auth": "true"}],
            "cgi",
        )
        self.assertIn("invalid_auth_declaration", report["routes"][0]["errors"])
        self.assertFalse(report["startup_allowed_for_declared_contract"])

    def test_malformed_method_type_is_held(self):
        report = audit(
            [{"path": "/mutate", "script": "adapter.sh", "method": ["POST"]}],
            "cgi",
        )
        self.assertIn("invalid_method_declaration", report["routes"][0]["errors"])
        self.assertFalse(report["startup_allowed_for_declared_contract"])


    def test_default_manifests_include_enabled_sidecar_consumer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "fsa-api/config"
            config.mkdir(parents=True)
            consumer_routes = root / "fsa-api/consumer/config/routes.yml"
            consumer_routes.parent.mkdir(parents=True)
            consumer_routes.write_text("routes:\\n  - path: /api/example\\n    script: example.sh\\n", encoding="utf-8")
            (config / "fsa-consumer.yml").write_text(
                "consumer:\\n  enabled: true\\n  serve_alongside_fsa: true\\n"
                "  routes_file: fsa-api/consumer/config/routes.yml\\n",
                encoding="utf-8",
            )
            manifests = default_route_manifests(root)
            self.assertEqual(manifests[-1], consumer_routes)

    def test_enabled_sidecar_consumer_requires_routes_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "fsa-api/config"
            config.mkdir(parents=True)
            (config / "fsa-consumer.yml").write_text(
                "consumer:\\n  enabled: true\\n  serve_alongside_fsa: true\\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "requires routes_file"):
                default_route_manifests(root)


    def test_backend_script_root_mismatch_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script_root = root / "fsa-api"
            script_root.mkdir()
            report = audit(
                [{"path": "/health", "script": "adapters/meta/health.sh"}],
                "shell2http",
                script_root=script_root,
            )
            route = report["routes"][0]
            self.assertEqual(route["script_path_status"], "missing")
            self.assertIn("script_path_not_found", route["errors"])
            self.assertFalse(report["startup_allowed_for_declared_contract"])

    def test_script_path_escape_is_held(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script_root = root / "fsa-api"
            script_root.mkdir()
            report = audit(
                [{"path": "/escape", "script": "../outside.sh"}],
                "shell2http",
                script_root=script_root,
            )
            self.assertEqual(report["routes"][0]["script_path_status"], "outside_root")
            self.assertIn("script_path_outside_root", report["routes"][0]["errors"])

    def test_repository_route_manifests_are_not_mistaken_for_clean_contracts(self):
        root = Path(__file__).resolve().parents[1]
        manifests = [
            root / "fsa-api/uaa/config/routes.yml",
            root / "fsa-api/config/fsa-routes.yml",
        ]
        if not all(path.is_file() for path in manifests):
            self.skipTest("repository route manifests are unavailable")
        routes = load_routes(manifests)
        self.assertGreater(len(routes), 0)
        roots = {
            "shell2http": root / "fsa-api",
            "webhook": root / "fsa-api",
            "cgi": root / "fsa-api/uaa",
        }
        for backend, script_root in roots.items():
            with self.subTest(backend=backend):
                report = audit(routes, backend, script_root=script_root)
                self.assertEqual(report["status"], "hold")
                self.assertFalse(report["startup_allowed_for_declared_contract"])
                self.assertGreater(report["hold_count"], 0)
                missing = [
                    route for route in report["routes"]
                    if route["script_path_status"] == "missing"
                ]
                self.assertGreater(len(missing), 0)


if __name__ == "__main__":
    unittest.main()
