"""Contract-level safety checks for the operational event envelope."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema" / "operational-event.schema.json"
RUNNER_STATUS = ROOT / "scripts" / "runner-status.sh"
PIPELINE_TELEMETRY = ROOT / ".github" / "workflows" / "pipeline-telemetry.yml"
RUNNER_STATUS_WORKFLOW = ROOT / ".github" / "workflows" / "runner-status.yml"

class OperationalEventContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    def test_schema_is_versioned_and_closed(self):
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(self.schema["properties"]["schema_version"], {"const": 1})
        self.assertIs(self.schema["additionalProperties"], False)

    def test_unknown_and_stale_are_first_class_states(self):
        self.assertIn("unknown", self.schema["properties"]["status"]["enum"])
        self.assertIn("unknown", self.schema["$defs"]["freshness"]["properties"]["state"]["enum"])
        self.assertIn("stale", self.schema["$defs"]["freshness"]["properties"]["state"]["enum"])
        self.assertIn("unavailable", self.schema["$defs"]["completeness"]["properties"]["state"]["enum"])

    def test_event_requires_provenance_and_collection_quality(self):
        for field in ("source", "observed_at", "status", "freshness", "completeness", "evidence"):
            self.assertIn(field, self.schema["required"])
        self.assertEqual(self.schema["$defs"]["source"]["required"], ["engine", "provider", "collector"])

    def test_ad_hoc_contract_carries_typed_mode_and_authorization_reference(self):
        adhoc = self.schema["$defs"]["adhoc"]
        self.assertEqual(adhoc["required"], ["request_id", "operation_type", "mode"])
        self.assertEqual(adhoc["properties"]["mode"]["enum"], ["inspect", "plan", "execute"])
        self.assertIn("authorization_reference", adhoc["properties"])

    def test_connectivity_never_defaults_to_online(self):
        connectivity = self.schema["$defs"]["connectivity"]
        self.assertEqual(connectivity["properties"]["state"]["enum"], ["unknown", "online", "offline", "degraded"])
        self.assertIn("state", connectivity["required"])

    def test_runner_monitor_does_not_claim_health_when_collection_is_skipped(self):
        script = RUNNER_STATUS.read_text(encoding="utf-8")
        quota_block = script.split('if [[ "$remaining" -lt "$MIN_QUOTA" ]]; then', 1)[1].split("\nfi", 1)[0]
        unavailable_block = script.split('if [[ "$probe_code" != "200" ]]; then', 1)[1].split("\nfi", 1)[0]
        for block in (quota_block, unavailable_block):
            self.assertIn('echo "healthy=false"', block)
            self.assertIn('echo "health_state=unknown"', block)
            self.assertNotIn('echo "healthy=true"', block)


    def test_pipeline_telemetry_publishes_normalized_events(self):
        workflow = PIPELINE_TELEMETRY.read_text(encoding="utf-8")
        self.assertIn("scripts/operational_event_adapter.py", workflow)
        self.assertIn("operational-events_", workflow)
        self.assertIn("Upload normalized operational events", workflow)
        self.assertIn("retention-days: 30", workflow)
        self.assertIn("if: steps.quota.outputs.skip == 'false'", workflow)

    def test_runner_status_workflow_publishes_events_even_when_skipped(self):
        workflow = RUNNER_STATUS_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("scripts/operational_event_adapter.py", workflow)
        self.assertIn("RUNNER_STATUS_JSON: /tmp/runner-status.json", workflow)
        self.assertIn("Ensure runner snapshot exists", workflow)
        self.assertIn("Normalize runner operational events", workflow)
        self.assertIn("Upload runner operational events", workflow)
        self.assertIn("completeness", workflow)
        self.assertIn("retention-days: 30", workflow)

    def test_runner_monitor_exports_optional_sanitized_snapshot_on_all_paths(self):
        script = RUNNER_STATUS.read_text(encoding="utf-8")
        self.assertIn('RUNNER_STATUS_JSON', script)
        self.assertIn('write_unknown_snapshot "unknown" "skipped"', script)
        self.assertIn('write_unknown_snapshot "unknown" "unavailable"', script)
        self.assertIn('"completeness": "partial" if', script)
        self.assertIn('def safe_run(run):', script)
        self.assertIn('"html_url"', script)
        self.assertNotIn('"head_commit"', script)

    def test_runner_monitor_bounds_and_validates_pagination(self):
        script = RUNNER_STATUS.read_text(encoding="utf-8")
        self.assertIn('MAX_RUN_PAGES:-20', script)
        self.assertIn('workflow_runs is missing or not an array', script)
        self.assertIn('Repeated full', script)
        self.assertIn('page cap reached', script)
        self.assertIn('collection_partial=true', script)

    def test_runner_monitor_marks_pagination_errors_unknown_and_partial(self):
        script = RUNNER_STATUS.read_text(encoding="utf-8")
        self.assertIn('>> "$FETCH_ERROR_FILE"', script)
        self.assertIn('collection_partial=true', script)
        self.assertIn('echo "health_state=unknown"', script)
        self.assertIn('echo "fetch_mode=partial"', script)

    def test_no_secret_or_arbitrary_command_fields_are_defined(self):
        serialized = json.dumps(self.schema).lower()
        for forbidden in ("access_token", "refresh_token", "password", "shell_command", "raw_prompt"):
            self.assertNotIn(forbidden, serialized)


from datetime import datetime, timezone
import sys
sys.path.insert(0, str(ROOT / "scripts"))
from operational_event_adapter import convert


class OperationalEventAdapterTests(unittest.TestCase):
    def setUp(self):
        self.trace = {
            "schema_version": "1.0", "generated_at": "2026-11-25T12:00:00Z",
            "trace": {"run_id": 42, "run_attempt": 1, "workflow_id": 7,
                      "name": "CI", "conclusion": "success", "sha": "abcdef1234567",
                      "ref": "refs/heads/main", "url": "https://github.com/acme/demo/actions/runs/42",
                      "started_at": "2026-11-25T11:00:00Z", "completed_at": "2026-11-25T11:05:00Z",
                      "jobs": [{"id": 9, "name": "test", "conclusion": "failure",
                                "started_at": "2026-11-25T11:01:00Z", "completed_at": "2026-11-25T11:04:00Z",
                                "steps": [{"number": 1, "name": "unit tests", "conclusion": "failure",
                                           "started_at": "2026-11-25T11:02:00Z",
                                           "completed_at": "2026-11-25T11:03:00Z",
                                           "log_summary": {"total": 3, "errors": 1, "warnings": 0}}]}]}
        }

    def test_converts_workflow_job_and_step_with_provenance(self):
        now = datetime(2026, 11, 25, 12, 1, tzinfo=timezone.utc)
        events = convert(self.trace, "acme/demo", now=now)
        self.assertEqual([e["event_type"] for e in events],
                         ["workflow.run", "workflow.job", "workflow.step"])
        self.assertEqual(events[0]["status"], "success")
        self.assertEqual(events[1]["status"], "failure")
        self.assertEqual(events[2]["workflow"]["step_number"], 1)
        for event in events:
            self.assertEqual(event["source"]["provider"], "github")
            self.assertEqual(event["repository"]["owner"], "acme")
            self.assertEqual(event["freshness"]["state"], "fresh")
            self.assertEqual(event["completeness"]["state"], "complete")
            self.assertTrue(event["evidence"])

    def test_missing_timestamp_is_unknown_not_fresh(self):
        self.trace.pop("generated_at")
        events = convert(self.trace, "acme/demo",
                         now=datetime(2026, 11, 25, 12, 1, tzinfo=timezone.utc))
        self.assertTrue(all(e["freshness"]["state"] == "unknown" for e in events))

    def test_old_trace_is_stale(self):
        events = convert(self.trace, "acme/demo",
                         now=datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc))
        self.assertTrue(all(e["freshness"]["state"] == "stale" for e in events))

    def test_missing_trace_timestamp_is_not_fabricated_as_evidence_time(self):
        self.trace.pop("generated_at")
        now = datetime(2026, 11, 25, 12, 1, tzinfo=timezone.utc)
        events = convert(self.trace, "acme/demo", now=now)
        for event in events:
            self.assertEqual(event["freshness"]["state"], "unknown")
            self.assertEqual(event["attributes"]["source_timestamp_state"], "unknown")
            self.assertEqual(event["attributes"]["converted_at"], "2026-11-25T12:01:00Z")
            self.assertNotIn("captured_at", event["evidence"][0])

    def test_non_object_job_is_rejected(self):
        self.trace["trace"]["jobs"] = ["not-an-object"]
        with self.assertRaisesRegex(ValueError, "job at index 0"):
            convert(self.trace, "acme/demo")

    def test_non_object_step_is_rejected(self):
        self.trace["trace"]["jobs"][0]["steps"] = [None]
        with self.assertRaisesRegex(ValueError, "non-object step"):
            convert(self.trace, "acme/demo")

    def test_invalid_repository_is_rejected(self):
        with self.assertRaises(ValueError):
            convert(self.trace, "not-a-repository")

    def test_empty_jobs_are_unknown_not_complete(self):
        self.trace["trace"]["jobs"] = []
        events = convert(self.trace, "acme/demo",
                         now=datetime(2026, 11, 25, 12, 1, tzinfo=timezone.utc))
        self.assertTrue(all(e["completeness"]["state"] == "unknown" for e in events))

    def test_full_page_of_jobs_is_marked_partial(self):
        self.trace["trace"]["jobs"] = [{"id": i, "name": f"job-{i}", "conclusion": "success"}
                                       for i in range(100)]
        events = convert(self.trace, "acme/demo",
                         now=datetime(2026, 11, 25, 12, 1, tzinfo=timezone.utc))
        self.assertTrue(all(e["completeness"]["state"] == "partial" for e in events))


    def test_runner_snapshot_emits_capacity_and_queue_events(self):
        snapshot = {
            "schema_version": 1, "observed_at": "2026-11-25T12:00:00Z",
            "organization": "example-org", "health_state": "healthy",
            "completeness": "complete", "quota_remaining": 321,
            "counts": {"in_progress": 2, "queued": 4},
            "oldest_queue_age_min": 7, "workflows": [{"workflow": "CI", "queued": 4}],
            "collection_errors": []
        }
        events = convert(snapshot, "", now=datetime(2026, 11, 25, 12, 1, tzinfo=timezone.utc))
        self.assertEqual([e["event_type"] for e in events], ["runner.capacity", "runner.queue"])
        self.assertEqual(events[0]["status"], "success")
        self.assertEqual(events[1]["status"], "queued")
        self.assertEqual(events[0]["runner"]["queued_count"], 4)
        self.assertEqual(events[0]["freshness"]["state"], "fresh")
        self.assertEqual(events[0]["completeness"]["state"], "complete")
        self.assertEqual(events[1]["attributes"]["workflow_group_count"], 1)

    def test_partial_runner_snapshot_remains_unknown(self):
        snapshot = {
            "schema_version": 1, "observed_at": "2026-11-25T12:00:00Z",
            "health_state": "unknown", "completeness": "partial",
            "counts": {"in_progress": 0, "queued": 2},
            "collection_errors": ["queued page failed"]
        }
        events = convert(snapshot, "", now=datetime(2026, 11, 25, 12, 1, tzinfo=timezone.utc))
        self.assertTrue(all(e["status"] == "unknown" for e in events))
        self.assertTrue(all(e["completeness"]["state"] == "partial" for e in events))
        self.assertEqual(events[0]["collection_errors"], ["queued page failed"])

    def test_incomplete_runner_snapshot_cannot_report_healthy(self):
        snapshot = {
            "schema_version": 1, "observed_at": "2026-11-25T12:00:00Z",
            "health_state": "healthy", "completeness": "partial",
            "counts": {"in_progress": 1, "queued": 0}, "collection_errors": []
        }
        events = convert(snapshot, "", now=datetime(2026, 11, 25, 12, 1, tzinfo=timezone.utc))
        self.assertTrue(all(event["status"] == "unknown" for event in events))

    def test_runner_snapshot_missing_timestamp_has_unknown_provenance(self):
        snapshot = {
            "schema_version": 1, "health_state": "unknown",
            "completeness": "unavailable", "counts": {"in_progress": 0, "queued": 0}
        }
        now = datetime(2026, 11, 25, 12, 1, tzinfo=timezone.utc)
        events = convert(snapshot, "", now=now)
        for event in events:
            self.assertEqual(event["freshness"]["state"], "unknown")
            self.assertEqual(event["attributes"]["source_timestamp_state"], "unknown")
            self.assertEqual(event["attributes"]["converted_at"], "2026-11-25T12:01:00Z")
            self.assertNotIn("captured_at", event["evidence"][0])

    def test_runner_snapshot_requires_counts(self):
        with self.assertRaises(ValueError):
            convert({"schema_version": 1}, "")

    def test_missing_run_id_is_rejected(self):
        self.trace["trace"].pop("run_id")
        with self.assertRaises(ValueError):
            convert(self.trace, "acme/demo")


if __name__ == "__main__":
    unittest.main()
