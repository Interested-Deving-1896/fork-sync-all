import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "git-transport-plan.py"
SPEC = importlib.util.spec_from_file_location("git_transport_plan", SCRIPT)
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)

SHA_A = "a" * 40
SHA_B = "b" * 40


class GitTransportPlanTests(unittest.TestCase):
    def setUp(self):
        self.plan = {
            "status": "planned", "dry_run": True, "apply": False,
            "operations": [
                {"ref": "refs/heads/main", "action": "fast_forward",
                 "source_sha": SHA_B, "expected_old_sha": SHA_A},
                {"ref": "refs/heads/feature", "action": "create",
                 "source_sha": SHA_B, "expected_old_sha": None},
                {"ref": "refs/heads/stable", "action": "no_op",
                 "source_sha": SHA_A, "expected_old_sha": SHA_A},
                {"ref": "refs/heads/unsafe", "action": "manual_review",
                 "source_sha": SHA_B, "expected_old_sha": SHA_A},
            ],
        }

    def test_preview_is_dry_run_and_lease_protected(self):
        self.plan["status"] = "manual_review"
        result = ENGINE.build_preview(self.plan, "origin", ["refs/heads/main", "refs/heads/feature"])
        self.assertEqual(len(result["operations"]), 2)
        main = result["operations"][0]
        self.assertIn("--dry-run", main["argv"])
        self.assertIn("--force-with-lease=refs/heads/main:" + SHA_A, main["argv"])
        self.assertFalse(result["safety"]["git_push_invoked"])

    def test_mixed_plan_requires_explicit_ref_selection(self):
        self.plan["status"] = "manual_review"
        with self.assertRaises(ValueError):
            ENGINE.build_preview(self.plan, "origin", [])

    def test_explicit_safe_subset_can_be_previewed(self):
        self.plan["status"] = "manual_review"
        result = ENGINE.build_preview(self.plan, "origin", ["refs/heads/main"])
        self.assertEqual(len(result["operations"]), 1)

    def test_unreviewed_action_is_rejected(self):
        with self.assertRaises(ValueError):
            ENGINE.build_preview(self.plan, "origin", ["refs/heads/unsafe"])

    def test_remote_url_is_rejected(self):
        with self.assertRaises(ValueError):
            ENGINE.build_preview(self.plan, "https://example.invalid/repo.git", [])

    def test_apply_plan_is_rejected(self):
        self.plan["apply"] = True
        with self.assertRaises(ValueError):
            ENGINE.build_preview(self.plan, "origin", [])


if __name__ == "__main__":
    unittest.main()
