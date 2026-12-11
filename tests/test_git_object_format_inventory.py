"""Safety tests for the read-only native Git object-format inventory."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit-git-object-formats.sh"


class GitObjectFormatInventoryTests(unittest.TestCase):
    def test_inventory_script_has_valid_bash_syntax(self):
        result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_inventory_is_read_only(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("gh_repo_hash_algorithm", text)
        self.assertIn("gh_api GET", text)
        self.assertNotIn("gh_api POST", text)
        self.assertNotIn("gh_api PATCH", text)
        self.assertNotIn("gh_api DELETE", text)
        self.assertNotIn("gh_create_repo", text)
        self.assertNotIn("git push", text)

    def test_inventory_reports_unknown_formats_instead_of_guessing(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('object_format="unknown"', text)
        self.assertIn('status="unavailable"', text)
        self.assertIn("verified", text)


if __name__ == "__main__":
    unittest.main()
