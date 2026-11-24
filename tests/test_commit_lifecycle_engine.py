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
    def test_missing_provider_metadata_fails_closed(self):
        self.assertEqual(aggregate(observation(provider=None))["classification"],"incomplete")
    def test_invalid_repository_metadata_fails_closed(self):
        self.assertEqual(aggregate(observation(repository="not-a-repository"))["classification"],"incomplete")
    def test_invalid_observed_at_fails_closed(self):
        self.assertEqual(aggregate(observation(observed_at="yesterday"))["classification"],"incomplete")
    def test_naive_observed_at_fails_closed(self):
        self.assertEqual(aggregate(observation(observed_at="2026-11-24T00:00:00"))["classification"],"incomplete")
    def test_malformed_check_metadata_fails_closed(self):
        r=aggregate(observation(check_runs=[{"name":42,"status":"completed","conclusion":"success"}]))
        self.assertEqual(r["classification"],"incomplete")
    def test_malformed_status_metadata_fails_closed(self):
        r=aggregate(observation(commit_statuses=[{"context":"ci","state":42}]))
        self.assertEqual(r["classification"],"incomplete")
    def test_unexpected_root_field_fails_closed(self):
        value=observation(); value["unexpected"]="value"
        self.assertEqual(aggregate(value)["classification"],"incomplete")
    def test_non_object_input_fails_closed(self):
        self.assertEqual(aggregate([])["classification"],"incomplete")
    def test_gitlab_nested_namespace_statuses_aggregate(self):
        gitlab=observation(provider="gitlab",repository="group/subgroup/project",
            commit_statuses=[{"context":"pipeline","state":"success","updated_at":"2026-11-24T00:00:00Z"}])
        result=aggregate(gitlab)
        self.assertEqual(result["classification"],"success")
        self.assertEqual(result["provider"],"gitlab")
        self.assertEqual(result["evidence"][0]["source"],"commit_status")
    def test_gitlab_failed_status_is_failure(self):
        gitlab=observation(provider="gitlab",repository="group/project",
            commit_statuses=[{"context":"pipeline","state":"failed"}])
        self.assertEqual(aggregate(gitlab)["classification"],"failure")
    def test_gitlab_running_status_is_pending(self):
        gitlab=observation(provider="gitlab",repository="group/project",
            commit_statuses=[{"context":"pipeline","state":"running"}])
        self.assertEqual(aggregate(gitlab)["classification"],"pending")
    def test_gitlab_manual_status_requires_attention(self):
        gitlab=observation(provider="gitlab",repository="group/project",
            commit_statuses=[{"context":"pipeline","state":"manual"}])
        self.assertEqual(aggregate(gitlab)["classification"],"attention_required")
    def test_gitlab_preparing_status_is_pending(self):
        gitlab=observation(provider="gitlab",repository="group/project",
            commit_statuses=[{"context":"pipeline","state":"preparing"}])
        self.assertEqual(aggregate(gitlab)["classification"],"pending")
    def test_gitlab_waiting_for_resource_status_is_pending(self):
        gitlab=observation(provider="gitlab",repository="group/project",
            commit_statuses=[{"context":"pipeline","state":"waiting_for_resource"}])
        self.assertEqual(aggregate(gitlab)["classification"],"pending")
    def test_repository_path_traversal_fails_closed(self):
        for path in ("../project","group/../project","group//project","group\\project/repo","group/project\\evil","group name/project"):
            with self.subTest(path=path):
                self.assertEqual(aggregate(observation(provider="gitlab",repository=path))["classification"],"incomplete")
if __name__=="__main__": unittest.main()
