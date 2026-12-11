"""Offline tests for the dedicated branch lifecycle planner."""
import importlib.util
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "branch_lifecycle_engine", ROOT / "scripts" / "branch_lifecycle_engine.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

SHA = "a" * 40
OTHER = "b" * 40
BASE = {
    "schema_version": 1,
    "operation_id": "op-branch-001",
    "repository": {"provider": "github", "owner": "example", "name": "repo"},
    "owner": "team-platform",
    "branch_kind": "chore",
    "base_ref": "refs/heads/main",
    "base_sha": SHA,
    "purpose": "dependency maintenance",
    "retention": {"policy": "ephemeral", "expires_at": "2027-01-01T00:00:00Z"},
}


def request(kind="chore", **changes):
    value = {**BASE, "branch_kind": kind}
    value.update(changes)
    return value


class BranchLifecycleTests(unittest.TestCase):
    def test_json_schema_ref_patterns_match_safe_python_ref_rules(self):
        schema = json.loads((ROOT / "schemas" / "branch-lifecycle-request.schema.json").read_text())
        short_pattern = schema["properties"]["branch_name"]["pattern"]
        full_pattern = schema["properties"]["base_ref"]["pattern"]
        input_pattern = schema["properties"]["input_branches"]["items"]["properties"]["ref"]["pattern"]
        self.assertEqual(full_pattern, input_pattern)
        valid_refs = ("main", "feature/topic-1", "release/2027.01")
        invalid_refs = ("a..b", "a//b", ".hidden", "name.lock", "a/")
        for name in valid_refs:
            self.assertRegex(name, re.compile(short_pattern))
            self.assertTrue(MODULE._valid_ref_name(name))
            self.assertRegex("refs/heads/" + name, re.compile(full_pattern))
        for name in invalid_refs:
            self.assertIsNone(re.fullmatch(short_pattern, name))
            self.assertFalse(MODULE._valid_ref_name(name))
            self.assertIsNone(re.fullmatch(full_pattern, "refs/heads/" + name))
        self.assertIsNone(re.fullmatch(short_pattern, "bad//name"))
        self.assertIsNone(re.fullmatch(schema["properties"]["evidence_refs"]["items"]["pattern"], "   "))

    def test_all_nine_capabilities_are_named_once(self):
        self.assertEqual(9, len(MODULE.SUPPORTED_CAPABILITIES))
        self.assertEqual(9, len(set(MODULE.SUPPORTED_CAPABILITIES)))
        self.assertIn("branch.lifecycle", MODULE.SUPPORTED_CAPABILITIES)

    def test_branch_roles_are_eight_and_coordinator_is_not_a_branch_kind(self):
        self.assertEqual(8, len(MODULE.BRANCH_KINDS))
        self.assertNotIn("lifecycle", MODULE.BRANCH_KINDS)

    def test_rejects_unknown_fields_including_secret_like_fields(self):
        with self.assertRaises(MODULE.RequestError):
            MODULE.validate_request(request(api_token="do-not-accept"))

    def test_accepts_sha1_and_sha256_object_ids(self):
        self.assertEqual(SHA, MODULE.validate_request(request())["base_sha"])
        self.assertEqual(64, len(MODULE.validate_request(request(base_sha="c" * 64))["base_sha"]))

    def test_rejects_invalid_base_ref(self):
        for ref in ("main", "refs/tags/v1", "refs/heads/a..b", "refs/heads/a//b",
                    "refs/heads/.hidden", "refs/heads/name.lock"):
            with self.subTest(ref=ref), self.assertRaises(MODULE.RequestError):
                MODULE.validate_request(request(base_ref=ref))

    def test_requires_timezone_aware_retention_expiry(self):
        with self.assertRaises(MODULE.RequestError):
            MODULE.validate_request(request(retention={"policy": "ephemeral", "expires_at": "2027-01-01T00:00:00"}))

    def test_deterministic_branch_ref(self):
        one = MODULE.branch_name_for(MODULE.validate_request(request()))
        two = MODULE.branch_name_for(MODULE.validate_request(request()))
        changed = MODULE.branch_name_for(MODULE.validate_request(request(operation_id="op-branch-002")))
        self.assertEqual(one, two)
        self.assertNotEqual(one, changed)
        self.assertTrue(one.startswith("fsa/chore/"))

    def test_stale_base_blocks_plan_and_never_invokes_writer(self):
        plan = MODULE.build_plan(request(), observed_base_sha=OTHER)
        self.assertEqual("blocked", plan["status"])
        self.assertFalse(plan["provider_write_performed"])
        self.assertEqual("not_authorized_plan_only", plan["execution"])

    def test_existing_target_ref_blocks_plan(self):
        plan = MODULE.build_plan(request(), observed_base_sha=SHA, target_exists=True)
        self.assertEqual("blocked", plan["status"])
        self.assertIn("never reused", plan["reasons"][0])

    def test_plan_is_explicitly_non_mutating(self):
        plan = MODULE.build_plan(request(), observed_base_sha=SHA)
        self.assertEqual("planned", plan["status"])
        self.assertFalse(plan["provider_write_performed"])
        self.assertIn("deployment", plan["prohibited_actions"])
        self.assertIn("runtime_mutation", plan["prohibited_actions"])

    def test_audit_role_is_read_only_evidence(self):
        plan = MODULE.build_plan(request("audit"), observed_base_sha=SHA)
        self.assertEqual("read-only-evidence", plan["role_policy"]["content_mode"])
        self.assertFalse(plan["role_policy"]["production_authority"])

    def test_resolver_requires_finding_linkage(self):
        with self.assertRaises(MODULE.RequestError):
            MODULE.validate_request(request("resolver"))
        self.assertEqual("finding-17", MODULE.validate_request(
            request("resolver", finding_id="finding-17"))["finding_id"])

    def test_verification_and_deploy_require_exact_candidate_revision(self):
        for kind in ("verification", "live-deploy"):
            with self.subTest(kind=kind), self.assertRaises(MODULE.RequestError):
                MODULE.validate_request(request(kind))
            self.assertEqual(SHA, MODULE.validate_request(
                request(kind, candidate_revision=SHA))["candidate_revision"])

    def test_runtime_state_accepts_reference_not_raw_snapshot(self):
        with self.assertRaises(MODULE.RequestError):
            MODULE.validate_request(request("runtime-state"))
        with self.assertRaises(MODULE.RequestError):
            MODULE.validate_request(request("runtime-state", runtime_state={"secret": "x"}))
        self.assertEqual("artifact://state/123", MODULE.validate_request(
            request("runtime-state", runtime_state_ref="artifact://state/123"))["runtime_state_ref"])

    def test_integration_requires_unique_exact_input_branches(self):
        with self.assertRaises(MODULE.RequestError):
            MODULE.validate_request(request("integration"))
        inputs = [{"ref": "refs/heads/a", "sha": SHA}, {"ref": "refs/heads/b", "sha": OTHER}]
        self.assertEqual(2, len(MODULE.validate_request(
            request("integration", input_branches=inputs))["input_branches"]))
        with self.assertRaises(MODULE.RequestError):
            MODULE.validate_request(request("integration", input_branches=[inputs[0], inputs[0]]))

    def test_recovery_requires_incident_and_plan_reference(self):
        with self.assertRaises(MODULE.RequestError):
            MODULE.validate_request(request("recovery"))
        self.assertEqual("incident-1", MODULE.validate_request(
            request("recovery", incident_id="incident-1",
                    recovery_plan_ref="evidence://recovery/1"))["incident_id"])

    def test_plan_identifies_role_and_shared_lifecycle(self):
        plan = MODULE.build_plan(request("resolver", finding_id="finding-17"), observed_base_sha=SHA)
        self.assertEqual(["branch.resolver", "branch.lifecycle"], plan["capabilities"])
        self.assertEqual("FSA #1011", plan["authorization_authority"])
        self.assertIn("#1168", plan["registry_authority"])

    def test_transition_requires_authorization_evidence(self):
        with self.assertRaises(MODULE.TransitionError):
            MODULE.validate_transition("planned", "authorized", {})
        result = MODULE.validate_transition(
            "planned", "authorized", {"authorization_ref": "auth-1", "plan_digest": "sha256:abc"})
        self.assertEqual("accepted", result["validation"])
        self.assertEqual("false", result["writer_invoked"])

    def test_verification_requires_matching_independent_readback(self):
        with self.assertRaises(MODULE.TransitionError):
            MODULE.validate_transition("created", "verified", {
                "verifier_id": "read-only-collector", "observed_sha": OTHER, "expected_sha": SHA})
        result = MODULE.validate_transition("created", "verified", {
            "verifier_id": "read-only-collector", "observed_sha": SHA, "expected_sha": SHA})
        self.assertEqual("verified", result["to"])

    def test_recovery_transition_requires_incident_and_plan_evidence(self):
        with self.assertRaises(MODULE.TransitionError):
            MODULE.validate_transition("failed", "recovery_required", {})
        result = MODULE.validate_transition("failed", "recovery_required", {
            "incident_id": "incident-1", "recovery_plan_ref": "evidence://plan/1"})
        self.assertEqual("recovery_required", result["to"])

    def test_invalid_transition_is_rejected(self):
        with self.assertRaises(MODULE.TransitionError):
            MODULE.validate_transition("planned", "created", {})


if __name__ == "__main__":
    unittest.main()
