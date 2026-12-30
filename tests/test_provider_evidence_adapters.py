"""Offline contract and provider-adapter conformance tests."""
import unittest

from scripts.provider_evidence_adapters import (
    GitHubEvidenceAdapter, GitLabEvidenceAdapter, GitHubRestEvidenceClient,
    GitLabRestEvidenceClient, ProviderEvidenceError,
)

HEAD = "a" * 40
BASE = "b" * 40
OBSERVED = "2026-12-30T20:00:00Z"
REQUIRED_GH = [{"name": "Unit Tests", "workflow_identity": ".github/workflows/tests.yml"}]
REQUIRED_GL = [{"name": "unit-tests", "workflow_identity": "unit-tests"}]


class GitHubClient:
    def __init__(self, *, jobs=None, runs=None, source_sha=HEAD, target_sha=BASE):
        self.jobs = jobs if jobs is not None else [{"name": "Unit Tests", "status": "completed", "conclusion": "success"}]
        self.runs = runs if runs is not None else [{
            "id": 101, "run_attempt": 2, "event": "pull_request", "head_sha": HEAD,
            "path": ".github/workflows/tests.yml", "repository": {"full_name": "org/target"},
            "pull_requests": [{"number": 12, "base": {"sha": BASE}}],
        }]
        self.source_sha, self.target_sha = source_sha, target_sha

    def get_pull_request(self, repo, number):
        return {
            "number": number, "state": "open", "draft": False, "user": {"login": "contributor"},
            "head": {"repo": {"full_name": "org/source"}, "ref": "feature", "sha": HEAD},
            "base": {"repo": {"full_name": repo}, "ref": "main", "sha": BASE},
        }

    def get_branch(self, repo, branch):
        sha = self.source_sha if repo == "org/source" else self.target_sha
        return {"name": branch, "commit": {"sha": sha}, "protected": True}

    def list_workflow_runs(self, repo, head_sha, event):
        return self.runs

    def list_workflow_run_jobs(self, repo, run_id, attempt):
        return self.jobs


class GitLabClient:
    def __init__(self, *, jobs=None, pipelines=None, source_sha=HEAD, target_sha=BASE):
        self.jobs = jobs if jobs is not None else [{"id": 901, "name": "unit-tests", "status": "success"}]
        self.pipelines = pipelines if pipelines is not None else [{
            "id": 501, "source": "merge_request_event", "sha": HEAD,
        }]
        self.source_sha, self.target_sha = source_sha, target_sha

    def get_merge_request(self, project, iid):
        return {
            "iid": iid, "state": "opened", "draft": False, "author": {"username": "contributor"},
            "source_project": {"path_with_namespace": "group/source"},
            "target_project": {"path_with_namespace": project},
            "source_branch": "feature", "target_branch": "main",
            "diff_refs": {"head_sha": HEAD, "base_sha": "c" * 40, "start_sha": BASE},
        }

    def get_branch(self, project, branch):
        sha = self.source_sha if project == "group/source" else self.target_sha
        return {"name": branch, "commit": {"id": sha}, "protected": True}

    def list_merge_request_pipelines(self, project, iid):
        return self.pipelines

    def list_pipeline_jobs(self, project, pipeline_id):
        return self.jobs


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, headers, timeout):
        self.calls.append({"url": url, "headers": headers, "timeout": timeout})
        if not self.responses:
            raise AssertionError("unexpected provider GET")
        import json
        body, response_headers = self.responses.pop(0)
        return json.dumps(body).encode("utf-8"), response_headers


