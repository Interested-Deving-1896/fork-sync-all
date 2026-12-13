import unittest
from scripts.agnostic_outstanding_work import build_report

class OutstandingWorkTests(unittest.TestCase):
    def test_counts_open_blocked_and_evidenced_completion(self):
        report = build_report({"schema_version":"1.0.0","work_items":[
            {"id":"a","title":"Add harness","state":"ready"},
            {"id":"b","title":"Resolve gate","state":"blocked","blockers":["#1011"]},
            {"id":"c","title":"Add tests","state":"completed","evidence":["run:123"]},
        ]})
        self.assertEqual(report["summary"], {
            "total":3,"outstanding":2,"blocked":1,"completed_with_evidence":1,"deferred":0})
        self.assertFalse(report["execution"]["provider_writes"])

    def test_completion_without_evidence_is_not_accepted(self):
        report = build_report({"schema_version":"1.0.0","work_items":[
            {"id":"a","title":"Claimed done","state":"completed"}]})
        self.assertEqual(report["work_items"][0]["effective_state"], "in_progress")
        self.assertEqual(report["summary"]["outstanding"], 1)

    def test_blockers_override_completion_claim(self):
        report = build_report({"schema_version":"1.0.0","work_items":[
            {"id":"a","title":"Claimed done","state":"completed",
             "blockers":["authorization pending"],"evidence":["run:123"]}]})
        self.assertEqual(report["work_items"][0]["effective_state"], "blocked")

    def test_duplicate_ids_fail_closed(self):
        with self.assertRaises(ValueError):
            build_report({"schema_version":"1.0.0","work_items":[
                {"id":"x","title":"one","state":"ready"},
                {"id":"x","title":"two","state":"ready"}]})

    def test_unknown_state_fails_closed(self):
        with self.assertRaises(ValueError):
            build_report({"schema_version":"1.0.0","work_items":[
                {"id":"x","title":"bad","state":"auto_merge"}]})

if __name__ == "__main__":
    unittest.main()
