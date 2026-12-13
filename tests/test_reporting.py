import copy
import unittest
from scripts.reporting import ReportError, normalize, render_markdown

BASE = {
    "report_id": "r-001", "report_type": "general", "generated_at": "2026-11-30T10:00:00Z",
    "producer": {"id": "reporting", "version": "1.0"}, "scope": {"repository": "owner/repo", "revision": "a" * 40},
    "evidence": [
        {"id": "b", "kind": "workflow", "state": "observed", "source_ref": "run/2"},
        {"id": "a", "kind": "test", "state": "verified", "source_ref": "artifact/test.xml"},
    ],
    "claims": ["checks collected"], "limitations": [],
}

class ReportingTests(unittest.TestCase):
    def test_general_report_is_normalized_deterministically(self):
        first = normalize(BASE)
        shuffled = copy.deepcopy(BASE)
        shuffled["evidence"].reverse()
        self.assertEqual(first, normalize(shuffled))
        self.assertEqual(["a", "b"], [x["id"] for x in first["evidence"]])
        self.assertEqual("evidenced", first["result"]["state"])

    def test_empty_evidence_is_inconclusive(self):
        data = copy.deepcopy(BASE); data["evidence"] = []
        self.assertEqual("inconclusive", normalize(data)["result"]["state"])

    def test_unavailable_or_conflicting_evidence_is_inconclusive(self):
        data = copy.deepcopy(BASE); data["evidence"][0]["state"] = "inaccessible"
        self.assertEqual("inconclusive", normalize(data)["result"]["state"])

    def test_duplicate_evidence_ids_rejected(self):
        data = copy.deepcopy(BASE); data["evidence"].append(copy.deepcopy(data["evidence"][0]))
        with self.assertRaises(ReportError): normalize(data)

    def test_commit_report_requires_full_sha_and_verified_evidence(self):
        data = copy.deepcopy(BASE); data["report_type"] = "committed"
        data["commit"] = {"sha": "abc", "ref": "refs/heads/main", "verification_state": "verified"}
        with self.assertRaises(ReportError): normalize(data)
        data["commit"]["sha"] = "c" * 40
        self.assertEqual("committed", normalize(data)["report_type"])

    def test_commit_cannot_be_inferred_from_observed_workflow(self):
        data = copy.deepcopy(BASE); data["report_type"] = "committed"
        data["evidence"] = [dict(BASE["evidence"][0])]
        data["commit"] = {"sha": "c" * 40, "ref": "refs/heads/main", "verification_state": "verified"}
        with self.assertRaises(ReportError): normalize(data)

    def test_merge_report_requires_verified_evidence(self):
        data = copy.deepcopy(BASE); data["report_type"] = "merged"
        data["merge"] = {"change_id": "PR-42", "target_ref": "refs/heads/main", "merge_method": "squash", "merge_sha": "d" * 40, "verification_state": "verified"}
        self.assertEqual("merged", normalize(data)["report_type"])
        data["evidence"][0]["state"] = "stale"; data["evidence"][1]["state"] = "inaccessible"
        with self.assertRaises(ReportError): normalize(data)

    def test_markdown_preserves_inconclusive_state(self):
        data = copy.deepcopy(BASE); data["evidence"] = []
        rendered = render_markdown(normalize(data))
        self.assertIn("inconclusive", rendered)
        self.assertIn("No evidence supplied", rendered)

    def test_unknown_report_type_rejected(self):
        data = copy.deepcopy(BASE); data["report_type"] = "released"
        with self.assertRaises(ReportError): normalize(data)

if __name__ == "__main__":
    unittest.main()
