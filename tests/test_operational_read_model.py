import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from operational_read_model import aggregate  # noqa: E402


def event(event_id="event-1", **overrides):
    value = {
        "schema_version": 1, "event_id": event_id, "event_type": "workflow.run",
        "source": {"engine": "monitoring-observability", "provider": "github",
                   "collector": "test"},
        "observed_at": "2026-11-26T10:00:00Z", "status": "success",
        "freshness": {"state": "fresh"}, "completeness": {"state": "complete"},
        "evidence": [{"kind": "workflow_run", "reference": "run/1"}],
    }
    value.update(overrides)
    return value


def write_jsonl(path, values):
    path.write_text("".join(json.dumps(value) + "\n" for value in values), encoding="utf-8")


class OperationalReadModelTests(unittest.TestCase):
    def test_aggregate_sorts_and_deduplicates_identical_events(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first, second = root / "a.jsonl", root / "b.jsonl"
            one, two = event("b"), event("a", observed_at="2026-11-26T09:00:00Z")
            write_jsonl(first, [one])
            write_jsonl(second, [two, one])
            model = aggregate([first, second], generated_at="2026-11-26T11:00:00Z")
            self.assertEqual([item["event_id"] for item in model["events"]], ["a", "b"])
            self.assertEqual(model["event_count"], 2)
            self.assertEqual(model["source_file_count"], 2)
            self.assertTrue(model["read_only"])
            self.assertEqual(model["freshness"]["state"], "fresh")
            self.assertEqual(model["completeness"]["state"], "complete")

    def test_conflicting_duplicate_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first, second = root / "a.jsonl", root / "b.jsonl"
            write_jsonl(first, [event("same")])
            write_jsonl(second, [event("same", status="failure")])
            with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
                aggregate([first, second])

    def test_invalid_event_and_malformed_json_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            write_jsonl(path, [event("bad", status="green")])
            with self.assertRaisesRegex(ValueError, "unsupported status"):
                aggregate([path])
            path.write_text("{not-json}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid JSON"):
                aggregate([path])

    def test_invalid_timestamp_and_untyped_enums_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            write_jsonl(path, [event("bad-time", observed_at="not-a-date")])
            with self.assertRaisesRegex(ValueError, "ISO-8601"):
                aggregate([path])
            write_jsonl(path, [event("bad-type", event_type=[])])
            with self.assertRaisesRegex(ValueError, "event_type"):
                aggregate([path])

    def test_unknown_and_partial_states_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            write_jsonl(path, [event("unknown", status="unknown",
                                     freshness={"state": "unknown"},
                                     completeness={"state": "partial"})])
            model = aggregate([path], generated_at="2026-11-26T11:00:00Z")
            self.assertEqual(model["freshness"]["state"], "unknown")
            self.assertEqual(model["completeness"]["state"], "partial")
            self.assertEqual(model["events"][0]["status"], "unknown")

    def test_event_and_byte_limits_fail_instead_of_dropping_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            write_jsonl(path, [event("one"), event("two")])
            with self.assertRaisesRegex(ValueError, "event count"):
                aggregate([path], max_events=1)
            with self.assertRaisesRegex(ValueError, "byte limit"):
                aggregate([path], max_bytes=1)

    def test_cli_writes_read_only_model(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "input.jsonl", root / "model.json"
            write_jsonl(source, [event()])
            result = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts/operational_read_model.py"),
                 "--input", str(source), "--output", str(output),
                 "--generated-at", "2026-11-26T11:00:00Z"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            model = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(model["read_only"])
            self.assertEqual(model["event_count"], 1)


if __name__ == "__main__":
    unittest.main()
