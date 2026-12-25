import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "agnostic_workflow_dispatch_engine.py"
SPEC = importlib.util.spec_from_file_location("agnostic_workflow_dispatch_engine", MODULE_PATH)
ENGINE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(ENGINE)


def test_github_plan_preserves_typed_inputs_and_exact_ref():
    plan = ENGINE.normalize_request(
        "github", "owner/repo", "build.yml", "feature/test",
        {"dry_run": True, "count": 3, "target": "reven"},
    )
    assert plan["adapter"] == "github-actions-workflow-dispatch"
    assert plan["method"] == "POST"
    assert plan["endpoint"] == "/repos/owner/repo/actions/workflows/build.yml/dispatches"
    assert plan["body"] == {
        "ref": "feature/test",
        "inputs": {"dry_run": True, "count": 3, "target": "reven"},
    }
    assert plan["correlation"].startswith("workflow-run-id")


def test_gitlab_plan_uses_pipeline_variables_and_explicit_workflow_selector():
    plan = ENGINE.normalize_request(
        "gitlab", "group/subgroup/project", "build", "main", {"ARCH": "amd64", "DEBUG": False}
    )
    assert plan["endpoint"] == "/api/v4/projects/group%2Fsubgroup%2Fproject/pipeline"
    assert plan["body"]["ref"] == "main"
    assert {"key": "FSA_DISPATCH_WORKFLOW", "value": "build"} in plan["body"]["variables"]
    assert {"key": "DEBUG", "value": "false"} in plan["body"]["variables"]
    assert plan["correlation"] == "pipeline-id-from-response"


@pytest.mark.parametrize("platform,token", [
    ("gitea", "GITEA_TOKEN"),
    ("forgejo", "FORGEJO_TOKEN"),
    ("codeberg", "CODEBERG_TOKEN"),
])
def test_forgejo_family_uses_explicit_provider_adapter(platform, token):
    plan = ENGINE.normalize_request(platform, "team/project", "ci.yaml", "main", {})
    assert plan["auth_env"] == token
    assert plan["endpoint"].endswith("/actions/workflows/ci.yaml/dispatches")
    assert plan["adapter"] == "forgejo-actions-workflow-dispatch"


@pytest.mark.parametrize("ref", ["", "-option", "bad ref", "../main", "main..next", "feature//x"])
def test_invalid_refs_fail_closed(ref):
    with pytest.raises(ENGINE.DispatchRequestError):
        ENGINE.normalize_request("github", "owner/repo", "build.yml", ref, {})


@pytest.mark.parametrize("inputs", [[], "not-json-object", {"bad key": "x"}, {"payload": {"nested": True}}, {"empty": None}])
def test_invalid_inputs_fail_closed(inputs):
    with pytest.raises(ENGINE.DispatchRequestError):
        ENGINE.normalize_request("github", "owner/repo", "build.yml", "main", inputs)


def test_reserved_gitlab_selector_cannot_be_overridden():
    with pytest.raises(ENGINE.DispatchRequestError, match="reserved"):
        ENGINE.normalize_request("gitlab", "group/project", "build", "main", {"FSA_DISPATCH_WORKFLOW": "other"})


def test_workflow_path_traversal_is_rejected():
    with pytest.raises(ENGINE.DispatchRequestError):
        ENGINE.normalize_request("github", "owner/repo", "../build", "main", {})


def test_fsa_api_dispatch_adapter_runs_engine_preflight_before_transport():
    adapter = (
        Path(__file__).resolve().parents[1]
        / "fsa-api" / "core" / "adapters" / "workflows" / "run.sh"
    ).read_text()
    assert "agnostic_workflow_dispatch_engine.py" in adapter
    assert adapter.index("agnostic_workflow_dispatch_engine.py") < adapter.index("# ── GitLab: create a pipeline")
    assert "if ! DISPATCH_PLAN=" in adapter


@pytest.mark.parametrize("repository", ["owner/repo?x=1", "owner/repo name", "owner/../repo", "owner/repo\\\\name"])
def test_invalid_repository_coordinates_fail_closed(repository):
    with pytest.raises(ENGINE.DispatchRequestError):
        ENGINE.normalize_request("github", repository, "build.yml", "main", {})


