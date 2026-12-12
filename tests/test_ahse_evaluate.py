"""Offline adversarial tests for the AHSE evidence evaluator."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ahse_evaluate", ROOT / "scripts" / "ahse_evaluate.py")
assert SPEC and SPEC.loader
AHSE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AHSE)

SHA = "a" * 40
TIME = "2026-12-11T12:00:00Z"
TARGET = {"provider": "github", "repository": "Interested-Deving-1896/fork-sync-all",
          "ref": "refs/heads/main", "commit_sha": SHA}


def evidence(control_id, status="pass", **overrides):
    row = {"control_id": control_id, "status": status, "observed_at": TIME,
           "provider": TARGET["provider"], "repository": TARGET["repository"],
           "ref": TARGET["ref"], "commit_sha": SHA, "evidence_ref": "run:12345"}
    row.update(overrides)
    return row


def bundle(*items, **overrides):
    value = {"schema_version": 1, "target": dict(TARGET),
             "evaluation_time": TIME, "evidence": list(items)}
    value.update(overrides)
    return value


def test_complete_fresh_exact_revision_evidence_is_ready():
    rows = [evidence(control) for control in sorted(AHSE.CONTROL_CATALOG)]
    report = AHSE.evaluate(bundle(*rows))
    assert report["summary"]["ready"] is True
    assert report["summary"]["controls_passed"] == len(AHSE.CONTROL_CATALOG)
    assert report["findings"] == []
    assert report["side_effects"] == []


def test_missing_mandatory_evidence_is_unknown_not_pass():
    report = AHSE.evaluate(bundle())
    assert report["summary"]["ready"] is False
    assert all(row["status"] == "unknown" for row in report["controls"])
    assert all(row["reason"] == "missing_evidence" for row in report["controls"])


def test_failed_control_produces_stable_finding_id():
    control = sorted(AHSE.CONTROL_CATALOG)[0]
    first = AHSE.evaluate(bundle(evidence(control, "fail")))
    second = AHSE.evaluate(bundle(evidence(control, "fail")))
    assert first["findings"] == second["findings"]
    assert first["findings"][0]["status"] == "fail"


def test_stale_and_future_evidence_never_passes():
    control = sorted(AHSE.CONTROL_CATALOG)[0]
    old = evidence(control, observed_at="2020-01-01T00:00:00Z")
    future = evidence(control, observed_at="2026-12-12T12:00:00Z")
    assert AHSE.evaluate(bundle(old))["controls"][0]["status"] == "stale"
    assert AHSE.evaluate(bundle(future))["controls"][0]["status"] == "stale"


def test_duplicate_or_contradictory_observations_fail_closed():
    control = sorted(AHSE.CONTROL_CATALOG)[0]
    report = AHSE.evaluate(bundle(evidence(control), evidence(control, "fail",
                                                              evidence_ref="run:12346")))
    assert report["controls"][0]["status"] == "unknown"
    assert report["controls"][0]["reason"] == "duplicate_or_conflicting_observations"


def test_target_or_revision_drift_is_rejected():
    control = sorted(AHSE.CONTROL_CATALOG)[0]
    wrong = evidence(control, commit_sha="b" * 40)
    try:
        AHSE.evaluate(bundle(wrong))
    except AHSE.InputError as exc:
        assert "revision does not match" in str(exc)
    else:
        raise AssertionError("revision drift was accepted")


def test_inaccessible_and_unsupported_evidence_remain_nonpassing():
    controls = sorted(AHSE.CONTROL_CATALOG)
    report = AHSE.evaluate(bundle(evidence(controls[0], "inaccessible"),
                                  evidence(controls[1], "unsupported")))
    assert report["controls"][0]["status"] == "inaccessible"
    assert report["controls"][1]["status"] == "unsupported"
    assert report["summary"]["ready"] is False


def test_not_applicable_requires_a_reference_and_is_explicit():
    control = sorted(AHSE.CONTROL_CATALOG)[0]
    try:
        AHSE.evaluate(bundle(evidence(control, "not_applicable")))
    except AHSE.InputError as exc:
        assert "requires justification_ref" in str(exc)
    else:
        raise AssertionError("unjustified not_applicable was accepted")
    accepted = evidence(control, "not_applicable", justification_ref="policy:exception-7")
    report = AHSE.evaluate(bundle(accepted))
    assert report["controls"][0]["status"] == "not_applicable"


def test_unknown_controls_and_free_form_secret_like_fields_are_rejected():
    try:
        AHSE.evaluate(bundle(evidence("unknown.control")))
    except AHSE.InputError as exc:
        assert "unknown control_id" in str(exc)
    else:
        raise AssertionError("unknown control was accepted")
    for token_like in ("ghp_secret-token", "xoxb-1234567890-secret",
                       "glpat-example-secret", "github_pat_example-secret"):
        row = evidence(sorted(AHSE.CONTROL_CATALOG)[0], evidence_ref=token_like)
        try:
            AHSE.evaluate(bundle(row))
        except AHSE.InputError as exc:
            assert "non-secret identifier" in str(exc)
        else:
            raise AssertionError("secret-like evidence reference was accepted")


def test_malformed_bundle_and_timezone_naive_timestamp_are_rejected():
    try:
        AHSE.evaluate({"schema_version": 1, "target": TARGET,
                       "evaluation_time": "2026-12-11T12:00:00", "evidence": []})
    except AHSE.InputError as exc:
        assert "timezone" in str(exc)
    else:
        raise AssertionError("timezone-naive timestamp was accepted")


def test_report_contains_no_free_form_observation_payloads():
    control = sorted(AHSE.CONTROL_CATALOG)[0]
    observation_time = "2026-12-11T11:59:00Z"
    report = AHSE.evaluate(bundle(evidence(control, "fail", observed_at=observation_time)))
    rendered = __import__("json").dumps(report)
    # The report intentionally includes its bundle-level evaluation_time.
    # Per-observation timestamps and arbitrary caller payloads must not escape.
    assert AHSE.CONTROL_CATALOG[control]["title"] in rendered
    assert TIME in rendered
    assert observation_time not in rendered
    assert "observed_at" not in rendered
    assert "side_effects" in rendered

    row = evidence(control, "fail")
    row["observation_payload"] = "caller-controlled data must not be emitted"
    try:
        AHSE.evaluate(bundle(row))
    except AHSE.InputError as exc:
        assert "invalid shape" in str(exc)
    else:
        raise AssertionError("free-form observation payload was accepted")


def test_unhashable_control_and_status_values_fail_as_input_errors():
    control = sorted(AHSE.CONTROL_CATALOG)[0]
    for row in (evidence(control_id=["not", "hashable"]),
                evidence(control, status={"not": "hashable"})):
        try:
            AHSE.evaluate(bundle(row))
        except AHSE.InputError:
            pass
        else:
            raise AssertionError("malformed non-string identifier/status was accepted")


def test_json_schema_declares_the_same_control_catalog_and_strict_bundle_shape():
    import json

    schema_path = ROOT / "schemas" / "ahse-evidence-bundle.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema")
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"schema_version", "target", "evaluation_time", "evidence"}
    item = schema["properties"]["evidence"]["items"]
    assert item["additionalProperties"] is False
    assert set(item["properties"]["control_id"]["enum"]) == set(AHSE.CONTROL_CATALOG)
    assert set(item["properties"]["status"]["enum"]) == AHSE.EVIDENCE_STATUSES
    assert item["allOf"][0]["then"]["required"] == ["justification_ref"]
