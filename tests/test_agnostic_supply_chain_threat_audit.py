import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "supply_chain_audit", ROOT / "scripts" / "agnostic-supply-chain-threat-audit.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


class SupplyChainThreatAuditTests(unittest.TestCase):
    def test_detects_compromised_pymilvus_pin_without_importing_it(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "requirements.txt"
            path.write_text("pymilvus==3.0.6\n", encoding="utf-8")
            report = MODULE.audit([Path(directory)])
        self.assertEqual(report["findings_count"], 1)
        self.assertEqual(report["findings"][0]["severity"], "critical")
        self.assertFalse(report["packages_installed_or_imported"])


    def test_detects_multiline_poetry_or_uv_lock_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "poetry.lock"
            path.write_text(
                '[[package]]\\nname = "pymilvus"\\nversion = "3.0.6"\\n',
                encoding="utf-8",
            )
            report = MODULE.audit([Path(directory)])
        self.assertEqual(report["findings_count"], 1)
        self.assertEqual(report["findings"][0]["severity"], "critical")

    def test_detects_malicious_marker_and_c2_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "incident.log"
            path.write_text(
                "Supply chain injection: pymilvus\n131.162.125.176:8080\n",
                encoding="utf-8",
            )
            report = MODULE.audit([Path(directory)])
        self.assertEqual(report["findings_count"], 2)

    def test_detects_known_artifact_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "artifact.sha256"
            path.write_text(
                "cb09b05151f251c0daa552122b8e9a61922ff305102dc9ffdd46d9973daaed8d  pymilvus.whl\n",
                encoding="utf-8",
            )
            report = MODULE.audit([Path(directory)])
        self.assertEqual(report["findings_count"], 1)
        self.assertEqual(report["findings"][0]["severity"], "high")

    def test_clean_files_return_no_known_ioc_not_a_clean_bill_of_health(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "requirements.txt").write_text(
                "requests==2.32.0\n", encoding="utf-8"
            )
            report = MODULE.audit([Path(directory)])
        self.assertEqual(report["status"], "no_known_ioc_detected")
        self.assertTrue(report["limitations"])

    def test_report_is_explicitly_offline_and_non_executing(self):
        with tempfile.TemporaryDirectory() as directory:
            report = MODULE.audit([Path(directory)])
        self.assertEqual(report["mode"], "offline-read-only")
        self.assertFalse(report["network_access_enabled"])
        self.assertFalse(report["execution_enabled"])
        self.assertFalse(report["packages_installed_or_imported"])


if __name__ == "__main__":
    unittest.main()