class ProviderAdapterTests(unittest.TestCase):
    def test_github_adapter_binds_exact_pr_refs_and_workflow_attempt(self):
        result = GitHubEvidenceAdapter(GitHubClient()).collect(
            "org/target", 12, REQUIRED_GH, OBSERVED
        )
        self.assertEqual(result["request"]["provider"], "github")
        self.assertEqual(result["request"]["expected_head_sha"], HEAD)
        self.assertEqual(result["request"]["expected_target_sha"], BASE)
        self.assertTrue(result["branch"]["comparison_consistent"])
        self.assertEqual(result["head"]["required_checks"][0]["run_id"], 101)
        self.assertEqual(result["head"]["required_checks"][0]["run_attempt"], 2)
        self.assertEqual(result["head"]["checks"][0]["event"], "pull_request")
        self.assertEqual(result["head"]["checks"][0]["conclusion"], "success")

    def test_github_adapter_rejects_missing_required_check(self):
        with self.assertRaisesRegex(ProviderEvidenceError, "exactly one is required"):
            GitHubEvidenceAdapter(GitHubClient(jobs=[])).collect(
                "org/target", 12, REQUIRED_GH, OBSERVED
            )

    def test_github_adapter_rejects_ambiguous_retry_evidence(self):
        runs = [
            {"id": 101, "run_attempt": 1, "event": "pull_request", "head_sha": HEAD,
             "path": ".github/workflows/tests.yml", "repository": {"full_name": "org/target"},
             "pull_requests": [{"number": 12, "base": {"sha": BASE}}]},
            {"id": 101, "run_attempt": 2, "event": "pull_request", "head_sha": HEAD,
             "path": ".github/workflows/tests.yml", "repository": {"full_name": "org/target"},
             "pull_requests": [{"number": 12, "base": {"sha": BASE}}]},
        ]
        with self.assertRaisesRegex(ProviderEvidenceError, "exactly one is required"):
            GitHubEvidenceAdapter(GitHubClient(runs=runs)).collect(
                "org/target", 12, REQUIRED_GH, OBSERVED
            )

    def test_github_adapter_rejects_runs_for_another_pr_with_same_head_and_base(self):
        runs = [{
            "id": 103, "run_attempt": 1, "event": "pull_request", "head_sha": HEAD,
            "path": ".github/workflows/tests.yml", "repository": {"full_name": "org/target"},
            "pull_requests": [{"number": 99, "base": {"sha": BASE}}],
        }]
        with self.assertRaises(ProviderEvidenceError):
            GitHubEvidenceAdapter(GitHubClient(runs=runs)).collect(
                "org/target", 12, REQUIRED_GH, OBSERVED
            )

    def test_github_adapter_ignores_wrong_event_or_head(self):
        runs = [
            {"id": 1, "run_attempt": 1, "event": "push", "head_sha": HEAD,
             "path": ".github/workflows/tests.yml"},
            {"id": 2, "run_attempt": 1, "event": "pull_request", "head_sha": "c" * 40,
             "path": ".github/workflows/tests.yml"},
        ]
        with self.assertRaises(ProviderEvidenceError):
            GitHubEvidenceAdapter(GitHubClient(runs=runs)).collect(
                "org/target", 12, REQUIRED_GH, OBSERVED
            )

    def test_gitlab_adapter_binds_mr_event_and_job_identity(self):
        result = GitLabEvidenceAdapter(GitLabClient()).collect(
            "group/target", 7, REQUIRED_GL, OBSERVED
        )
        self.assertEqual(result["request"]["provider"], "gitlab")
        self.assertEqual(result["request"]["expected_head_sha"], HEAD)
        self.assertEqual(result["request"]["expected_target_sha"], BASE)
        self.assertTrue(result["branch"]["comparison_consistent"])
        self.assertEqual(result["head"]["required_checks"][0]["run_id"], 901)
        self.assertEqual(result["head"]["required_checks"][0]["run_attempt"], 1)
        self.assertEqual(result["head"]["checks"][0]["event"], "merge_request")
        self.assertEqual(result["head"]["checks"][0]["conclusion"], "success")

    def test_gitlab_adapter_rejects_wrong_pipeline_source_or_sha(self):
        pipelines = [
            {"id": 501, "source": "push", "sha": HEAD},
            {"id": 502, "source": "merge_request_event", "sha": "c" * 40},
        ]
        with self.assertRaises(ProviderEvidenceError):
            GitLabEvidenceAdapter(GitLabClient(pipelines=pipelines)).collect(
                "group/target", 7, REQUIRED_GL, OBSERVED
            )

    def test_both_adapters_mark_moved_branch_refs_inconsistent(self):
        github = GitHubEvidenceAdapter(GitHubClient(source_sha="c" * 40)).collect(
            "org/target", 12, REQUIRED_GH, OBSERVED
        )
        gitlab = GitLabEvidenceAdapter(GitLabClient(source_sha="c" * 40)).collect(
            "group/target", 7, REQUIRED_GL, OBSERVED
        )
        self.assertFalse(github["branch"]["comparison_consistent"])
        self.assertFalse(gitlab["branch"]["comparison_consistent"])

    def test_adapter_snapshots_validate_against_shared_evidence_schema(self):
        import json
        from pathlib import Path
        import jsonschema

        schema = json.loads((Path(__file__).resolve().parents[1] / "schemas" / "provider-evidence-snapshot.schema.json").read_text())
        validator = jsonschema.Draft202012Validator(schema)
        for snapshot in (
            GitHubEvidenceAdapter(GitHubClient()).collect("org/target", 12, REQUIRED_GH, OBSERVED),
            GitLabEvidenceAdapter(GitLabClient()).collect("group/target", 7, REQUIRED_GL, OBSERVED),
        ):
            validator.validate(snapshot)

    def test_operational_binding_contract_requires_provider_specific_identity(self):
        import json
        from pathlib import Path
        import jsonschema

        schema = json.loads((Path(__file__).resolve().parents[1] / "schemas" / "domain-engine-workflow-binding.schema.json").read_text())
        validator = jsonschema.Draft202012Validator(schema)
        github_binding = {
            "status": "operational", "provider": "github_actions", "repository": "org/repo",
            "workflow_identity": ".github/workflows/ci.yml", "workflow_file": ".github/workflows/ci.yml",
            "invocation": "pull_request", "event_types": ["pull_request"], "role": "operational",
            "authorization": {"authority": "#1011", "required": True, "mode": "read_only"},
            "verification": "Exact head and base read-back", "verification_contract": {
                "exact_head": True, "exact_base": True, "postcondition": "exact-head CI is successful"
            }, "safety_mode": "read_only"
        }
        gitlab_binding = {
            "status": "operational", "provider": "gitlab_ci", "repository": "group/repo",
            "workflow_identity": "unit-tests", "job_name": "unit-tests",
            "invocation": "merge_request_event", "event_types": ["merge_request_event"], "role": "operational",
            "authorization": {"authority": "#1011", "required": True, "mode": "read_only"},
            "verification": "Exact head and base read-back", "verification_contract": {
                "exact_head": True, "exact_base": True, "postcondition": "exact-head CI is successful"
            }, "safety_mode": "read_only"
        }
        validator.validate(github_binding)
        validator.validate(gitlab_binding)
        incomplete = dict(github_binding)
        incomplete.pop("workflow_file")
        self.assertTrue(list(validator.iter_errors(incomplete)))
        validation_only = dict(github_binding, role="validation_only")
        self.assertTrue(list(validator.iter_errors(validation_only)))
        mismatched_mode = dict(github_binding, authorization={
            "authority": "#1011", "required": True, "mode": "operation_bound"
        })
        self.assertTrue(list(validator.iter_errors(mismatched_mode)))

    def test_github_rest_client_uses_get_only_auth_and_complete_pagination(self):
        transport = FakeTransport([
            ({"number": 12}, {}),
            ({"total_count": 2, "workflow_runs": [{"id": 1}]}, {}),
            ({"total_count": 2, "workflow_runs": [{"id": 2}]}, {}),
        ])
        client = GitHubRestEvidenceClient("gh-read-only-token", transport=transport)
        self.assertEqual(client.get_pull_request("org/repo", 12)["number"], 12)
        runs = client.list_workflow_runs("org/repo", HEAD, "pull_request")
        self.assertEqual([run["id"] for run in runs], [1, 2])
        self.assertTrue(all(call["headers"]["Authorization"] == "Bearer gh-read-only-token" for call in transport.calls))
        self.assertTrue(all("/repos/org/repo/" in call["url"] for call in transport.calls))
        self.assertIn("page=2", transport.calls[-1]["url"])

    def test_gitlab_rest_client_encodes_project_and_follows_next_page(self):
        transport = FakeTransport([
            ([{"id": 501}], {"X-Next-Page": "2"}),
            ([{"id": 502}], {"X-Next-Page": "0"}),
        ])
        client = GitLabRestEvidenceClient("https://gitlab.example/api/v4", "gl-read-api-token", transport=transport)
        pipelines = client.list_merge_request_pipelines("group/subgroup/repo", 9)
        self.assertEqual([pipeline["id"] for pipeline in pipelines], [501, 502])
        self.assertTrue(all("/projects/group%2Fsubgroup%2Frepo/" in call["url"] for call in transport.calls))
        self.assertTrue(all(call["headers"]["PRIVATE-TOKEN"] == "gl-read-api-token" for call in transport.calls))
        self.assertIn("page=2", transport.calls[-1]["url"])

    def test_gitlab_rest_client_rejects_non_https_base_url(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            GitLabRestEvidenceClient("http://gitlab.example/api/v4", "token", transport=FakeTransport([]))

    def test_duplicate_required_policy_is_rejected(self):
        with self.assertRaisesRegex(ProviderEvidenceError, "duplicate required-check policy"):
            GitHubEvidenceAdapter(GitHubClient()).collect(
                "org/target", 12, REQUIRED_GH + REQUIRED_GH, OBSERVED
            )


if __name__ == "__main__":
    unittest.main()