@pytest.mark.parametrize("workflow", ["build.yml?x=1", "build%2Fyml", "bad\\\\name"])
def test_workflow_url_and_path_injection_characters_are_rejected(workflow):
    with pytest.raises(ENGINE.DispatchRequestError):
        ENGINE.normalize_request("github", "owner/repo", workflow, "main", {})


def test_transport_consumes_plan_without_interpolating_untrusted_values():
    adapter = (
        Path(__file__).resolve().parents[1]
        / "fsa-api" / "core" / "adapters" / "workflows" / "run.sh"
    ).read_text()
    assert 'json.loads(os.environ["DISPATCH_PLAN"])' in adapter
    assert "python3 - <<'PY'" in adapter
    assert "python3 -<< GLEOF" not in adapter
    assert "python3 -<< GTEOF" not in adapter
    assert "${gitlab_token}" not in adapter
    assert "${gitea_token}" not in adapter
    assert "sleep 2" not in adapter
    assert "per_page=1" not in adapter
    assert '"correlation": "pending"' in adapter


def test_gitlab_transport_serializes_the_planned_body():
    adapter = (
        Path(__file__).resolve().parents[1]
        / "fsa-api" / "core" / "adapters" / "workflows" / "run.sh"
    ).read_text()
    assert 'payload = json.dumps(plan["body"], separators=(",", ":")).encode()' in adapter
    assert "FSA_DISPATCH_WORKFLOW" not in adapter  # selector is owned by the planner


@pytest.mark.parametrize("platform", ["github", "gitea", "forgejo", "codeberg"])
def test_hostile_scalar_values_remain_data_in_provider_plan(platform):
    hostile = "quote' \"double\" " + chr(96) + "backtick" + chr(96) + " newline\nsecond-line"
    plan = ENGINE.normalize_request(
        platform, "owner/repo", "build.yml", "feature/test",
        {"payload": hostile, "enabled": True, "attempt": 2},
    )
    encoded = __import__("json").dumps(plan, ensure_ascii=False)
    decoded = __import__("json").loads(encoded)
    assert decoded["body"]["inputs"]["payload"] == hostile
    assert decoded["body"]["inputs"]["enabled"] is True
    assert decoded["body"]["inputs"]["attempt"] == 2
    assert plan["method"] == "POST"


def test_gitlab_hostile_values_are_serialized_as_pipeline_variables():
    hostile = "quote' \"double\" " + chr(96) + "backtick" + chr(96) + " newline\nsecond-line"
    plan = ENGINE.normalize_request(
        "gitlab", "group/subgroup/project", "build", "main",
        {"PAYLOAD": hostile},
    )
    encoded = __import__("json").dumps(plan["body"], ensure_ascii=False)
    decoded = __import__("json").loads(encoded)
    assert {"key": "PAYLOAD", "value": hostile} in decoded["variables"]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_numeric_inputs_fail_closed(value):
    with pytest.raises(ENGINE.DispatchRequestError, match="finite"):
        ENGINE.normalize_request("github", "owner/repo", "build.yml", "main", {"value": value})


def test_input_payload_size_limit_is_enforced():
    with pytest.raises(ENGINE.DispatchRequestError, match="64 KiB"):
        ENGINE.normalize_request(
            "github", "owner/repo", "build.yml", "main",
            {"payload": "x" * 65536},
        )


def test_workflow_nested_path_is_rejected_for_provider_filename_contract():
    for platform in ("github", "gitea", "forgejo", "codeberg"):
        with pytest.raises(ENGINE.DispatchRequestError, match="filename"):
            ENGINE.normalize_request(platform, "owner/repo", "nested/build.yml", "main", {})


def test_github_dispatch_acceptance_requires_a_successful_http_status():
    adapter = (
        Path(__file__).resolve().parents[1]
        / "fsa-api" / "core" / "adapters" / "workflows" / "run.sh"
    ).read_text()
    github_transport = adapter.split("# ── GitHub Actions", 1)[1]
    assert 'curl -sS -o "$response_file" -w \'%{http_code}\'' in github_transport
    assert 'if [[ "$http_status" =~ ^2[0-9][0-9]$ ]]; then' in github_transport
    assert 'if [[ "$curl_status" -ne 0 ]]; then' in github_transport
    assert not any(line.lstrip().startswith("fsa_api_post ") for line in github_transport.splitlines())
    assert "GitHub rejected the workflow dispatch" in github_transport
