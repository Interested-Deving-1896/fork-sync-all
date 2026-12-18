import copy
import json
import unittest
from pathlib import Path

from fsa_engines.merge_containment.engine import assess, build_report, classify_route, plan_containment

ROOT = Path(__file__).parent
# Real workflow YAML assertions live in validate_merge_containment_workflows.rb.
BASE = {
    "route_id": "fixture-route", "provider": "github", "operation": "pr_merge",
    "entrypoints": ["pull_request"], "callers": ["workflow"],
    "writer_inventory_complete": True, "alternate_paths_accounted": True,
    "permissions_complete": True, "credential_class": "github-token",
    "observed_state": "read_only", "evidence_state": "verified",
    "source_revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "observed_at": "2026-12-16T00:00:00Z", "evidence_expires_at": "2026-12-17T00:00:00Z"
}


class MergeContainmentTests(unittest.TestCase):
    def test_classification_preserves_operation_distinctions(self):
        for operation in ("pr_merge", "native_auto_merge", "merge_queue",
                          "pr_branch_update", "rebase", "direct_ref_update",
                          "force_ref_update", "mirror_or_import", "tag_mutation",
                          "release_mutation", "dispatch_orchestration"):
            with self.subTest(operation=operation):
                self.assertEqual(classify_route({"operation": operation}), operation)
        self.assertEqual(classify_route({"operation": "provider_magic"}), "unknown")

    def test_complete_read_only_route_is_contained(self):
        self.assertEqual(assess(BASE, now="2026-12-16T01:00:00Z")["disposition"], "contained")

    def test_enabled_merge_route_is_exposed(self):
        route = dict(BASE, observed_state="enabled")
        self.assertEqual(assess(route, now="2026-12-16T01:00:00Z")["disposition"], "exposed")

    def test_only_full_immutable_source_revisions_are_accepted(self):
        for revision in ("abc123", "z" * 40, "a" * 39, "a" * 65):
            with self.subTest(revision=revision):
                result = assess(dict(BASE, source_revision=revision),
                                now="2026-12-16T01:00:00Z")
                self.assertEqual(result["disposition"], "unknown")
                self.assertIn("source_revision_invalid", result["reasons"])

    def test_invalid_or_timezone_free_observation_time_is_unknown(self):
        for timestamp in ("not-a-time", "2026-12-16", "2026-12-16T00:00:00"):
            with self.subTest(timestamp=timestamp):
                result = assess(dict(BASE, observed_at=timestamp),
                                now="2026-12-16T01:00:00Z")
                self.assertEqual(result["disposition"], "unknown")
                self.assertIn("observation_time_invalid", result["reasons"])

    def test_invalid_provider_route_id_and_credential_are_unknown(self):
        route = dict(BASE, provider="custom", route_id=" ", credential_class=7)
        result = assess(route, now="2026-12-16T01:00:00Z")
        self.assertEqual(result["disposition"], "unknown")
        self.assertIn("provider_unknown_or_invalid", result["reasons"])
        self.assertIn("route_id_invalid", result["reasons"])
        self.assertIn("credential_class_unknown", result["reasons"])

    def test_unknown_fields_and_malformed_collections_are_unknown(self):
        for changes in (
            {"unexpected_writer": "hidden"},
            {"entrypoints": None},
            {"callers": ["valid", 9]},
            {"provider": ["github"]},
            {"operation": ["pr_merge"]},
            {"evidence_state": ["verified"]},
            {"observed_state": ["read_only"]},
        ):
            with self.subTest(changes=changes):
                result = assess(dict(BASE, **changes), now="2026-12-16T01:00:00Z")
                self.assertEqual(result["disposition"], "unknown")

    def test_every_adversarial_case_fails_closed_as_expected(self):
        data = json.loads((ROOT / "fixtures/merge-containment/adversarial.json").read_text())
        for case in data["cases"]:
            route = dict(BASE)
            route.update(case["changes"])
            with self.subTest(case=case["name"]):
                self.assertEqual(assess(route, now="2026-12-16T01:00:00Z")["disposition"], case["expected"])

    def test_gitlab_incomplete_fixture_is_unknown(self):
        data = json.loads((ROOT / "fixtures/merge-containment/gitlab-routes.json").read_text())
        self.assertEqual(assess(data["routes"][0], now="2026-12-16T01:00:00Z")["disposition"], "unknown")

    def test_future_dated_observation_is_unknown(self):
        route = dict(BASE, observed_at="2026-12-17T00:00:00Z")
        result = assess(route, now="2026-12-16T01:00:00Z")
        self.assertEqual(result["disposition"], "unknown")
        self.assertIn("observation_time_in_future", result["reasons"])

    def test_expired_evidence_is_unknown(self):
        route = dict(BASE, evidence_expires_at="2026-12-15T00:00:00Z")
        self.assertEqual(assess(route, now="2026-12-16T01:00:00Z")["disposition"], "unknown")

    def test_missing_expiry_is_unknown(self):
        route = dict(BASE)
        del route["evidence_expires_at"]
        result = assess(route, now="2026-12-16T01:00:00Z")
        self.assertEqual(result["disposition"], "unknown")
        self.assertIn("evidence_expiry_missing", result["reasons"])

    def test_expiry_before_observation_is_unknown(self):
        route = dict(BASE, evidence_expires_at="2026-12-15T00:00:00Z")
        result = assess(route, now="2026-12-16T01:00:00Z")
        self.assertIn("evidence_expiry_precedes_observation", result["reasons"])

    def test_observed_but_unverified_evidence_is_unknown(self):
        result = assess(dict(BASE, evidence_state="observed"),
                        now="2026-12-16T01:00:00Z")
        self.assertEqual(result["disposition"], "unknown")
        self.assertIn("evidence_not_verified", result["reasons"])

    def test_empty_entrypoint_inventory_is_unknown(self):
        result = assess(dict(BASE, entrypoints=[]), now="2026-12-16T01:00:00Z")
        self.assertEqual(result["disposition"], "unknown")
        self.assertIn("entrypoints_empty", result["reasons"])

    def test_malformed_assessment_fields_are_normalized(self):
        route = dict(BASE, evidence_state=["verified"], source_revision=["bad"],
                     observed_at=["bad"], authorization_ref={"secret": "not-a-token"})
        result = assess(route, now="2026-12-16T01:00:00Z")
        self.assertEqual(result["disposition"], "unknown")
        self.assertEqual(result["evidence_state"], "unknown")
        self.assertIsNone(result["source_revision"])
        self.assertIsNone(result["observed_at"])
        self.assertIsNone(result["authorization_ref"])

    def test_missing_fields_and_unknown_credential_fail_closed(self):
        route = dict(BASE, credential_class="unknown")
        del route["source_revision"]
        result = assess(route, now="2026-12-16T01:00:00Z")
        self.assertEqual(result["disposition"], "unknown")
        self.assertIn("source_revision_missing", result["reasons"])
        self.assertIn("credential_class_unknown", result["reasons"])

    def test_plan_is_never_executable_or_authorizing(self):
        route = dict(BASE, observed_state="enabled")
        result = assess(route, now="2026-12-16T01:00:00Z")
        plan = plan_containment(route, result)
        self.assertFalse(plan["executable"])
        self.assertFalse(plan["mutation_permitted"])
        self.assertFalse(plan["authorization_granted"])

    def test_plan_handles_malformed_entrypoint_inventory_without_crashing(self):
        route = dict(BASE, entrypoints=None)
        result = assess(route, now="2026-12-16T01:00:00Z")
        plan = plan_containment(route, result)
        self.assertEqual(plan["targets"]["entrypoints"], [])
        self.assertFalse(plan["executable"])

    def test_incomplete_coverage_never_reports_contained(self):
        report = build_report([BASE], coverage_complete=False, now="2026-12-16T01:00:00Z")
        self.assertEqual(report["assurance"], "partial")
        self.assertFalse(report["registered"])
        self.assertFalse(report["active"])
        self.assertFalse(report["provider_writes_available"])

    def test_empty_inventory_never_proves_containment(self):
        report = build_report([], coverage_complete=True, now="2026-12-16T01:00:00Z")
        self.assertEqual(report["assurance"], "partial")
        self.assertEqual(report["route_count"], 0)

    def test_deterministic_ids_and_report(self):
        first = build_report([BASE], coverage_complete=True, now="2026-12-16T01:00:00Z")
        second = build_report([copy.deepcopy(BASE)], coverage_complete=True, now="2026-12-16T01:00:00Z")
        self.assertEqual(first, second)

    def test_non_boolean_coverage_claim_is_not_accepted(self):
        report = build_report([BASE], coverage_complete="yes",
                              now="2026-12-16T01:00:00Z")
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(report["assurance"], "partial")

    def test_github_native_automerge_fixture_remains_exposed(self):
        data = json.loads((ROOT / "fixtures/merge-containment/github-routes.json").read_text())
        result = [assess(route, now="2026-12-16T01:00:00Z") for route in data["routes"]]
        self.assertEqual([item["disposition"] for item in result], ["exposed", "contained"])


if __name__ == "__main__":
    unittest.main()
