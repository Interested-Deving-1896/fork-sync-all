"""Offline contract tests for the Agnostic Dedicated Feature Branch Engine."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("adfb_engine", ROOT / "scripts" / "adfb_engine.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

SHA = "a" * 40
OTHER = "b" * 40


def request(**changes):
    value = {
        "schema_version": 1,
        "operation_id": "op-2026-0001",
        "repository": {"provider": "github", "owner": "Interested-Deving-1896", "name": "fork-sync-all"},
        "base_ref": "refs/heads/main",
        "base_sha": SHA,
        "purpose": "adfb implementation",
    }
    value.update(changes)
    return value


class FakeProvider:
    def __init__(self, refs=None, fail_after_create=False, wrong_readback=None):
        self.refs = dict(refs or {})
        self.fail_after_create = fail_after_create
        self.wrong_readback = wrong_readback
        self.create_calls = 0

    def read_ref(self, repository, ref):
        if ref == "refs/heads/main":
            return self.refs.get(ref, SHA)
        return self.refs.get(ref)

    def create_ref(self, repository, ref, sha):
        self.create_calls += 1
        if ref in self.refs:
            raise RuntimeError("already exists")
        self.refs[ref] = sha
        if self.fail_after_create:
            raise TimeoutError("response lost after provider accepted create")


class AllowExactDecision:
    def verify(self, decision, expected):
        return decision == {"verified": True, "expected": expected}


class ADFBTests(unittest.TestCase):
    def test_request_requires_exact_base_sha(self):
        with self.assertRaises(MODULE.RequestError):
            MODULE.validate_request(request(base_sha="main"))

    def test_request_rejects_boolean_schema_version(self):
        with self.assertRaises(MODULE.RequestError):
            MODULE.validate_request(request(schema_version=True))

    def test_base_ref_must_be_full_branch_ref(self):
        for value in ("main", "refs/tags/v1.0.0", "refs/heads/"):
            with self.subTest(value=value), self.assertRaises(MODULE.RequestError):
                MODULE.validate_request(request(base_ref=value))

    def test_base_ref_rejects_git_forbidden_components(self):
        for value in ("refs/heads/a..b", "refs/heads/a//b", "refs/heads/.hidden",
                      "refs/heads/trailing.", "refs/heads/name.lock",
                      "refs/heads/name with space", "refs/heads/name@{1}"):
            with self.subTest(value=value), self.assertRaises(MODULE.RequestError):
                MODULE.validate_request(request(base_ref=value))

    def test_branch_name_rejects_git_forbidden_components(self):
        for value in ("../escape", "feature//name", ".hidden", "feature/name.lock",
                      "feature/trailing.", "feature/name with space", "feature/name@{1}"):
            with self.subTest(value=value), self.assertRaises(MODULE.RequestError):
                MODULE.validate_request(request(branch_name=value))

    def test_identity_fields_are_trimmed_after_nonblank_validation(self):
        normalized = MODULE.validate_request(request(
            operation_id=" op-1 ",
            repository={"provider": "github", "owner": " owner ", "name": " repo "},
            purpose=" purpose ",
        ))
        self.assertEqual("op-1", normalized["operation_id"])
        self.assertEqual({"provider": "github", "owner": "owner", "name": "repo"},
                         normalized["repository"])
        self.assertEqual("purpose", normalized["purpose"])

    def test_branch_name_is_deterministic_and_collision_resistant(self):
        one = MODULE.branch_name_for(MODULE.validate_request(request()))
        two = MODULE.branch_name_for(MODULE.validate_request(request()))
        other = MODULE.branch_name_for(MODULE.validate_request(request(operation_id="op-2")))
        self.assertEqual(one, two)
        self.assertNotEqual(one, other)
        self.assertTrue(one.startswith("fsa/adfb-implementation-"))

    def test_supplied_valid_name_is_preserved(self):
        self.assertEqual("feature/my-change",
                         MODULE.branch_name_for(MODULE.validate_request(request(branch_name="feature/my-change"))))

    def test_stale_base_blocks_plan(self):
        plan = MODULE.build_plan(request(), observed_base_sha=OTHER)
        self.assertEqual("blocked", plan["status"])
        self.assertEqual("none", plan["operation"])

    def test_collision_blocks_plan_without_reuse(self):
        plan = MODULE.build_plan(request(), observed_base_sha=SHA, target_exists=True)
        self.assertEqual("blocked", plan["status"])
        self.assertIn("never reused", plan["reasons"][0])

    def test_plan_is_read_only_and_has_no_execution_authority(self):
        plan = MODULE.build_plan(request(), observed_base_sha=SHA)
        self.assertTrue(plan["read_only"])
        self.assertEqual("not_authorized_plan_only", plan["execution"])

    def test_denied_authorization_never_calls_create(self):
        provider = FakeProvider({"refs/heads/main": SHA})
        result = MODULE.execute_create(request(), adapter=provider,
                                       authorization=AllowExactDecision(),
                                       decision={"verified": False})
        self.assertEqual("denied", result["status"])
        self.assertEqual(0, provider.create_calls)

    def test_exact_authorized_create_is_read_back_verified(self):
        provider = FakeProvider({"refs/heads/main": SHA})
        expected = {
            "operation_id": "op-2026-0001", "provider": "github",
            "owner": "Interested-Deving-1896", "repository": "fork-sync-all",
            "mutation_class": "git.branch.create", "base_ref": "refs/heads/main",
            "base_sha": SHA, "target_ref": "refs/heads/" + MODULE.branch_name_for(MODULE.validate_request(request())),
        }
        result = MODULE.execute_create(request(), adapter=provider,
                                       authorization=AllowExactDecision(),
                                       decision={"verified": True, "expected": expected})
        self.assertEqual("verified", result["status"])
        self.assertEqual(SHA, result["observed_target_sha"])
        self.assertEqual(1, provider.create_calls)

    def test_timeout_after_acceptance_reconciles_without_retry(self):
        provider = FakeProvider({"refs/heads/main": SHA}, fail_after_create=True)
        expected = {
            "operation_id": "op-2026-0001", "provider": "github",
            "owner": "Interested-Deving-1896", "repository": "fork-sync-all",
            "mutation_class": "git.branch.create", "base_ref": "refs/heads/main",
            "base_sha": SHA, "target_ref": "refs/heads/" + MODULE.branch_name_for(MODULE.validate_request(request())),
        }
        result = MODULE.execute_create(request(), adapter=provider,
                                       authorization=AllowExactDecision(),
                                       decision={"verified": True, "expected": expected})
        self.assertEqual("ambiguous_present", result["status"])
        self.assertEqual(1, provider.create_calls)

    def test_readback_mismatch_is_not_success(self):
        class WrongReadback(FakeProvider):
            def read_ref(self, repository, ref):
                if ref.startswith("refs/heads/fsa/") and ref in self.refs:
                    return OTHER
                return super().read_ref(repository, ref)
        provider = WrongReadback({"refs/heads/main": SHA})
        expected = {
            "operation_id": "op-2026-0001", "provider": "github",
            "owner": "Interested-Deving-1896", "repository": "fork-sync-all",
            "mutation_class": "git.branch.create", "base_ref": "refs/heads/main",
            "base_sha": SHA, "target_ref": "refs/heads/" + MODULE.branch_name_for(MODULE.validate_request(request())),
        }
        result = MODULE.execute_create(request(), adapter=provider,
                                       authorization=AllowExactDecision(),
                                       decision={"verified": True, "expected": expected})
        self.assertEqual("verification_failed", result["status"])

    def test_base_change_at_writer_boundary_blocks_create(self):
        class ChangingBase(FakeProvider):
            def __init__(self):
                super().__init__({"refs/heads/main": SHA})
                self.base_reads = 0

            def read_ref(self, repository, ref):
                if ref == "refs/heads/main":
                    self.base_reads += 1
                    return SHA if self.base_reads == 1 else OTHER
                return super().read_ref(repository, ref)

        provider = ChangingBase()
        result = MODULE.execute_create(request(), adapter=provider,
                                       authorization=AllowExactDecision(),
                                       decision={"verified": True})
        self.assertEqual("blocked", result["status"])
        self.assertEqual(0, provider.create_calls)
        self.assertIn("changed before", result["reasons"][0])

    def test_target_created_at_writer_boundary_blocks_create(self):
        class AppearingTarget(FakeProvider):
            def __init__(self):
                super().__init__({"refs/heads/main": SHA})
                self.target_reads = 0

            def read_ref(self, repository, ref):
                if ref.startswith("refs/heads/fsa/"):
                    self.target_reads += 1
                    if self.target_reads == 2:
                        return OTHER
                return super().read_ref(repository, ref)

        provider = AppearingTarget()
        result = MODULE.execute_create(request(), adapter=provider,
                                       authorization=AllowExactDecision(),
                                       decision={"verified": True})
        self.assertEqual("blocked", result["status"])
        self.assertEqual(0, provider.create_calls)
        self.assertIn("appeared before", result["reasons"][0])

    def test_execution_prohibitions_are_explicit(self):
        plan = MODULE.build_plan(request(), observed_base_sha=SHA)
        self.assertIn("merge", plan["prohibited"])
        self.assertIn("mirror_propagation", plan["prohibited"])


if __name__ == "__main__":
    unittest.main()
