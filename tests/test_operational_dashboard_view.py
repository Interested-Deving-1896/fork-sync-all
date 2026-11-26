import json
import tempfile
import unittest
from pathlib import Path

from scripts.operational_dashboard_view import dashboard_view


def event(status="success", freshness="fresh", completeness="complete"):
    return {
        "event_id": "evt-1",
        "event_type": "workflow.run",
        "status": status,
        "observed_at": "2026-11-26T19:00:00Z",
        "source": {"engine": "monitoring", "provider": "github", "collector": "pipeline-telemetry"},
        "freshness": {"state": freshness},
        "completeness": {"state": completeness},
        "evidence": [{"kind": "workflow_run", "reference": "https://example.invalid/run/1?token=must-not-leak"}],
        "workflow": {"run_id": 1, "workflow_name": "CI"},
    }


def model(events=None, freshness="fresh", completeness="complete"):
    rows = [event()] if events is None else events
    return {
        "model_version": 1,
        "generated_at": "2026-11-26T19:01:00Z",
        "read_only": True,
        "event_count": len(rows),
        "source_file_count": 1,
        "freshness": {"state": freshness},
        "completeness": {"state": completeness},
        "summary": {},
        "sources": [{"path": "events.jsonl", "sha256": "a" * 64, "bytes": 10}],
        "events": rows,
    }


class DashboardViewTests(unittest.TestCase):
    def test_healthy_rollup_requires_complete_fresh_positive_events(self):
        view = dashboard_view(model())
        self.assertEqual(view["overall_state"], "healthy")
        self.assertTrue(view["read_only"])
        self.assertEqual(view["summary"]["source_coverage"], {"github": 1})

    def test_failure_wins_over_freshness_and_completeness(self):
        self.assertEqual(dashboard_view(model([event("failure")]))["overall_state"], "failed")

    def test_known_failure_is_not_hidden_by_incomplete_collection(self):
        self.assertEqual(
            dashboard_view(model([event("failure")], completeness="unknown"))["overall_state"],
            "failed",
        )

    def test_stale_never_rolls_up_healthy(self):
        self.assertEqual(dashboard_view(model(freshness="stale"))["overall_state"], "stale")

    def test_partial_never_rolls_up_healthy(self):
        self.assertEqual(dashboard_view(model(completeness="partial"))["overall_state"], "degraded")

    def test_unknown_and_skipped_never_roll_up_healthy(self):
        self.assertEqual(dashboard_view(model([event("unknown")]))["overall_state"], "unknown")
        self.assertEqual(dashboard_view(model([event("skipped")]))["overall_state"], "unknown")

    def test_empty_model_is_unknown(self):
        self.assertEqual(dashboard_view(model([]))["overall_state"], "unknown")

    def test_evidence_references_are_not_exposed_to_clients(self):
        view = dashboard_view(model())
        serialized = json.dumps(view)
        self.assertNotIn("must-not-leak", serialized)
        self.assertNotIn("example.invalid", serialized)
        self.assertEqual(view["events"][0]["evidence_count"], 1)

    def test_rejects_mutable_or_unsupported_model(self):
        bad = model()
        bad["read_only"] = False
        with self.assertRaises(ValueError):
            dashboard_view(bad)
        bad = model()
        bad["model_version"] = 2
        with self.assertRaises(ValueError):
            dashboard_view(bad)

    def test_rejects_invalid_event_status_and_evidence(self):
        bad = model()
        bad["events"][0]["status"] = "looks-good"
        with self.assertRaises(ValueError):
            dashboard_view(bad)
        bad = model()
        bad["events"][0]["evidence"] = [{"kind": "url"}]
        with self.assertRaises(ValueError):
            dashboard_view(bad)

    def test_rejects_timezone_free_timestamps(self):
        bad = model()
        bad["generated_at"] = "2026-11-26T19:01:00"
        with self.assertRaises(ValueError):
            dashboard_view(bad)


if __name__ == "__main__":
    unittest.main()
