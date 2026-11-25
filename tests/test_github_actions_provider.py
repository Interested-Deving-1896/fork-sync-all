import base64
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "scripts"))
from workflow_dispatch_engine import DispatchError, WorkflowDescriptor
from github_actions_provider import GitHubActionsProvider


def yaml_loader(_):
    return {"on": {"workflow_dispatch": {"inputs": {
        "target": {"required": True, "type": "string"},
        "mode": {"type": "choice", "options": ["safe", "full"], "default": "safe"},
    }}, "push": {}}, "name": "Build"}


class Transport:
    def __init__(self):
        self.calls = []
        self.workflow_response = {"workflows": [{"id": 77, "name": "Build", "path": ".github/workflows/build.yml", "state": "active"}]}
        self.workflow_pages = {}
        self.content_response = {"encoding": "base64", "content": base64.b64encode(b"name: Build\non: workflow_dispatch\n").decode()}
        self.dispatch_response = None
        self.run_response = {"id": 123, "status": "completed", "conclusion": "success", "token": "never-return"}

    def __call__(self, method, path, json_body=None):
        self.calls.append((method, path, json_body))
        if method == "GET" and "/actions/workflows?" in path:
            page = int(path.rsplit("page=", 1)[1])
            return self.workflow_pages.get(page, self.workflow_response if page == 1 else {"workflows": []})
        if method == "GET" and "/contents/" in path:
            return self.content_response
        if method == "POST":
            return self.dispatch_response
        if method == "GET" and path.endswith("/actions/runs/123"):
            return self.run_response
        raise AssertionError((method, path))


class GitHubActionsProviderTests(unittest.TestCase):
    def setUp(self):
        self.transport = Transport()
        self.provider = GitHubActionsProvider(self.transport, yaml_loader)

    def test_discovery_reads_workflow_file_and_normalizes_dispatch_inputs(self):
        workflows = self.provider.list_workflows("owner/repo")
        self.assertEqual(len(workflows), 1)
        self.assertTrue(workflows[0].dispatchable)
        self.assertEqual(workflows[0].inputs[0].name, "target")
        self.assertEqual(workflows[0].inputs[1].choices, ("safe", "full"))
        self.assertTrue(all(call[0] == "GET" for call in self.transport.calls))

    def test_discovery_paginates_until_a_short_page(self):
        self.transport.workflow_pages = {
            1: {"workflows": [{} for _ in range(100)]},
            2: {"workflows": [{"id": 88, "name": "Second page",
                               "path": ".github/workflows/second.yml", "state": "active"}]},
        }
        workflows = self.provider.list_workflows("owner/repo")
        self.assertEqual([item.workflow_id for item in workflows], ["88"])
        page_calls = [call[1] for call in self.transport.calls
                      if "/actions/workflows?" in call[1]]
        self.assertEqual(len(page_calls), 2)
        self.assertTrue(page_calls[1].endswith("page=2"))

    def test_default_loader_uses_safe_yaml_parser_when_available(self):
        import yaml
        provider = GitHubActionsProvider(self.transport)
        self.assertEqual(provider._yaml_loader("name: Safe"), {"name": "Safe"})

    def test_dispatch_posts_only_ref_and_inputs_and_accepts_empty_204(self):
        workflow = WorkflowDescriptor("github", "owner/repo", "77", "Build",
                                      ".github/workflows/build.yml", True)
        result = self.provider.dispatch(workflow, "main", {"target": "amd64"}, "req-1")
        self.assertTrue(result["accepted"])
        self.assertIsNone(result["run_id"])
        method, path, body = self.transport.calls[-1]
        self.assertEqual(method, "POST")
        self.assertTrue(path.endswith("/actions/workflows/77/dispatches"))
        self.assertEqual(body, {"ref": "main", "inputs": {"target": "amd64"}})

    def test_unexpected_dispatch_body_fails_closed(self):
        self.transport.dispatch_response = {"accepted": True}
        workflow = WorkflowDescriptor("github", "owner/repo", "77", "Build",
                                      ".github/workflows/build.yml", True)
        with self.assertRaisesRegex(DispatchError, "unexpected response"):
            self.provider.dispatch(workflow, "main", {}, "req-2")

    def test_run_lookup_validates_id_and_returns_allowlisted_fields(self):
        run = self.provider.get_run("owner/repo", "123")
        self.assertEqual(run["conclusion"], "success")
        self.assertNotIn("token", run)
        with self.assertRaisesRegex(DispatchError, "numeric"):
            self.provider.get_run("owner/repo", "abc")

    def test_repository_and_provider_mismatch_fail_closed(self):
        with self.assertRaisesRegex(DispatchError, "owner/name"):
            self.provider.list_workflows("../repo")
        workflow = WorkflowDescriptor("gitlab", "owner/repo", "77", "Build", "file", True)
        with self.assertRaisesRegex(DispatchError, "non-GitHub"):
            self.provider.dispatch(workflow, "main", {}, "req-3")


if __name__ == "__main__":
    unittest.main()
