import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class FSAProjectSourceRegistryTests(unittest.TestCase):
    def test_registry_records_exact_source_license_consumers_and_unsigned_status(self):
        data = json.loads((ROOT / "config/agnostic-app-project/sources.json").read_text())
        self.assertEqual(data["schema_version"], "1.0")
        self.assertEqual(data["status"], "proposal-only")
        self.assertEqual(len(data["sources"]), 1)
        source = data["sources"][0]
        self.assertEqual(source["repository"], "https://github.com/Interested-Deving-1896/apps-projectcenter")
        self.assertEqual(source["branch"], "master")
        self.assertEqual(source["pinned_commit"], "15abfe7e77f10557d0f17de0eb7bf92763060bee")
        self.assertEqual(source["license"], "GPL-3.0-only")
        self.assertEqual(source["commit_signature_status"], "unsigned")
        self.assertEqual(source["consumers"], [
            "Interested-Deving-1896/btrfs-dwarfs-framework",
            "Interested-Deving-1896/KPort",
        ])
        self.assertEqual(source["activation"], "manual-review-required")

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
