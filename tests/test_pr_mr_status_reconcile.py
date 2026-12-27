import unittest
from pr_mr_status_reconcile import reconcile
SHA="a"*40
BASE="b"*40
def sample(**kw):
    s={"schema_version":"1.0.0","repository_id":"github:repo:42","request_id":"github:pr:7","head_sha":SHA,"base_sha":BASE,
       "checks":"passed","review":"none_requested","lifecycle":"draft","mergeability":"blocked_by_draft","policy":{"state":"unknown"},
       "evidence":{"complete":True,"fresh":True,"observed_at":"2026-12-25T00:00:00Z","head_sha":SHA,"base_sha":BASE,"sources":["fixture"]}}
    s.update(kw); return s
class Tests(unittest.TestCase):
    def test_green_checks_do_not_override_draft(self):
        r=reconcile(sample()); self.assertEqual(r["overall_disposition"],"draft"); self.assertTrue(r["checks_passed_is_check_only"]); self.assertFalse(r["merge_authorized"])
    def test_none_requested_is_not_approval(self):
        self.assertEqual(reconcile(sample(lifecycle="ready_for_review"))["overall_disposition"],"awaiting_review")
    def test_not_required_is_explicit_and_distinct(self):
        r=reconcile(sample(lifecycle="ready_for_review",review="not_required",policy={"state":"satisfied"},mergeability="mergeable"))
        self.assertEqual(r["overall_disposition"],"eligibility_candidate"); self.assertFalse(r["merge_authorized"])
    def test_failed_checks_block(self):
        self.assertEqual(reconcile(sample(lifecycle="ready_for_review",checks="failed",review="approved"))["overall_disposition"],"checks_blocked")
    def test_skipped_is_not_passed(self):
        self.assertEqual(reconcile(sample(lifecycle="ready_for_review",checks="skipped",review="approved"))["overall_disposition"],"checks_blocked")
    def test_stale_revision_is_partial(self):
        e=dict(sample()["evidence"],head_sha="c"*40); r=reconcile(sample(lifecycle="ready_for_review",review="approved",policy={"state":"satisfied"},mergeability="mergeable",evidence=e))
        self.assertEqual(r["overall_disposition"],"partial"); self.assertIn("revision_mismatch",r["reasons"])
    def test_unknown_policy_blocks(self):
        self.assertEqual(reconcile(sample(lifecycle="ready_for_review",review="approved",mergeability="mergeable"))["overall_disposition"],"policy_unknown")
    def test_not_applicable_policy_not_assumed_satisfied(self):
        self.assertEqual(reconcile(sample(lifecycle="ready_for_review",review="approved",policy={"state":"not_applicable"},mergeability="mergeable"))["overall_disposition"],"policy_unknown")
    def test_candidate_is_not_authorization(self):
        r=reconcile(sample(lifecycle="ready_for_review",review="approved",policy={"state":"satisfied"},mergeability="mergeable"))
        self.assertEqual(r["overall_disposition"],"eligibility_candidate"); self.assertTrue(r["eligibility_candidate_is_not_authorization"]); self.assertFalse(r["merge_authorized"]); self.assertFalse(r["mutations_performed"])
    def test_incomplete_evidence_blocks(self):
        e=dict(sample()["evidence"],complete=False)
        self.assertEqual(reconcile(sample(lifecycle="ready_for_review",review="approved",policy={"state":"satisfied"},mergeability="mergeable",evidence=e))["overall_disposition"],"partial")
    def test_closed_and_unknown_lifecycle(self):
        self.assertEqual(reconcile(sample(lifecycle="closed"))["overall_disposition"],"closed")
        self.assertEqual(reconcile(sample(lifecycle="unknown"))["overall_disposition"],"unknown")
    def test_unhashable_status_rejected(self):
        with self.assertRaises(ValueError): reconcile(sample(review={"bad":"shape"}))
    def test_bad_sources_rejected(self):
        e=dict(sample()["evidence"],sources=[{}])
        with self.assertRaises(ValueError): reconcile(sample(evidence=e))
    def test_invalid_sha_rejected(self):
        with self.assertRaises(ValueError): reconcile(sample(head_sha="not-a-sha"))
    def test_missing_field_rejected(self):
        s=sample(); del s["review"]
        with self.assertRaises(ValueError): reconcile(s)
if __name__=="__main__": unittest.main()
