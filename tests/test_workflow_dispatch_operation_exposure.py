import importlib.util
from pathlib import Path

import pytest


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "workflow_dispatch_operation_exposure.py"
SPEC = importlib.util.spec_from_file_location("workflow_dispatch_operation_exposure", MODULE_PATH)
EXPOSURE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(EXPOSURE)


def write_workflow(root: Path, filename: str, body: str) -> None:
    directory = root / ".github" / "workflows"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / filename).write_text(body, encoding="utf-8")


def sample_workflow() -> str:
    return """name: Example Build
on:
  workflow_dispatch:
    inputs:
      target:
        description: Build target
        type: choice
        required: true
        options: [amd64, arm64]
      debug:
        type: boolean
        default: false
      retries:
        type: number
        default: 2
"""


def test_catalog_is_read_only_and_extracts_declared_inputs(tmp_path):
    write_workflow(tmp_path, "build.yml", sample_workflow())
    catalog = EXPOSURE.catalog_workflows(tmp_path, "owner/repo")
    assert catalog["mode"] == "read_only_catalog"
    assert catalog["count"] == 1
    item = catalog["items"][0]
    assert item["dispatch"]["available_from_source"] is True
    assert item["dispatch"]["trigger"] == "workflow_dispatch"
    assert [x["name"] for x in item["dispatch"]["inputs"]] == ["debug", "retries", "target"]
    assert item["provider_capability"]["source_declared"] is True
    assert item["provider_capability"]["runtime_verified"] is False
    assert item["provider_capability"]["credentialed_access_verified"] is False


def test_catalog_marks_non_dispatch_workflow_unavailable(tmp_path):
    write_workflow(tmp_path, "nightly.yml", "name: Nightly\non:\n  schedule:\n    - cron: '0 2 * * *'\n")
    item = EXPOSURE.catalog_workflows(tmp_path, "owner/repo")["items"][0]
    assert item["dispatch"]["available_from_source"] is False
    assert item["dispatch"]["inputs"] == []


def test_plan_preview_binds_exact_request_and_is_not_authorized(tmp_path):
    write_workflow(tmp_path, "build.yml", sample_workflow())
    item = EXPOSURE.catalog_workflows(tmp_path, "owner/repo")["items"][0]
    plan = EXPOSURE.build_plan_preview(
        item,
        ref="feature/build",
        inputs={"target": "arm64"},
        requesting_principal="user:example",
        credential_class_reference="github-app:installation-reference",
        mutation_class="workflow_dispatch",
        expected_preconditions=[{"default_branch_sha": "abc123"}],
        idempotency_identity="request-001",
        expires_at="2026-12-31T23:59:59Z",
        operation_id="op-001",
    )
    assert plan["normalized_inputs"] == {"debug": False, "retries": 2, "target": "arm64"}
    assert plan["mode"] == "dry_run_preview_only"
    assert plan["execution_authorized"] is False
    assert plan["authorization"]["decision"] == "not_requested"
    assert plan["authorization"]["authority"] == "FSA-1011"
    assert plan["authorization"]["final_writer_revalidation_required"] is True
    assert len(plan["inputs_sha256"]) == 64
    assert len(plan["plan_sha256"]) == 64
    assert EXPOSURE.verify_plan_preview(plan) is True


def test_plan_digest_changes_when_ref_changes(tmp_path):
    write_workflow(tmp_path, "build.yml", sample_workflow())
    item = EXPOSURE.catalog_workflows(tmp_path, "owner/repo")["items"][0]
    args = dict(
        inputs={"target": "amd64"},
        requesting_principal="user:example",
        credential_class_reference="github-app:installation-reference",
        mutation_class="workflow_dispatch",
        expected_preconditions=[],
        idempotency_identity="request-002",
        expires_at="2026-12-31T23:59:59Z",
        operation_id="op-002",
    )
    first = EXPOSURE.build_plan_preview(item, ref="main", **args)
    second = EXPOSURE.build_plan_preview(item, ref="release/160", **args)
    assert first["plan_sha256"] != second["plan_sha256"]


