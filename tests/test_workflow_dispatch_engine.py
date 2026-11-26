"""Contract and safety tests for the provider-neutral Workflow Dispatch Engine."""
import importlib.util
import pathlib
import sys
import unittest

MODULE_PATH = pathlib.Path(__file__).parents[1] / "scripts" / "workflow_dispatch_engine.py"
spec = importlib.util.spec_from_file_location("workflow_dispatch_engine", MODULE_PATH)
engine_module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = engine_module
spec.loader.exec_module(engine_module)


class FakeProvider:
    def __init__(self):
        self.dispatch_calls = []
        self.workflows = [engine_module.WorkflowDescriptor(
            provider="github", repository="owner/repo", workflow_id="build.yml",
            name="Build", source=".github/workflows/build.yml", dispatchable=True,
            triggers=("workflow_dispatch",),
            inputs=(engine_module.WorkflowInput("target", required=True),
                    engine_module.WorkflowInput("api_token", default="sensitive-default"),
                    engine_module.WorkflowInput("dry_run", input_type="boolean", default=True),
                    engine_module.WorkflowInput("mode", input_type="choice",
                                                choices=("safe", "full"), default="safe")),
        ), engine_module.WorkflowDescriptor(
            provider="github", repository="owner/repo", workflow_id="release.yml",
            name="Release", source=".github/workflows/release.yml", dispatchable=True,
            triggers=("workflow_dispatch",), protected=True,
        )]

    def list_workflows(self, repository):
        return [w for w in self.workflows if w.repository == repository]

    def dispatch(self, workflow, ref, inputs, request_id):
        self.dispatch_calls.append((workflow.workflow_id, ref, inputs, request_id))
        return {"accepted": True, "run_id": "123", "run_url": "https://example.invalid/runs/123",
                "token": "do-not-leak"}

    def get_run(self, repository, run_id):
        return {"status": "completed", "conclusion": "success", "access_token": "hidden"}


def make_engine():
    provider = FakeProvider()
    policy = engine_module.DispatchPolicy(
        allowed_providers=("github",), allowed_repositories=("owner/repo",),
        allowed_refs=("main",),
    )
    return engine_module.WorkflowDispatchEngine({"github": provider}, policy), provider


