import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "loop-detection-engine.py"


def load_engine():
    spec = importlib.util.spec_from_file_location("fsa_loop_detection", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def event(operation_id, **changes):
    value = {
        "operation_id": operation_id,
        "actor": "agent:test",
        "engine": "source-inspection",
        "provider": "github",
        "action": "fetch-file",
        "target": "repo/path",
        "request_fingerprint": "sha256:0123456789abcdef0123456789abcdef",
        "response_fingerprint": "sha256:abcdef0123456789abcdef0123456789",
        "progress_marker": "page:1",
        "timestamp": "2026-12-07T12:00:00Z",
    }
    value.update(changes)
    return value


def test_detects_repeated_no_progress_but_never_mutates(tmp_path):
    engine = load_engine()
    history = []
    first = engine.normalize_event(event("op-1"))
    second = engine.normalize_event(event("op-2", timestamp="2026-12-07T12:00:01Z"))
    third = engine.normalize_event(event("op-3", timestamp="2026-12-07T12:00:02Z"))
    assert engine.evaluate(first, [], 3, 900)["suspected_loop"] is False
    assert engine.evaluate(second, [first], 3, 900)["suspected_loop"] is False
    result = engine.evaluate(third, [first, second], 3, 900)
    assert result["classification"] == "repeated-no-progress"
    assert result["action"] == "record-and-continue"
    assert result["automatic_mutation"] is False


def test_progressing_pagination_is_not_a_loop():
    engine = load_engine()
    first = engine.normalize_event(event("op-1", cursor="cursor-1"))
    second = engine.normalize_event(event(
        "op-2", cursor="cursor-2", timestamp="2026-12-07T12:00:01Z"
    ))
    third = engine.normalize_event(event(
        "op-3", cursor="cursor-3", timestamp="2026-12-07T12:00:02Z"
    ))
    assert engine.evaluate(third, [first, second], 3, 900)["suspected_loop"] is False


def test_independent_actors_and_targets_do_not_combine():
    engine = load_engine()
    first = engine.normalize_event(event("op-1"))
    other = engine.normalize_event(event("op-2", actor="agent:other",
                                          timestamp="2026-12-07T12:00:01Z"))
    result = engine.evaluate(other, [first], 2, 900)
    assert result["repeat_count"] == 1
    assert result["suspected_loop"] is False


def test_rejects_raw_payloads_and_secret_fields():
    engine = load_engine()
    for key in ("request_body", "response_body", "token", "secret"):
        value = event("op-1")
        value[key] = "must-not-be-recorded"
        try:
            engine.normalize_event(value)
        except engine.EventError:
            pass
        else:
            raise AssertionError(f"accepted forbidden field {key}")


def test_rejects_unhashed_request_fingerprint():
    engine = load_engine()
    value = event("op-1", request_fingerprint="GET /repos/private")
    try:
        engine.normalize_event(value)
    except engine.EventError:
        pass
    else:
        raise AssertionError("accepted raw request identity")


def test_cli_writes_bounded_jsonl_and_reports_repeat(tmp_path):
    state = tmp_path / "events.jsonl"
    for index in range(3):
        payload = event(f"op-{index+1}", timestamp=f"2026-12-07T12:00:0{index}Z")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--state", str(state), "--max-events", "3"],
            input=json.dumps(payload), text=True, capture_output=True, check=False,
        )
        assert result.returncode == 0, result.stderr
        output = json.loads(result.stdout)
    assert output["suspected_loop"] is True
    assert len(state.read_text(encoding="utf-8").splitlines()) == 3
    assert "must-not-be-recorded" not in state.read_text(encoding="utf-8")
