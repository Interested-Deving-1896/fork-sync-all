import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class FSAProjectSourceRegistryTests(unittest.TestCase):
    def test_projectcenter_is_pinned_and_proposal_only(self):
        data = json.loads((ROOT / "config/agnostic-app-project/sources.json").read_text())
        self.assertEqual(data["status"], "proposal-only")
        source = data["sources"][0]
        self.assertEqual(source["id"], "gnustep-projectcenter")
        self.assertRegex(source["pinned_commit"], re.compile(r"^[0-9a-f]{40}$"))
        self.assertEqual(source["commit_signature_status"], "unsigned")
        self.assertEqual(source["activation"], "manual-review-required")


if __name__ == "__main__":
    unittest.main()