class WorkflowDispatchEngineTests(unittest.TestCase):
    def test_catalog_is_read_only_and_redacts_secrets(self):
        engine, provider = make_engine()
        result = engine.catalog("github", "owner/repo")
        self.assertEqual(len(result), 2)
        token_input = next(item for item in result[0]["inputs"] if item["name"] == "api_token")
        self.assertEqual(token_input["default"], "[REDACTED]")
        self.assertEqual(provider.dispatch_calls, [])

    def test_plan_never_dispatches(self):
        engine, provider = make_engine()
        result = engine.plan("github", "owner/repo", "build.yml", "main",
                             {"target": "amd64"})
        self.assertEqual(result["state"], "planned")
        self.assertFalse(result["dispatch_performed"])
        self.assertEqual(provider.dispatch_calls, [])

    def test_dispatch_defaults_to_dry_run(self):
        engine, provider = make_engine()
        result = engine.dispatch("github", "owner/repo", "build.yml", "main",
                                 {"target": "amd64"})
        self.assertTrue(result["dry_run"])
        self.assertEqual(provider.dispatch_calls, [])

    def test_live_dispatch_requires_explicit_authorization(self):
        engine, provider = make_engine()
        with self.assertRaisesRegex(engine_module.DispatchError, "authorization"):
            engine.dispatch("github", "owner/repo", "build.yml", "main",
                            {"target": "amd64"}, dry_run=False, request_id="req-1")
        self.assertEqual(provider.dispatch_calls, [])

    def test_protected_dispatch_requires_exact_confirmation(self):
        engine, provider = make_engine()
        with self.assertRaisesRegex(engine_module.DispatchError, "exact confirmation"):
            engine.dispatch("github", "owner/repo", "release.yml", "main",
                            authorized=True, dry_run=False, request_id="req-2")
        self.assertEqual(provider.dispatch_calls, [])

    def test_dispatch_acceptance_is_not_claimed_as_completed_run(self):
        engine, provider = make_engine()
        result = engine.dispatch("github", "owner/repo", "build.yml", "main",
                                 {"target": "amd64"}, authorized=True,
                                 dry_run=False, request_id="req-3")
        self.assertEqual(result["state"], "run_correlated")
        self.assertEqual(result["provider_run_id"], "123")
        self.assertEqual(result["provider_response"]["token"], "[REDACTED]")
        self.assertEqual(len(provider.dispatch_calls), 1)

    def test_duplicate_request_id_is_not_dispatched_twice(self):
        engine, provider = make_engine()
        args = ("github", "owner/repo", "build.yml", "main")
        kwargs = {"inputs": {"target": "amd64"}, "authorized": True,
                  "dry_run": False, "request_id": "req-4"}
        engine.dispatch(*args, **kwargs)
        with self.assertRaisesRegex(engine_module.DispatchError, "duplicate"):
            engine.dispatch(*args, **kwargs)
        self.assertEqual(len(provider.dispatch_calls), 1)

    def test_unknown_inputs_are_rejected_before_mutation(self):
        engine, provider = make_engine()
        with self.assertRaisesRegex(engine_module.DispatchError, "unsupported"):
            engine.plan("github", "owner/repo", "build.yml", "main",
                        {"target": "amd64", "unexpected": "x"})
        self.assertEqual(provider.dispatch_calls, [])

    def test_required_input_is_enforced(self):
        engine, _ = make_engine()
        with self.assertRaisesRegex(engine_module.DispatchError, "required"):
            engine.plan("github", "owner/repo", "build.yml", "main", {})

    def test_input_types_and_choices_are_enforced(self):
        engine, _ = make_engine()
        with self.assertRaisesRegex(engine_module.DispatchError, "boolean"):
            engine.plan("github", "owner/repo", "build.yml", "main",
                        {"target": "amd64", "dry_run": "true"})
        with self.assertRaisesRegex(engine_module.DispatchError, "choice"):
            engine.plan("github", "owner/repo", "build.yml", "main",
                        {"target": "amd64", "mode": "unsafe"})

    def test_unknown_or_non_dispatchable_workflows_are_rejected(self):
        engine, _ = make_engine()
        with self.assertRaisesRegex(engine_module.DispatchError, "unknown"):
            engine.plan("github", "owner/repo", "missing.yml", "main")
        provider = engine.providers["github"]
        provider.workflows[0] = engine_module.WorkflowDescriptor(
            provider="github", repository="owner/repo", workflow_id="build.yml",
            name="Build", source=".github/workflows/build.yml", dispatchable=False)
        with self.assertRaisesRegex(engine_module.DispatchError, "does not declare"):
            engine.plan("github", "owner/repo", "build.yml", "main")

    def test_provider_repository_and_ref_allowlists_fail_closed(self):
        engine, _ = make_engine()
        with self.assertRaisesRegex(engine_module.DispatchError, "allowlist"):
            engine.catalog("github", "other/repo")
        with self.assertRaisesRegex(engine_module.DispatchError, "allowlist"):
            engine.plan("github", "owner/repo", "build.yml", "feature")

    def test_provider_mismatch_from_adapter_fails_closed(self):
        engine, provider = make_engine()
        provider.workflows[0] = engine_module.WorkflowDescriptor(
            provider="gitlab", repository="owner/repo", workflow_id="build.yml",
            name="Build", source=".github/workflows/build.yml", dispatchable=True)
        with self.assertRaisesRegex(engine_module.DispatchError, "mismatched"):
            engine.plan("github", "owner/repo", "build.yml", "main")

    def test_status_is_a_separate_read_operation(self):
        engine, _ = make_engine()
        result = engine.status("github", "owner/repo", "123")
        self.assertEqual(result["state"], "run_observed")
        self.assertEqual(result["run"]["access_token"], "[REDACTED]")


if __name__ == "__main__":
    unittest.main()
