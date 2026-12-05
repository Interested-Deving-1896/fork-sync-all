"""Regression tests for FSA Pinned Version / Version Pinned engines."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "version-pin-engine.py"
SHA = "0123456789abcdef0123456789abcdef01234567"


class VersionPinEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.config = self.root / "pins.json"
        self.workflows = self.root / "workflows"
        self.workflows.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def write_config(self, pins=None, mode="audit"):
        self.config.write_text(json.dumps({
            "schema_version": "1.0",
            "policy": {"mode": mode},
            "pins": pins or []
        }), encoding="utf-8")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                              capture_output=True, text=True, check=False)

    def pin(self, status="approved"):
        pin = {"id": "checkout", "kind": "github_action", "uses": "actions/checkout",
               "version": "v4", "commit": SHA, "status": status,
               "reason": "Pin action to reviewed immutable source"}
        if status == "approved":
            pin["approval"] = {"approved_by": "maintainer", "reference": "PR-123"}
        return pin

    def test_valid_empty_pin_set(self):
        self.write_config()
        result = self.run_cli("validate", "--config", self.config)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_short_commit(self):
        pin = self.pin()
        pin["commit"] = "abc123"
        self.write_config([pin])
        result = self.run_cli("validate", "--config", self.config)
        self.assertEqual(result.returncode, 2)
        self.assertIn("40-character", result.stderr)

    def test_approved_pin_requires_approval_evidence(self):
        pin = self.pin()
        del pin["approval"]
        self.write_config([pin])
        result = self.run_cli("validate", "--config", self.config)
        self.assertEqual(result.returncode, 2)
        self.assertIn("approval", result.stderr)

    def test_rejects_invalid_pin_id(self):
        pin = self.pin()
        pin["id"] = "../checkout"
        self.write_config([pin])
        result = self.run_cli("validate", "--config", self.config)
        self.assertEqual(result.returncode, 2)
        self.assertIn(".id", result.stderr)

    def test_rejects_non_string_or_blank_version(self):
        for version in ("   ", 4, None):
            with self.subTest(version=version):
                pin = self.pin()
                pin["version"] = version
                self.write_config([pin])
                result = self.run_cli("validate", "--config", self.config)
                self.assertEqual(result.returncode, 2)
                self.assertIn(".version", result.stderr)

    def test_rejects_short_reason(self):
        pin = self.pin()
        pin["reason"] = "short"
        self.write_config([pin])
        result = self.run_cli("validate", "--config", self.config)
        self.assertEqual(result.returncode, 2)
        self.assertIn(".reason", result.stderr)

    def test_rejects_malformed_approval_metadata(self):
        pin = self.pin()
        pin["approval"] = {"approved_by": ["maintainer"], "reference": ""}
        self.write_config([pin])
        result = self.run_cli("validate", "--config", self.config)
        self.assertEqual(result.returncode, 2)
        self.assertIn(".approval", result.stderr)

    def test_rejects_duplicate_pin_ids(self):
        first = self.pin()
        second = self.pin()
        second["uses"] = "actions/setup-python"
        self.write_config([first, second])
        result = self.run_cli("validate", "--config", self.config)
        self.assertEqual(result.returncode, 2)
        self.assertIn("duplicate pin id", result.stderr)

    def test_rejects_non_string_policy_mode_without_crashing(self):
        self.write_config(mode=["strict"])
        result = self.run_cli("validate", "--config", self.config)
        self.assertEqual(result.returncode, 2)
        self.assertIn("policy", result.stderr)

    def test_rejects_non_string_pin_status_without_crashing(self):
        pin = self.pin()
        pin["status"] = ["approved"]
        self.write_config([pin])
        result = self.run_cli("validate", "--config", self.config)
        self.assertEqual(result.returncode, 2)
        self.assertIn(".status", result.stderr)

    def test_rejects_unknown_schema_fields(self):
        pin = self.pin()
        pin["unreviewed_override"] = True
        self.write_config([pin])
        result = self.run_cli("validate", "--config", self.config)
        self.assertEqual(result.returncode, 2)
        self.assertIn("unsupported fields", result.stderr)

    def test_audit_reports_mutable_reference_without_blocking(self):
        self.write_config()
        (self.workflows / "ci.yml").write_text("steps:\n  uses: actions/checkout@v4\n")
        result = self.run_cli("verify", "--config", self.config,
                              "--workflow-dir", self.workflows, "--mode", "audit")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mutable_or_unpinned_reference", result.stdout)

    def test_strict_blocks_mutable_reference(self):
        self.write_config(mode="strict")
        (self.workflows / "ci.yml").write_text("steps:\n  uses: actions/checkout@v4\n")
        result = self.run_cli("verify", "--config", self.config,
                              "--workflow-dir", self.workflows)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('"blocked": true', result.stdout)

    def test_exact_approved_commit_passes(self):
        self.write_config([self.pin()], mode="strict")
        (self.workflows / "ci.yml").write_text(
            f"steps:\n  uses: actions/checkout@{SHA}\n")
        result = self.run_cli("verify", "--config", self.config,
                              "--workflow-dir", self.workflows)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"finding_count": 0', result.stdout)

    def test_propose_writes_unapproved_reviewable_pin(self):
        output = self.root / "proposal.json"
        result = self.run_cli("propose", "--uses", "actions/checkout",
                              "--version", "v4", "--commit", SHA,
                              "--reason", "Pin to a reviewed upstream revision",
                              "--actor", "maintainer", "--output", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        proposal = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(proposal["status"], "proposed")
        self.assertNotIn("approval", proposal)

    def test_propose_refuses_canonical_baseline_path(self):
        canonical = SCRIPT.parents[1] / "config" / "version-pins.json"
        before = canonical.read_text(encoding="utf-8")
        result = self.run_cli("propose", "--uses", "actions/checkout",
                              "--version", "v4", "--commit", SHA,
                              "--reason", "Pin to a reviewed upstream revision",
                              "--actor", "maintainer", "--output", canonical)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(canonical.read_text(encoding="utf-8"), before)

    def test_propose_refuses_to_overwrite_existing_proposal(self):
        output = self.root / "proposal.json"
        output.write_text("keep this proposal", encoding="utf-8")
        result = self.run_cli("propose", "--uses", "actions/checkout",
                              "--version", "v4", "--commit", SHA,
                              "--reason", "Pin to a reviewed upstream revision",
                              "--actor", "maintainer", "--output", output)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(output.read_text(encoding="utf-8"), "keep this proposal")


    def test_parser_finds_nested_quoted_uses_and_ignores_comments(self):
        self.write_config()
        (self.workflows / "ci.yml").write_text(
            "# uses: actions/ignored@v1\njobs:\n  build:\n    steps:\n"
            "      - name: checkout\n        uses: \"actions/checkout@v4\" # comment\n",
            encoding="utf-8")
        result = self.run_cli("verify", "--config", self.config,
                              "--workflow-dir", self.workflows, "--mode", "audit")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["finding_count"], 1)
        self.assertIn('"line": 6', result.stdout)

    def test_parser_expands_yaml_aliases(self):
        self.write_config()
        (self.workflows / "ci.yml").write_text(
            "jobs:\n  build:\n    steps:\n      - &checkout\n"
            "        uses: actions/checkout@v4\n"
            "  test:\n    steps:\n      - *checkout\n",
            encoding="utf-8")
        result = self.run_cli("verify", "--config", self.config,
                              "--workflow-dir", self.workflows, "--mode", "audit")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["finding_count"], 2)

    def test_parser_rejects_duplicate_yaml_keys(self):
        self.write_config()
        (self.workflows / "ci.yml").write_text(
            "jobs:\n  build:\n    steps:\n      - uses: actions/checkout@v4\n"
            "        uses: actions/setup-python@v5\n",
            encoding="utf-8")
        result = self.run_cli("verify", "--config", self.config,
                              "--workflow-dir", self.workflows, "--mode", "audit")
        self.assertEqual(result.returncode, 2)
        self.assertIn("duplicate YAML mapping key", result.stderr)

    def test_parser_rejects_malformed_yaml(self):
        self.write_config()
        (self.workflows / "ci.yml").write_text("jobs: [unterminated\n", encoding="utf-8")
        result = self.run_cli("verify", "--config", self.config,
                              "--workflow-dir", self.workflows, "--mode", "audit")
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot parse workflow YAML", result.stderr)

    def test_parser_rejects_non_scalar_uses(self):
        self.write_config()
        (self.workflows / "ci.yml").write_text(
            "jobs:\n  build:\n    steps:\n      - uses:\n          - actions/checkout@v4\n",
            encoding="utf-8")
        result = self.run_cli("verify", "--config", self.config,
                              "--workflow-dir", self.workflows, "--mode", "audit")
        self.assertEqual(result.returncode, 2)
        self.assertIn("non-scalar uses value", result.stderr)


if __name__ == "__main__":
    unittest.main()
