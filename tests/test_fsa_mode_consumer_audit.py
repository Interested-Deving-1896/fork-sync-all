import tempfile
import unittest
from pathlib import Path

from scripts.fsa_mode_consumer_audit import inventory


class ConsumerAuditTests(unittest.TestCase):
    def test_finds_mode_dispatch_and_local_workflow_consumers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".github/workflows").mkdir(parents=True)
            (root / ".github/workflows/caller.yml").write_text(
                "jobs:\n  reusable:\n    uses: ./.github/workflows/guard.yml\n"
                "    env:\n      FSA_MANAGED: true\n"
                "on:\n  workflow_dispatch:\n",
                encoding="utf-8",
            )
            result = inventory(root)
            self.assertEqual(
                result["status"],
                "repository_wide_source_scan_not_proof_of_completeness",
            )
            categories = {
                category
                for item in result["matches"]
                for hit in item["matches"]
                for category in hit["categories"]
            }
            self.assertIn("managed_mode", categories)
            self.assertIn("dispatch", categories)
            self.assertEqual(
                result["workflow_references"]["local_reusable"][0]["target"],
                "./.github/workflows/guard.yml",
            )

    def test_reports_dynamic_shell_source_and_completeness_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "scripts/run.sh").write_text(
                'source "${FSA_LIB_DIR}/mode.sh"\n'
                'gh workflow run protected.yml\n',
                encoding="utf-8",
            )
            result = inventory(root)
            self.assertTrue(result["shell_source_references"][0]["dynamic"])
            self.assertTrue(result["completeness_limitations"])
            self.assertEqual(result["scanned_readable_files"], 1)


if __name__ == "__main__":
    unittest.main()
