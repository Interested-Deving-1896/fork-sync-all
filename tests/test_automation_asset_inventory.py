import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "automation-asset-inventory.py"
spec = importlib.util.spec_from_file_location("automation_asset_inventory", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)


def write(root: Path, path: str, content: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def test_inventories_github_workflow_and_local_action_consumer(tmp_path):
    write(tmp_path, ".github/workflows/ci.yml", """name: CI
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@0123456789abcdef0123456789abcdef01234567
      - uses: ./.github/actions/lint
""")
    write(tmp_path, ".github/actions/lint/action.yml", """name: Lint
description: local test action
runs:
  using: composite
  steps:
    - run: echo lint
      shell: bash
""")
    report = module.build_inventory(tmp_path)
    kinds = {asset["path"]: asset["asset_kind"] for asset in report["assets"]}
    assert kinds[".github/workflows/ci.yml"] == "github_workflow"
    assert kinds[".github/actions/lint/action.yml"] == "action_implementation"
    edges = report["consumer_edges"]
    checkout = next(edge for edge in edges if edge["reference"].startswith("actions/checkout"))
    local = next(edge for edge in edges if edge["reference"].startswith("./.github/actions"))
    assert checkout["revision_immutable"] is True
    assert checkout["resolution"] == "external-or-provider-native"
    assert local["resolution"] == "resolved-local"
    assert local["target_asset_id"] is not None


def test_gitlab_includes_are_catalogued_without_reading_values(tmp_path):
    write(tmp_path, ".gitlab-ci.yml", """include:
  - local: '/ci/common.yml'
  - project: 'group/shared-ci'
    ref: 'main'
    file: '/templates/build.yml'
variables:
  DEPLOY_TOKEN: '$DEPLOY_TOKEN'
""")
    write(tmp_path, "ci/common.yml", "stages: [test]\n")
    report = module.build_inventory(tmp_path)
    pipeline = next(a for a in report["assets"] if a["asset_kind"] == "gitlab_pipeline")
    refs = pipeline["configuration_references"]
    assert "DEPLOY_TOKEN" in refs["unclassified_environment_refs"]
    assert "'$DEPLOY_TOKEN'" not in json.dumps(report)
    includes = [edge for edge in report["consumer_edges"] if edge["relationship"] == "gitlab_pipeline_include"]
    assert len(includes) == 2
    assert includes[0]["resolution"] == "resolved-local"
    assert includes[1]["resolution"] == "external-or-provider-native"
    assert includes[1]["revision_immutable"] is False


def test_origin_is_unknown_without_commit_or_generator_evidence(tmp_path):
    write(tmp_path, ".github/workflows/build.yaml", "jobs: {}\n")
    report = module.build_inventory(tmp_path)
    origin = report["assets"][0]["origin"]
    assert origin["classification"] == "unknown-or-unverified"
    assert origin["confidence"] == "unknown"
    assert report["repository"]["revision"] is None


def test_secret_values_are_never_serialized(tmp_path):
    write(tmp_path, ".github/workflows/deploy.yml", """jobs:
  deploy:
    steps:
      - run: echo '${{ secrets.DEPLOY_KEY }}'
      - run: echo '${{ vars.REGION }}'
""")
    report = module.build_inventory(tmp_path)
    refs = report["assets"][0]["configuration_references"]
    assert refs["secret_refs"] == ["DEPLOY_KEY"]
    assert refs["variables"] == ["REGION"]
    assert "${{ secrets.DEPLOY_KEY }}" not in json.dumps(report)


def test_deterministic_ids_and_sorted_output(tmp_path):
    write(tmp_path, ".github/workflows/z.yml", "jobs: {}\n")
    write(tmp_path, ".github/workflows/a.yml", "jobs: {}\n")
    first = module.build_inventory(tmp_path)
    second = module.build_inventory(tmp_path)
    assert first == second
    assert [a["path"] for a in first["assets"]] == sorted(a["path"] for a in first["assets"])


def test_invalid_yaml_is_reported_and_does_not_execute(tmp_path):
    write(tmp_path, ".github/workflows/broken.yml", "jobs: [unterminated\n")
    report = module.build_inventory(tmp_path)
    assert report["warnings"][0]["code"] == "yaml_parse_error"
    assert report["safety"] == {
        "read_only": True, "remote_requests": False, "automation_executed": False,
        "provider_writes": False, "secret_values_collected": False,
    }


def test_inventory_scope_is_explicitly_local_only(tmp_path):
    report = module.build_inventory(tmp_path)
    assert report["inventory_scope"] == "checked-in-local-files-only"
    assert report["coverage"]["remote_provider_inventory"] == "not-performed"
    assert report["coverage"]["marketplace_inventory"] == "not-performed"
    assert report["coverage"]["observed_execution_inventory"] == "not-performed"


def test_action_metadata_is_structural_and_omits_inline_commands(tmp_path):
    write(tmp_path, ".github/actions/build/action.yml", """name: Build
inputs:
  token:
    description: secret input
    default: SHOULD_NOT_APPEAR
runs:
  using: composite
  steps:
    - run: echo SHOULD_NOT_APPEAR
      shell: bash
""")
    report = module.build_inventory(tmp_path)
    serialized = json.dumps(report)
    action = report["assets"][0]["action_metadata"]
    assert action["input_names"] == ["token"]
    assert action["runs_using"] == "composite"
    assert "SHOULD_NOT_APPEAR" not in serialized


def test_workflow_templates_are_distinct_asset_kind(tmp_path):
    write(tmp_path, ".github/workflow-templates/python-ci.yml", "name: Python CI\njobs: {}\n")
    report = module.build_inventory(tmp_path)
    assert report["assets"][0]["asset_kind"] == "workflow_template"


def test_schema_is_valid_json_and_declares_read_only_contract():
    schema_path = Path(__file__).resolve().parents[1] / "schema" / "automation-asset-manifest.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["properties"]["inventory_scope"]["const"] == "checked-in-local-files-only"
    assert schema["properties"]["safety"]["properties"]["provider_writes"]["const"] is False
