import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.fsa_mode_consumer_audit import inventory


class ConsumerAuditTests(unittest.TestCase):
    def test_finds_mode_dispatch_and_local_workflow_consumers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".github/workflows").mkdir(parents=True)
            (root / ".github/workflows/caller.yml").write_text(
                "jobs:\\n  reusable:\\n    uses: ./.github/workflows/guard.yml\\n"
                "    env:\\n      FSA_MANAGED: true\\n"
                "on:\\n  workflow_dispatch:\\n",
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
                'source "${FSA_LIB_DIR}/mode.sh"\\n'
                "gh workflow run protected.yml\\n",
                encoding="utf-8",
            )
            result = inventory(root)
            self.assertTrue(result["shell_source_references"][0]["dynamic"])
            self.assertTrue(result["completeness_limitations"])
            self.assertEqual(result["scanned_readable_files"], 1)

    def test_reports_oversized_files_instead_of_silently_omitting_them(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "large.py").write_text("x" * 32, encoding="utf-8")
            with patch("scripts.fsa_mode_consumer_audit.MAX_FILE_BYTES", 16):
                result = inventory(root)
            self.assertEqual(result["oversized_files_excluded"], ["large.py"])
            self.assertEqual(result["scanned_readable_files"], 0)

    def test_reports_symlinks_without_following_targets(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            root = Path(directory)
            target = Path(outside) / "external.py"
            target.write_text("FSA_MANAGED = True\\n", encoding="utf-8")
            try:
                (root / "external-link.py").symlink_to(target)
                (root / "broken-link.py").symlink_to(root / "missing.py")
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is unavailable on this platform")
            result = inventory(root)
            self.assertEqual(
                result["symlink_paths_excluded"],
                ["broken-link.py", "external-link.py"],
            )
            self.assertEqual(result["scanned_readable_files"], 0)
            self.assertEqual(result["matches"], [])


if __name__ == "__main__":
    unittest.main()
