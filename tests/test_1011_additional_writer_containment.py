from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_generic_adapter_writers_fail_closed():
    source = (ROOT / "fsa-api/core/lib/fsa-adapter.sh").read_text()
    assert 'fsa_api_write_denied "POST"' in source
    assert 'fsa_api_write_denied "PATCH"' in source
    assert 'fsa_api_write_denied "DELETE"' in source
    assert 'fsa_api_write_denied "GRAPHQL MUTATION"' in source


def test_docs_dispatch_is_disabled_before_provider_write():
    source = (ROOT / "fsa-api/core/adapters/docs/dispatch.sh").read_text()
    assert "workflow dispatch is disabled" in source
    assert "fsa_api_post" not in source


def test_rate_limit_workflow_is_read_only_and_unscheduled():
    source = (ROOT / ".github/workflows/rate-limit-rerun.yml").read_text()
    assert "schedule:" not in source
    assert "actions: read" in source
    assert "actions: write" not in source
    assert "secrets.SYNC_TOKEN" not in source
    assert 'DRY_RUN: "true"' in source


def test_rate_limit_script_cannot_enable_live_dispatch():
    source = (ROOT / "scripts/rerun-after-rate-limit.sh").read_text()
    assert 'DRY_RUN="${DRY_RUN:-true}"' in source
    assert 'if [[ "$DRY_RUN" != "true" ]]' in source
    assert "gh_post" not in source
