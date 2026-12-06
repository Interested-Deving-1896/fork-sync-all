import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class FsaAgnosticShellBinaryContractTests(unittest.TestCase):
    def test_vendored_schema_is_valid_json_and_has_safe_operations(self):
        schema = json.loads((ROOT / "fsa-api/schema/agnostic-shell-binary.schema.json").read_text())
        self.assertEqual(schema["properties"]["engine"]["const"], "agnostic-shell-binary")
        self.assertEqual(schema["properties"]["operation"]["enum"], ["inspect", "validate", "plan"])
        policy = schema["properties"]["policy"]["properties"]
        for key in ("network", "execute_artifact", "install_artifact", "allow_obfuscation"):
            self.assertIs(policy[key]["const"], False)

    def test_result_schema_preserves_status_and_evidence_invariants(self):
        schema = json.loads((ROOT / "fsa-api/schema/agnostic-shell-binary-result.schema.json").read_text())
        self.assertEqual(schema["properties"]["status"]["enum"], [
            "succeeded", "validation_failed", "unsupported_target", "policy_denied",
            "toolchain_unavailable", "isolation_failed", "build_failed", "evidence_failed"
        ])
        self.assertEqual(
            set(schema["allOf"][0]["then"]["required"]),
            {"toolchain", "artifact", "runtime_dependencies", "evidence"}
        )
        self.assertEqual(schema["properties"]["execution"]["const"], "not-performed")
        self.assertEqual(schema["properties"]["network"]["const"], "disabled")
        self.assertEqual(schema["properties"]["artifact"]["properties"]["path"]["pattern"],
                         "^(?!/)(?!.*(?:^|/)\\.\\.?(/|$))[A-Za-z0-9._/-]+$")

    def test_fsa_declaration_is_disabled_and_has_no_writers(self):
        config = (ROOT / "fsa-api/config/agnostic-shell-binary.yml").read_text()
        for expected in (
            "enabled: false", "state: contract_only", "build: false",
            "execute_artifact: false", "install_artifact: false",
            "deploy_artifact: false", "network_access: false",
            "route_registered: false", "workflow_registered: false",
            "provider_reads: false", "writer_enabled: false",
            "issue: 1011", "bypass_allowed: false"
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, config)

    def test_documentation_keeps_payload_features_out_of_scope(self):
        docs = (ROOT / "fsa-api/docs/agnostic-shell-binary-engine.md").read_text().lower()
        self.assertIn("contract-only and disabled", docs)
        self.assertIn("excluded", docs)
        self.assertIn("#1011", docs)


if __name__ == "__main__":
    unittest.main()
