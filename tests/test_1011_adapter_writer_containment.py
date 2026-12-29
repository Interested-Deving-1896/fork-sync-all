"""Offline regression tests for #1011 adapter writer containment.

These are source-level contract checks; they do not claim provider-side safety.
"""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_codebase_sync_defaults_to_dry_run_and_force_cannot_override_it():
    source = read("fsa-api/core/adapters/codebase/sync.sh")
    assert 'DRY_RUN="${BODY_dry_run:-true}"' in source
    assert 'FORCE="${BODY_force:-false}"' in source
    assert 'if [[ "$FORCE" == "true" ]]' in source
    assert "force codebase sync is disabled" in source
    assert 'if [[ "$DRY_RUN" != "true" ]]' in source
    assert "live codebase sync denied" in source
    assert source.index("live codebase sync denied") < source.index("fsa_quota_check")


def test_workflow_adapter_is_plan_only_before_any_provider_dispatch_path():
    source = read("fsa-api/core/adapters/workflows/run.sh")
    assert 'DRY_RUN="${BODY_dry_run:-true}"' in source
    assert "live workflow dispatch denied" in source
    assert '"action": "plan_only"' in source
    assert '"dispatch_performed": False' in source
    assert source.index('"action": "plan_only"') < source.index("# ── GitLab: trigger pipeline")
    assert source.index("live workflow dispatch denied") < source.index("# ── GitLab: trigger pipeline")


def test_deployment_adapter_is_plan_only_before_provider_api_calls():
    source = read("fsa-api/core/adapters/deployments/dispatch.sh")
    assert 'DRY_RUN="${BODY_dry_run:-true}"' in source
    assert "live deployment dispatch denied" in source
    assert '"action": "plan_only"' in source
    assert '"dispatch_performed": False' in source
    assert source.index('"action": "plan_only"') < source.index("python3 - << PYEOF")
    assert source.index("live deployment dispatch denied") < source.index("fsa_quota_check")


def test_plan_only_adapters_validate_json_inputs_as_objects():
    for path in (
        "fsa-api/core/adapters/workflows/run.sh",
        "fsa-api/core/adapters/deployments/dispatch.sh",
    ):
        source = read(path)
        assert "must be valid JSON" in source
        assert "must be a JSON object" in source


def test_contained_adapter_shell_scripts_parse_cleanly():
    for path in (
        "fsa-api/core/adapters/codebase/sync.sh",
        "fsa-api/core/adapters/workflows/run.sh",
        "fsa-api/core/adapters/deployments/dispatch.sh",
    ):
        result = subprocess.run(
            ["bash", "-n", str(ROOT / path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, f"{path}: {result.stderr}"
