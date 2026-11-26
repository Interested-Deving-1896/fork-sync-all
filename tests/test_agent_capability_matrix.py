import importlib.util
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("agent_capability_matrix", ROOT / "scripts" / "agent-capability-matrix.py")
assert SPEC and SPEC.loader
MATRIX = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MATRIX)

def test_new_engines_are_pending_not_inferred():
    profiles = {"schema_version":1,"profiles":[{"id":"codex","kind":"coding-agent","label":"Codex","capabilities":["tests"]}]}
    engines = {"schema_version":1,"engines":[{"id":"readme","label":"README Engine"},{"id":"new-engine","label":"New Engine"}]}
    result = MATRIX.build_matrix(profiles, engines, {"schema_version":1,"evaluations":[]})
    assert result["engine_count"] == 2
    assert [row["status"] for row in result["rows"]] == ["pending","pending"]
    assert all(row["evidence"] is None for row in result["rows"])

def test_passed_evaluation_requires_and_preserves_evidence():
    inputs = ({"schema_version":1,"profiles":[{"id":"codex"}]},
              {"schema_version":1,"engines":[{"id":"readme"}]},
              {"schema_version":1,"evaluations":[{"profile_id":"codex","engine_id":"readme","status":"passed","evidence":"ci://run/123","last_tested":"2026-11-25"}]})
    row = MATRIX.build_matrix(*inputs)["rows"][0]
    assert row["status"] == "passed" and row["evidence"] == "ci://run/123"

def test_tested_status_without_evidence_is_rejected():
    inputs = ({"schema_version":1,"profiles":[{"id":"codex"}]},
              {"schema_version":1,"engines":[{"id":"readme"}]},
              {"schema_version":1,"evaluations":[{"profile_id":"codex","engine_id":"readme","status":"tested"}]})
    try:
        MATRIX.build_matrix(*inputs)
    except ValueError as exc:
        assert "requires an evidence reference" in str(exc)
    else:
        raise AssertionError("missing evidence was accepted")


def test_cohere_products_have_distinct_capability_profiles():
    from json import loads
    profiles = loads((ROOT / "config" / "agent-capability-profiles.json").read_text(encoding="utf-8"))
    by_id = {item["id"]: item for item in profiles["profiles"]}
    assert by_id["cohere-platform"]["kind"] == "model-provider"
    assert by_id["cohere-north"]["kind"] == "agentic-platform"
    assert by_id["cohere-north-mini-code"]["kind"] == "coding-model"
    assert "agent-building" in by_id["cohere-platform"]["capabilities"]
    assert "workflow-automation" in by_id["cohere-north"]["capabilities"]
    assert "terminal-tool-use" in by_id["cohere-north-mini-code"]["capabilities"]
