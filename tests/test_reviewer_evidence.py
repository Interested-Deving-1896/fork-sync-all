import unittest

from scripts.reviewer_evidence import review_readiness, validate_evidence


BASE = {
    "schema_version": "1.0",
    "evidence_id": "ev-1",
    "evidence_class": "human_review",
    "repository": {"provider": "github", "host": "github.com", "owner": "acme", "name": "demo"},
    "change": {"kind": "pull_request", "id": "12", "base_sha": "a" * 40, "head_sha": "b" * 40},
    "reviewer": {"type": "human", "id": "reviewer-1"},
    "scope": ["src/"],
    "policy_version": "policy-1",
    "observed_at": "2026-12-14T00:00:00Z",
    "status": "completed",
    "decision": "approve",
}
POLICY = {"schema_version": "1.0", "policy_version": "policy-1"}
EXPECTED = {
    "repository": BASE["repository"],
    "change": BASE["change"],
    "policy_version": "policy-1",
    "head_sha": "b" * 40,
    "base_sha": "a" * 40,
}


class ReviewerEvidenceTests(unittest.TestCase):
    def test_valid_human_review(self):
        self.assertEqual(validate_evidence(BASE, EXPECTED), [])

    def test_missing_identity_fails_closed(self):
        record = dict(BASE)
        record["reviewer"] = {"type": "human"}
        self.assertIn("invalid:reviewer_identity_or_class", validate_evidence(record))

    def test_head_change_makes_evidence_stale(self):
        expected = dict(EXPECTED, head_sha="c" * 40)
        self.assertIn("stale:head_sha", validate_evidence(BASE, expected))

    def test_ai_cannot_claim_approval(self):
        record = dict(BASE, evidence_class="ai_agent_review",
                      reviewer={"type": "agent", "id": "agent-1", "provider": "p",
                                "model": "m", "adapter_version": "1"},
                      decision="approve", prompt_version="p1",
                      input_digest="d" * 64, output_digest="e" * 64)
        self.assertIn("ai_cannot_issue_human_approval", validate_evidence(record))

    def test_self_review_requires_full_attestation(self):
        record = dict(BASE, evidence_class="contributor_self_review",
                      reviewer={"type": "human", "id": "author"})
        self.assertIn("incomplete_self_review_attestation", validate_evidence(record))

    def test_author_self_review_does_not_count_as_independent(self):
        self_review = dict(BASE, evidence_id="self", evidence_class="contributor_self_review",
                           reviewer={"type": "human", "id": "author"},
                           attestation={"purpose": "change", "files_changed": ["x"],
                                        "rationale": "reason", "assumptions": [],
                                        "risks": [], "tests": [], "limitations": [],
                                        "follow_ups": []})
        report = review_readiness([self_review], EXPECTED,
                                  dict(POLICY, required_independent_human_reviews=1))
        self.assertEqual(report["independent_human_review_count"], 0)
        self.assertFalse(report["approval_granted"])
        self.assertFalse(report["merge_permitted"])

    def test_declared_contributor_is_not_independent(self):
        report = review_readiness([BASE], dict(EXPECTED, contributor_ids=["reviewer-1"]),
                                  dict(POLICY, required_independent_human_reviews=1))
        self.assertEqual(report["independent_human_review_count"], 0)
        self.assertIn("independent_human_review", report["missing_obligations"])

    def test_required_contributor_self_review_is_reported(self):
        report = review_readiness([BASE], dict(EXPECTED, contributor_ids=["author"]),
                                  dict(POLICY, required_independent_human_reviews=1,
                                       required_self_review=True))
        self.assertIn("contributor_self_review", report["missing_obligations"])

    def test_invalid_policy_fails_closed(self):
        report = review_readiness([BASE], EXPECTED,
                                  dict(POLICY, required_independent_human_reviews="one"))
        self.assertIn("invalid_review_policy", report["missing_obligations"])
        self.assertFalse(report["approval_granted"])


    def test_policy_requires_versioned_contract(self):
        report = review_readiness([BASE], EXPECTED, {"required_self_review": "false"})
        self.assertIn("invalid_review_policy:version", report["missing_obligations"])
        self.assertIn("invalid_review_policy:required_self_review", report["missing_obligations"])

    def test_policy_rejects_unknown_fields_and_enabled_waivers(self):
        report = review_readiness([BASE], EXPECTED,
                                  dict(POLICY, waiver_policy="enabled", unexpected=True))
        self.assertIn("invalid_review_policy:unknown_fields", report["missing_obligations"])
        self.assertIn("invalid_review_policy:waiver_policy", report["missing_obligations"])

    def test_malformed_inputs_fail_closed_without_exception(self):
        report = review_readiness("not-a-record-list", None, None)
        self.assertIn("invalid_expected_binding", report["missing_obligations"])
        self.assertIn("invalid_review_policy", report["missing_obligations"])
        self.assertIn("invalid_evidence_collection", report["missing_obligations"])
        self.assertFalse(report["approval_granted"])

    def test_duplicate_scope_is_rejected(self):
        record = dict(BASE, scope=["src/", "src/"])
        self.assertIn("invalid:scope", validate_evidence(record))

    def test_invalid_timestamp_and_digest_are_rejected(self):
        record = dict(BASE, observed_at="not-a-time")
        self.assertIn("invalid:observed_at", validate_evidence(record))
        ai = dict(BASE, evidence_class="ai_agent_review",
                  reviewer={"type": "agent", "id": "agent-1", "provider": "p",
                            "model": "m", "adapter_version": "1"},
                  decision="comment", prompt_version="p1",
                  input_digest="x" * 64, output_digest="e" * 64)
        self.assertIn("invalid:input_digest", validate_evidence(ai))


    def test_unhashable_malformed_fields_fail_closed(self):
        for field, value in (("evidence_class", []), ("status", []), ("decision", [])):
            record = dict(BASE, **{field: value})
            self.assertTrue(validate_evidence(record))
        finding = dict(BASE, findings=[{"severity": [], "confidence": 0.5, "summary": "x"}])
        self.assertIn("invalid:finding.severity", validate_evidence(finding))

    def test_report_is_explicitly_non_authorizing(self):
        report = review_readiness([BASE], EXPECTED,
                                  dict(POLICY, required_independent_human_reviews=1))
        self.assertEqual(report["mode"], "report_only")
        self.assertEqual(report["authorization"], "not_evaluated")
        self.assertFalse(report["approval_granted"])
        self.assertFalse(report["merge_permitted"])


if __name__ == "__main__":
    unittest.main()
