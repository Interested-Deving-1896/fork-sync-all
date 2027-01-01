import unittest

from pr_mr_status_reconcile import reconcile

SHA = "a" * 40
BASE = "b" * 40


def sample(**overrides):
    value = {
        "schema_version": "1.0.0",
        "repository_id": "github:repo:42",
        "request_id": "github:pr:7",
        "head_sha": SHA,
        "base_sha": BASE,
        "checks": "passed",
        "review": "none_requested",
        "review_requirement": "required",
        "lifecycle": "draft",
        "mergeability": "blocked_by_draft",
        "policy": {"state": "unknown"},
        "evidence": {
            "complete": True, "fresh": True,
            "observed_at": "2026-12-27T00:00:00Z",
            "head_sha": SHA, "base_sha": BASE, "sources": ["fixture"]
        }
    }
    value.update(overrides)
    return value


class StatusTruthfulnessTests(unittest.TestCase):
    def test_green_checks_do_not_override_draft(self):
        result = reconcile(sample())
        self.assertEqual(result["overall_disposition"], "draft")
        self.assertTrue(result["checks_passed_is_check_only"])
        self.assertFalse(result["merge_authorized"])

    def test_no_review_requested_is_not_approval(self):
        result = reconcile(sample(lifecycle="ready_for_review"))
        self.assertEqual(result["overall_disposition"], "awaiting_review")

    def test_unknown_review_requirement_fails_closed(self):
        result = reconcile(sample(lifecycle="ready_for_review", review_requirement="unknown",
                                  review="none_requested", policy={"state": "satisfied"}, mergeability="mergeable"))
        self.assertEqual(result["overall_disposition"], "review_policy_unknown")

    def test_explicit_review_exemption_requires_source(self):
        result = reconcile(sample(lifecycle="ready_for_review", review_requirement="not_required",
                                  review_requirement_source="ruleset:fixture-1", review="none_requested",
                                  policy={"state": "satisfied"}, mergeability="mergeable"))
        self.assertEqual(result["overall_disposition"], "eligibility_candidate")
        self.assertFalse(result["merge_authorized"])
        with self.assertRaises(ValueError):
            reconcile(sample(lifecycle="ready_for_review", review_requirement="not_required",
                             review="none_requested", policy={"state": "satisfied"}, mergeability="mergeable"))

    def test_approval_satisfies_required_review(self):
        result = reconcile(sample(lifecycle="ready_for_review", review="approved",
                                  policy={"state": "satisfied"}, mergeability="mergeable"))
        self.assertEqual(result["overall_disposition"], "eligibility_candidate")

    def test_failed_and_skipped_checks_block(self):
        for state in ("failed", "skipped"):
            with self.subTest(state=state):
                result = reconcile(sample(lifecycle="ready_for_review", review="approved", checks=state))
                self.assertEqual(result["overall_disposition"], "checks_blocked")

    def test_stale_revision_is_partial(self):
        evidence = dict(sample()["evidence"], head_sha="c" * 40)
        result = reconcile(sample(lifecycle="ready_for_review", review="approved",
                                  policy={"state": "satisfied"}, mergeability="mergeable", evidence=evidence))
        self.assertEqual(result["overall_disposition"], "partial")
        self.assertIn("revision_mismatch", result["reasons"])

    def test_unknown_and_not_applicable_policy_block(self):
        for state in ("unknown", "not_applicable"):
            with self.subTest(state=state):
                result = reconcile(sample(lifecycle="ready_for_review", review="approved",
                                          policy={"state": state}, mergeability="mergeable"))
                self.assertEqual(result["overall_disposition"], "policy_unknown")

    def test_candidate_is_never_authorization(self):
        result = reconcile(sample(lifecycle="ready_for_review", review="approved",
                                  policy={"state": "satisfied"}, mergeability="mergeable"))
        self.assertEqual(result["overall_disposition"], "eligibility_candidate")
        self.assertTrue(result["eligibility_candidate_is_not_authorization"])
        self.assertFalse(result["merge_authorized"])
        self.assertFalse(result["mutations_performed"])

    def test_incomplete_evidence_blocks(self):
        evidence = dict(sample()["evidence"], complete=False)
        result = reconcile(sample(lifecycle="ready_for_review", review="approved",
                                  policy={"state": "satisfied"}, mergeability="mergeable", evidence=evidence))
        self.assertEqual(result["overall_disposition"], "partial")

    def test_closed_and_unknown_lifecycle(self):
        self.assertEqual(reconcile(sample(lifecycle="closed"))["overall_disposition"], "closed")
        self.assertEqual(reconcile(sample(lifecycle="unknown"))["overall_disposition"], "unknown")

    def test_malformed_state_and_sources_fail_closed(self):
        with self.assertRaises(ValueError):
            reconcile(sample(review={"bad": "shape"}))
        evidence = dict(sample()["evidence"], sources=[{}])
        with self.assertRaises(ValueError):
            reconcile(sample(evidence=evidence))
        evidence = dict(sample()["evidence"], sources=[])
        with self.assertRaises(ValueError):
            reconcile(sample(evidence=evidence))

    def test_invalid_sha_and_timestamp_fail_closed(self):
        with self.assertRaises(ValueError):
            reconcile(sample(head_sha="not-a-sha"))
        for invalid_time in ("not-a-date", "2026-12-27T00:00:00"):
            evidence = dict(sample()["evidence"], observed_at=invalid_time)
            with self.subTest(observed_at=invalid_time):
                with self.assertRaises(ValueError):
                    reconcile(sample(evidence=evidence))

    def test_missing_field_rejected(self):
        value = sample()
        del value["review_requirement"]
        with self.assertRaises(ValueError):
            reconcile(value)


    def test_explanation_separates_checks_draft_and_review(self):
        result = reconcile(sample())
        self.assertIn("check-only result", result["explanation"])
        self.assertIn("still a draft", result["explanation"])
        self.assertIn("No reviewers have been requested", result["explanation"])
        self.assertTrue(any("#962" in item["owner"] for item in result["next_actions"]))
        self.assertFalse(result["merge_authorized"])
        self.assertFalse(result["mutations_performed"])

    def test_candidate_next_action_routes_to_existing_guarded_owners(self):
        result = reconcile(sample(lifecycle="ready_for_review", review="approved",
                                  policy={"state": "satisfied"}, mergeability="mergeable"))
        self.assertEqual(result["overall_disposition"], "eligibility_candidate")
        self.assertTrue(any("#1542" in item["owner"] and "#1011" in item["owner"]
                            for item in result["next_actions"]))
        self.assertTrue(all(item["non_authorizing"] for item in result["next_actions"]))

    def test_stale_evidence_explanation_routes_to_check_evidence_owner(self):
        evidence = dict(sample()["evidence"], fresh=False)
        result = reconcile(sample(lifecycle="ready_for_review", review="approved",
                                  policy={"state": "satisfied"}, mergeability="mergeable",
                                  evidence=evidence))
        self.assertIn("incomplete, stale", result["explanation"])
        self.assertTrue(any("#1156" in item["owner"] for item in result["next_actions"]))


if __name__ == "__main__":
    unittest.main()
