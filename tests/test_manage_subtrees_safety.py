import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "manage-subtrees.sh"


class ManageSubtreesSafetyTests(unittest.TestCase):
    def test_mutation_commands_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.yml"
            manifest.write_text("subtrees: []\nsubmodules: []\numbrella:\n  enabled: false\n", encoding="utf-8")
            env = os.environ.copy()
            env.update({"MANIFEST": str(manifest), "DRY_RUN": "false"})
            for command in ("sync", "umbrella-init", "update-submodules", "add-subtree", "pull-subtree", "add-submodule"):
                result = subprocess.run(["bash", str(SCRIPT), command], env=env, text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0, command)
                self.assertIn("disabled pending writer-safety remediation", result.stderr)

    def test_status_remains_read_only_and_available(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.yml"
            manifest.write_text("subtrees: []\nsubmodules: []\numbrella:\n  enabled: false\n", encoding="utf-8")
            env = os.environ.copy()
            env.update({"MANIFEST": str(manifest), "DRY_RUN": "false"})
            result = subprocess.run(["bash", str(SCRIPT), "status"], env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Subtree status", result.stderr)


if __name__ == "__main__":
    unittest.main()
