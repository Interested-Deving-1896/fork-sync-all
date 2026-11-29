import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "git-history-sync-plan.py"
SPEC = importlib.util.spec_from_file_location("git_history_sync_plan", SCRIPT)
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True).stdout.strip()


class GitHistorySyncPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source, self.destination = self.root / "source", self.root / "destination"
        for repo in (self.source, self.destination):
            repo.mkdir()
            git(repo, "init", "-q")
            git(repo, "config", "user.name", "FSA Test")
            git(repo, "config", "user.email", "fsa-test@example.invalid")
        (self.source / "README.md").write_text("base\n")
        git(self.source, "add", "README.md")
        git(self.source, "commit", "-qm", "base")
        git(self.source, "branch", "-M", "main")
        git(self.source, "remote", "add", "destination", str(self.destination))
        git(self.source, "push", "-q", "destination", "main")

    def tearDown(self):
        self.tmp.cleanup()

    def inventories(self):
        return ENGINE.inventory(str(self.source)), ENGINE.inventory(str(self.destination))

    def policy(self, **overrides):
        value = {"dry_run": True, "apply": False, "allow_create_refs": False,
                 "allow_create_tags": False, "allow_non_fast_forward": False,
                 "allow_delete_refs": False}
        value.update(overrides)
        return value

    def test_equal_histories_are_noop(self):
        source, destination = self.inventories()
        result = ENGINE.plan(source, destination, self.policy())
        main = next(x for x in result["operations"] if x["ref"] == "refs/heads/main")
        self.assertEqual(main["action"], "no_op")

    def test_fast_forward_is_classified_without_mutation(self):
        (self.source / "README.md").write_text("next\n")
        git(self.source, "commit", "-qam", "next")
        source, destination = self.inventories()
        result = ENGINE.plan(source, destination, self.policy())
        main = next(x for x in result["operations"] if x["ref"] == "refs/heads/main")
        self.assertEqual(main["action"], "fast_forward")
        self.assertFalse(result["safety"]["remote_refs_mutated"])

    def test_divergent_history_is_conflict(self):
        (self.source / "source.txt").write_text("source\n")
        git(self.source, "add", "source.txt")
        git(self.source, "commit", "-qm", "source change")
        (self.destination / "destination.txt").write_text("destination\n")
        git(self.destination, "add", "destination.txt")
        git(self.destination, "commit", "-qm", "destination change")
        git(self.destination, "update-ref", "refs/heads/main", "HEAD")
        source, destination = self.inventories()
        result = ENGINE.plan(source, destination, self.policy())
        main = next(x for x in result["operations"] if x["ref"] == "refs/heads/main")
        self.assertEqual(main["action"], "conflict")

    def test_missing_branch_requires_explicit_create_policy(self):
        git(self.source, "branch", "feature")
        source, destination = self.inventories()
        result = ENGINE.plan(source, destination, self.policy())
        feature = next(x for x in result["operations"] if x["ref"] == "refs/heads/feature")
        self.assertEqual(feature["action"], "manual_review")
        result = ENGINE.plan(source, destination, self.policy(allow_create_refs=True))
        feature = next(x for x in result["operations"] if x["ref"] == "refs/heads/feature")
        self.assertEqual(feature["action"], "create")

    def test_destination_only_ref_is_preserved(self):
        git(self.destination, "branch", "keep-me", "refs/heads/main")
        source, destination = self.inventories()
        result = ENGINE.plan(source, destination, self.policy())
        item = next(x for x in result["operations"] if x["ref"] == "refs/heads/keep-me")
        self.assertEqual(item["action"], "manual_review")
        self.assertEqual(item["reason"], "destination_only_ref_preserved")

    def test_apply_mode_is_rejected(self):
        source, destination = self.inventories()
        with self.assertRaises(ENGINE.EngineError):
            ENGINE.plan(source, destination, self.policy(dry_run=False, apply=True))

    def test_shallow_history_is_not_claimed_verified(self):
        (self.source / "README.md").write_text("next\n")
        git(self.source, "commit", "-qam", "next")
        source, destination = self.inventories()
        source["shallow"] = True
        result = ENGINE.plan(source, destination, self.policy())
        main = next(x for x in result["operations"] if x["ref"] == "refs/heads/main")
        self.assertEqual(main["action"], "manual_review")



    def test_identical_tree_with_different_commit_history_is_conflict(self):
        tree = git(self.source, "rev-parse", "refs/heads/main^{tree}")
        alternate = git(self.destination, "commit-tree", tree, "-m", "same tree, different history")
        git(self.destination, "update-ref", "refs/heads/main", alternate)
        source, destination = self.inventories()
        self.assertNotEqual(source["history_digest"], destination["history_digest"])
        result = ENGINE.plan(source, destination, self.policy())
        main = next(x for x in result["operations"] if x["ref"] == "refs/heads/main")
        self.assertEqual(main["action"], "conflict")

    def test_equal_refs_with_shallow_history_are_not_fully_verified(self):
        source, destination = self.inventories()
        source["shallow"] = True
        destination["shallow"] = True
        result = ENGINE.plan(source, destination, self.policy())
        self.assertEqual(result["status"], "manual_review")
        self.assertEqual(result["history_verification"], "incomplete_shallow_history")
        self.assertEqual(source["coverage"]["object_payloads"], "not_checked")


if __name__ == "__main__":
    unittest.main()
