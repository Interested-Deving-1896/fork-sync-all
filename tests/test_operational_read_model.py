import json
import tempfile
import unittest
import subprocess
import sys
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
            tmp_path = Path(directory)
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    one, two = event("b"), event("a", observed_at="2026-11-26T09:00:00Z")
    write_jsonl(first, [one])
    write_jsonl(second, [two, one])
    model = aggregate([first, second], generated_at="2026-11-26T11:00:00Z")
    assert [item["event_id"] for item in model["events"]] == ["a", "b"]
    assert model["event_count"] == 2
    assert model["source_file_count"] == 2
    assert model["read_only"] is True
    assert model["freshness"]["state"] == "fresh"
    assert model["completeness"]["state"] == "complete"


    def test_conflicting_duplicate_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    write_jsonl(first, [event("same")])
    write_jsonl(second, [event("same", status="failure")])
    try:
        aggregate([first, second])
    except ValueError as exc:
        assert "conflicting duplicate" in str(exc)
    else:
        raise AssertionError("conflicting duplicate must fail closed")


    def test_invalid_event_and_malformed_json_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
    path = tmp_path / "events.jsonl"
    write_jsonl(path, [event("bad", status="green")])
    try:
        aggregate([path])
    except ValueError as exc:
        assert "unsupported status" in str(exc)
    else:
        raise AssertionError("invalid status must be rejected")
    path.write_text("{not-json}\n", encoding="utf-8")
    try:
        aggregate([path])
    except ValueError as exc:
        assert "invalid JSON" in str(exc)
    else:
        raise AssertionError("malformed JSON must be rejected")


    def test_unknown_and_partial_states_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
    path = tmp_path / "events.jsonl"
    write_jsonl(path, [event("unknown", status="unknown",
                             freshness={"state": "unknown"},
                             completeness={"state": "partial"})])
    model = aggregate([path], generated_at="2026-11-26T11:00:00Z")
    assert model["freshness"]["state"] == "unknown"
    assert model["completeness"]["state"] == "partial"
    assert model["events"][0]["status"] == "unknown"


    def test_event_and_byte_limits_fail_instead_of_dropping_data(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
    path = tmp_path / "events.jsonl"
    write_jsonl(path, [event("one"), event("two")])
    for kwargs, expected in [({"max_events": 1}, "event count"),
                             ({"max_bytes": 1}, "byte limit")]:
        try:
            aggregate([path], **kwargs)
        except ValueError as exc:
            assert expected in str(exc)
        else:
            raise AssertionError(f"{expected} must fail closed")


    def test_cli_writes_read_only_model(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
    source, output = tmp_path / "input.jsonl", tmp_path / "model.json"
    write_jsonl(source, [event()])
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts/operational_read_model.py"),
         "--input", str(source), "--output", str(output),
         "--generated-at", "2026-11-26T11:00:00Z"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    model = json.loads(output.read_text(encoding="utf-8"))
    assert model["read_only"] is True
    assert model["event_count"] == 1
