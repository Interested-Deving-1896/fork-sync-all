import unittest
from scripts.commit_lifecycle_engine import aggregate
SHA="a"*40
def observation(**overrides):
    value={"schema_version":"1.0","provider":"github","repository":"owner/repo","commit_sha":SHA,
      "observed_at":"2026-11-24T00:00:00Z","collection_complete":True,"check_runs":[],
      "commit_statuses":[],"errors":[]}
    value.update(overrides); return value
class CommitLifecycleTests(unittest.TestCase):
    def test_success(self):
        r=aggregate(observation(check_runs=[{"name":"tests","status":"completed","conclusion":"success"}]))
        self.assertEqual(r["classification"],"success"); self.assertTrue(r["is_verified_success"])
    def test_no_status_is_not_success(self):
        self.assertEqual(aggregate(observation())["classification"],"no_status")
    def test_failure_dominates_pending(self):
        r=aggregate(observation(check_runs=[{"name":"tests","status":"completed","conclusion":"failure"},{"name":"build","status":"in_progress"}]))
        self.assertEqual(r["classification"],"failure")
    def test_pending(self):
        self.assertEqual(aggregate(observation(check_runs=[{"name":"build","status":"queued"}]))["classification"],"pending")
    def test_incomplete_collection(self):
        r=aggregate(observation(collection_complete=False,check_runs=[{"name":"tests","status":"completed","conclusion":"success"}]))
        self.assertEqual(r["classification"],"incomplete"); self.assertFalse(r["is_verified_success"])
    def test_api_error(self):
        self.assertEqual(aggregate(observation(errors=["HTTP 403"]))["classification"],"incomplete")
    def test_skipped_requires_attention(self):
        self.assertEqual(aggregate(observation(check_runs=[{"name":"optional","status":"completed","conclusion":"skipped"}]))["classification"],"attention_required")
    def test_duplicate_status_context_is_incomplete(self):
        s=[{"context":"ci","state":"success"},{"context":"ci","state":"failure"}]
        self.assertEqual(aggregate(observation(commit_statuses=s))["classification"],"incomplete")
    def test_invalid_sha(self):
        self.assertEqual(aggregate(observation(commit_sha="abc"))["classification"],"incomplete")
    def test_non_object_input_fails_closed(self):
        self.assertEqual(aggregate([])["classification"],"incomplete")
if __name__=="__main__": unittest.main()