def test_preview_integrity_rejects_mutation_of_authorization_or_plan_fields(tmp_path):
    write_workflow(tmp_path, "build.yml", sample_workflow())
    item = EXPOSURE.catalog_workflows(tmp_path, "owner/repo")["items"][0]
    plan = EXPOSURE.build_plan_preview(
        item,
        ref="main",
        inputs={"target": "amd64"},
        requesting_principal="user:example",
        credential_class_reference="github-app:installation-reference",
        mutation_class="workflow_dispatch",
        expected_preconditions=[],
        idempotency_identity="request-integrity",
        expires_at="2026-12-31T23:59:59Z",
        operation_id="op-integrity",
    )
    tampered = dict(plan)
    tampered["execution_authorized"] = True
    assert EXPOSURE.verify_plan_preview(tampered) is False
    tampered = dict(plan)
    tampered["target"] = {**plan["target"], "ref": "release/160"}
    assert EXPOSURE.verify_plan_preview(tampered) is False


@pytest.mark.parametrize(
    "inputs, message",
    [
        ({"target": "riscv64"}, "declared choices"),
        ({"target": "amd64", "unexpected": "value"}, "undeclared"),
        ({"target": "amd64", "debug": "false"}, "boolean"),
    ],
)
def test_invalid_or_undeclared_inputs_fail_closed(tmp_path, inputs, message):
    write_workflow(tmp_path, "build.yml", sample_workflow())
    item = EXPOSURE.catalog_workflows(tmp_path, "owner/repo")["items"][0]
    with pytest.raises(EXPOSURE.ExposureError, match=message):
        EXPOSURE.build_plan_preview(
            item,
            ref="main",
            inputs=inputs,
            requesting_principal="user:example",
            credential_class_reference="github-app:installation-reference",
            mutation_class="workflow_dispatch",
            expected_preconditions=[],
            idempotency_identity="request-003",
            expires_at="2026-12-31T23:59:59Z",
            operation_id="op-003",
        )


def test_missing_required_input_fails_closed(tmp_path):
    write_workflow(tmp_path, "build.yml", sample_workflow())
    item = EXPOSURE.catalog_workflows(tmp_path, "owner/repo")["items"][0]
    with pytest.raises(EXPOSURE.ExposureError, match="required workflow input missing"):
        EXPOSURE.build_plan_preview(
            item,
            ref="main",
            inputs={},
            requesting_principal="user:example",
            credential_class_reference="github-app:installation-reference",
            mutation_class="workflow_dispatch",
            expected_preconditions=[],
            idempotency_identity="request-004",
            expires_at="2026-12-31T23:59:59Z",
            operation_id="op-004",
        )


def test_preview_rejects_workflow_without_dispatch_trigger(tmp_path):
    write_workflow(tmp_path, "nightly.yml", "name: Nightly\non:\n  schedule:\n    - cron: '0 2 * * *'\n")
    item = EXPOSURE.catalog_workflows(tmp_path, "owner/repo")["items"][0]
    with pytest.raises(EXPOSURE.ExposureError, match="does not declare"):
        EXPOSURE.build_plan_preview(
            item,
            ref="main",
            inputs={},
            requesting_principal="user:example",
            credential_class_reference="github-app:installation-reference",
            mutation_class="workflow_dispatch",
            expected_preconditions=[],
            idempotency_identity="request-005",
            expires_at="2026-12-31T23:59:59Z",
            operation_id="op-005",
        )


def test_exposure_module_contains_no_provider_transport_or_dispatch_calls():
    source = MODULE_PATH.read_text(encoding="utf-8")
    for forbidden in ("urllib.request", "requests.", "subprocess.", "dispatch_workflow", "fsa_api_post"):
        assert forbidden not in source
