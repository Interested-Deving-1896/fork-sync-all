import base64
import unittest

from scripts.github_main_tree import GitHubAPIError, MainTreeGitHubCollector


class FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def get(self, path):
        self.calls.append(path)
        value = self.responses.get(path)
        if isinstance(value, Exception):
            raise value
        if value is None:
            raise AssertionError("unexpected request: " + path)
        return value


def metadata():
    return {"id": 42, "default_branch": "main"}


def commit():
    return {"sha": "a" * 40, "commit": {"tree": {"sha": "b" * 40}}}


class GitHubCollectorTests(unittest.TestCase):
    def test_resolves_default_branch_and_pins_commit_and_tree(self):
        fake = FakeClient({
            "/repos/acme/project": metadata(),
            "/repos/acme/project/commits/main": commit(),
            "/repos/acme/project/git/trees/" + "b" * 40 + "?recursive=1": {
                "truncated": False,
                "tree": [{"path": "README.md", "mode": "100644", "type": "blob", "sha": "c" * 40, "size": 12}],
            },
        })
        snapshot = MainTreeGitHubCollector(fake).collect("acme/project")
        self.assertEqual(snapshot["repository"]["default_branch"], "main")
        self.assertEqual(snapshot["commit_sha"], "a" * 40)
        self.assertEqual(snapshot["tree_sha"], "b" * 40)
        self.assertTrue(snapshot["coverage"]["complete"])
        self.assertEqual(snapshot["entries"][0]["ownership"]["classifications"][0]["class"], "unknown")

    def test_explicit_ref_is_url_encoded_and_recorded(self):
        fake = FakeClient({
            "/repos/acme/project": metadata(),
            "/repos/acme/project/commits/release%2F1": commit(),
            "/repos/acme/project/git/trees/" + "b" * 40 + "?recursive=1": {"truncated": False, "tree": []},
        })
        snapshot = MainTreeGitHubCollector(fake).collect("acme/project", "release/1")
        self.assertEqual(snapshot["ref"], "release/1")

    def test_recursive_truncation_falls_back_to_per_tree_walk(self):
        root = "b" * 40
        child = "d" * 40
        fake = FakeClient({
            "/repos/acme/project": metadata(),
            "/repos/acme/project/commits/main": commit(),
            "/repos/acme/project/git/trees/" + root + "?recursive=1": {"truncated": True, "tree": []},
            "/repos/acme/project/git/trees/" + root: {"truncated": False, "tree": [
                {"path": "docs", "mode": "040000", "type": "tree", "sha": child},
                {"path": "README.md", "mode": "100644", "type": "blob", "sha": "c" * 40, "size": 4},
            ]},
            "/repos/acme/project/git/trees/" + child: {"truncated": False, "tree": [
                {"path": "guide.md", "mode": "100644", "type": "blob", "sha": "e" * 40, "size": 5},
            ]},
        })
        snapshot = MainTreeGitHubCollector(fake).collect("acme/project")
        self.assertTrue(snapshot["coverage"]["complete"])
        self.assertEqual([x["path"] for x in snapshot["entries"]], ["README.md", "docs", "docs/guide.md"])

    def test_unavailable_subtree_never_reports_complete(self):
        root = "b" * 40
        child = "d" * 40
        fake = FakeClient({
            "/repos/acme/project": metadata(),
            "/repos/acme/project/commits/main": commit(),
            "/repos/acme/project/git/trees/" + root + "?recursive=1": {"truncated": True, "tree": []},
            "/repos/acme/project/git/trees/" + root: {"truncated": False, "tree": [
                {"path": "docs", "mode": "040000", "type": "tree", "sha": child},
            ]},
            "/repos/acme/project/git/trees/" + child: GitHubAPIError("not accessible"),
        })
        snapshot = MainTreeGitHubCollector(fake).collect("acme/project")
        self.assertFalse(snapshot["coverage"]["complete"])
        self.assertEqual(snapshot["coverage"]["unavailable_paths"], ["docs/"])

    def test_tree_request_budget_fails_closed(self):
        fake = FakeClient({
            "/repos/acme/project": metadata(),
            "/repos/acme/project/commits/main": commit(),
            "/repos/acme/project/git/trees/" + "b" * 40 + "?recursive=1": {"truncated": True, "tree": []},
        })
        collector = MainTreeGitHubCollector(fake, max_tree_requests=1)
        snapshot = collector.collect("acme/project")
        self.assertFalse(snapshot["coverage"]["complete"])
        self.assertTrue(snapshot["coverage"]["unavailable_paths"])

    def test_gitlinks_are_recorded_without_initialization(self):
        fake = FakeClient({
            "/repos/acme/project": metadata(),
            "/repos/acme/project/commits/main": commit(),
            "/repos/acme/project/git/trees/" + "b" * 40 + "?recursive=1": {"truncated": False, "tree": [
                {"path": "vendor/module", "mode": "160000", "type": "commit", "sha": "c" * 40},
            ]},
        })
        snapshot = MainTreeGitHubCollector(fake).collect("acme/project")
        self.assertEqual(snapshot["entries"][0]["mode"], "160000")
        self.assertFalse(any("submodule" in call for call in fake.calls))

    def test_repository_selector_is_validated(self):
        with self.assertRaises(ValueError):
            MainTreeGitHubCollector(FakeClient({})).collect("../bad/repo")


if __name__ == "__main__":
    unittest.main()
