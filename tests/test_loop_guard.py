import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "loop_guard.py"
SPEC = importlib.util.spec_from_file_location("loop_guard", SCRIPT)
loop_guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(loop_guard)


class LoopGuardTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.ledger = Path(self.tempdir.name) / "events.jsonl"

    def tearDown(self):
        self.tempdir.cleanup()

    def record(self, **overrides):
        values = dict(
            engine="fetcher", action="get-log", target="repo/workflow/42",
            request_fingerprint="page=1", progress="cursor-1", now=1000,
            ledger=self.ledger,
        )
        values.update(overrides)
        return loop_guard.record_operation(**values)

    def test_repeated_unchanged_operation_is_flagged_at_threshold(self):
        self.assertFalse(self.record()["suspected_loop"])
        self.assertFalse(self.record()["suspected_loop"])
        result = self.record()
        self.assertTrue(result["suspected_loop"])
        self.assertEqual(result["repeat_count"], 3)
        self.assertEqual(result["mode"], "observe-only")

    def test_advancing_cursor_is_not_a_loop(self):
        self.record(progress="cursor-1")
        self.record(progress="cursor-2")
        result = self.record(progress="cursor-3")
        self.assertFalse(result["suspected_loop"])
        self.assertEqual(result["repeat_count"], 1)

    def test_independent_targets_are_not_combined(self):
        self.record(target="repo-a/log/42")
        self.record(target="repo-b/log/42")
        result = self.record(target="repo-c/log/42")
        self.assertEqual(result["repeat_count"], 1)

    def test_old_events_fall_outside_window(self):
        self.record(now=1000)
        result = self.record(now=2000, window_seconds=60)
        self.assertEqual(result["repeat_count"], 1)

    def test_ledger_is_bounded(self):
        for stamp in range(5):
            self.record(now=1000 + stamp, max_events=2)
        self.assertEqual(len(loop_guard._load_events(self.ledger)), 2)

    def test_duplicate_audit_finding_is_detected(self):
        values = dict(
            engine="audit", action="report-finding", target="repo/config.yml#origin",
            request_fingerprint="finding:stale-origin", now=1000, ledger=self.ledger,
        )
        self.assertFalse(loop_guard.record_operation(**values)["suspected_loop"])
        self.assertFalse(loop_guard.record_operation(**values)["suspected_loop"])
        result = loop_guard.record_operation(**values)
        self.assertTrue(result["suspected_loop"])
        self.assertIn("repeated-no-progress", result["classifications"])

    def test_same_target_with_different_request_identity_is_not_combined(self):
        self.record(request_fingerprint="resource?cursor=1")
        self.record(request_fingerprint="resource?cursor=2")
        result = self.record(request_fingerprint="resource?cursor=3")
        self.assertEqual(result["repeat_count"], 1)
        self.assertFalse(result["suspected_loop"])

    def test_state_transitions_count_as_progress(self):
        self.record(state_after="queued")
        self.record(state_after="running")
        result = self.record(state_after="completed")
        self.assertFalse(result["suspected_loop"])
        self.assertEqual(result["repeat_count"], 1)

    def test_causal_parent_chain_flags_repeated_operation(self):
        first = self.record()
        result = self.record(parent_operation_id=first["operation_id"])
        self.assertTrue(result["causal_cycle"])
        self.assertIn("causal-cycle", result["classifications"])
        self.assertEqual(result["correlation_id"], first["correlation_id"])

    def test_retry_budget_exhaustion_is_observed(self):
        result = self.record(attempt=4, max_attempts=4)
        self.assertTrue(result["retry_exhausted"])
        self.assertIn("retry-exhausted", result["classifications"])
        self.assertEqual(result["mode"], "observe-only")

    def test_oversized_metadata_field_is_rejected(self):
        with self.assertRaises(ValueError):
            self.record(actor="x" * (loop_guard.MAX_FIELD_CHARS + 1))

    def test_oversized_ledger_is_rejected_before_reading(self):
        self.ledger.write_bytes(b"x" * (loop_guard.MAX_LEDGER_BYTES + 1))
        with self.assertRaises(ValueError):
            self.record()

    def test_request_fingerprint_is_hashed_before_persistence(self):
        secret_like = "example-secret-that-must-not-be-persisted"
        self.record(request_fingerprint=secret_like)
        ledger_text = self.ledger.read_text(encoding="utf-8")
        self.assertNotIn(secret_like, ledger_text)
        event = loop_guard._load_events(self.ledger)[0]
        self.assertIn("request_fingerprint_hash", event)
        self.assertNotIn("request_fingerprint", event)

    def test_non_finite_timestamp_is_rejected(self):
        with self.assertRaises(ValueError):
            self.record(now=float("nan"))

    def test_required_fields_and_threshold_are_validated(self):
        with self.assertRaises(ValueError):
            self.record(action="")
        with self.assertRaises(ValueError):
            self.record(threshold=1)


if __name__ == "__main__":
    unittest.main()
