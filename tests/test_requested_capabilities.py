import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("requested_capabilities", ROOT / "scripts" / "requested_capabilities.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def request(request_id, kind="capability", target="audit.report", **extra):
    return {"request_id": request_id, "requested_kind": kind, "target_id": target,
            "original_text": "Please add an audit report capability", "source_ref": "issue://1324#request-1", **extra}


def entry(entry_id="audit.report", lifecycle="operational", kind="capability"):
    return {"id": entry_id, "kind": kind, "lifecycle": lifecycle, "owner": "Audit Engine", "source_ref": "registry://1168/audit.report"}


def snapshot(requests, entries):
    return {"schema_version": 1, "requests": requests, "registry_entries": entries}


def test_exact_registry_match_reports_available_without_claiming_independent_verification():
    result = MODULE.evaluate(snapshot([request("r1")], [entry()]))
    assert result["requests"][0]["coverage"] == "available"
    assert result["requests"][0]["implementation_verified"] is False


def test_partial_and_missing_capabilities_are_distinguished():
    result = MODULE.evaluate(snapshot([request("r1"), request("r2", target="missing.capability")],
                                      [entry(lifecycle="partial")]))
    by_id = {x["request_id"]: x["coverage"] for x in result["requests"]}
    assert by_id == {"r1": "partial", "r2": "missing"}


def test_deprecated_and_planned_are_not_available():
    result = MODULE.evaluate(snapshot([request("r1"), request("r2", target="future.engine", kind="engine")],
                                      [entry(lifecycle="deprecated"), entry("future.engine", "planned", "engine")]))
    by_id = {x["request_id"]: x["coverage"] for x in result["requests"]}
    assert by_id == {"r1": "deprecated", "r2": "not_yet_available"}


def test_duplicate_request_ids_and_registry_ids_fail():
    result = MODULE.evaluate(snapshot([request("r1"), request("r1")], [entry()]))
    assert result["status"] == "invalid"
    result = MODULE.evaluate(snapshot([request("r1")], [entry(), entry()]))
    assert result["status"] == "invalid"


def test_original_request_and_provenance_are_required():
    value = request("r1")
    value["original_text"] = ""
    result = MODULE.evaluate(snapshot([value], []))
    assert result["status"] == "invalid"


def test_non_engine_deliverable_is_not_guessed_as_registry_entry():
    result = MODULE.evaluate(snapshot([request("r1", kind="workflow")], []))
    assert result["requests"][0]["coverage"] == "not_applicable"
    assert result["requests"][0]["assessment"] == "registry_not_applicable"


def test_unhashable_request_kind_fails_closed_instead_of_raising():
    result = MODULE.evaluate(snapshot([request("r1", kind=["capability"])], []))
    assert result["status"] == "invalid"
    assert "requested_kind" in result["errors"][0]


def test_unhashable_registry_kind_fails_closed_instead_of_raising():
    result = MODULE.evaluate(snapshot([], [entry(kind=["capability"])]))
    assert result["status"] == "invalid"
    assert "kind engine/capability" in result["errors"][0]


def test_non_string_registry_lifecycle_fails_closed():
    result = MODULE.evaluate(snapshot([request("r1")], [entry(lifecycle={"state": "operational"})]))
    assert result["status"] == "invalid"
    assert "lifecycle" in result["errors"][0]


def test_invalid_registry_metadata_and_requested_at_fail_closed():
    bad_entry = entry()
    bad_entry["owner"] = ["Audit Engine"]
    result = MODULE.evaluate(snapshot([request("r1")], [bad_entry]))
    assert result["status"] == "invalid"
    assert "owner" in result["errors"][0]

    result = MODULE.evaluate(snapshot([request("r1", requested_at={"time": "now"})], []))
    assert result["status"] == "invalid"
    assert "requested_at" in result["errors"][0]
