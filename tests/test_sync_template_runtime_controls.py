from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "scripts/sync-template.sh").read_text(encoding="utf-8")


def test_actions_variables_use_create_or_update_methods():
    helper = SCRIPT[
        SCRIPT.index("upsert_repo_variable() {") : SCRIPT.index("commit_file() {")
    ]
    assert 'method="POST"' in helper
    assert 'method="PATCH"' in helper
    assert 'elif [[ "$exists_code" == "404" ]]' in helper
    assert 'actions/variables' in helper
    assert 'upsert_repo_variable "$c_owner" "$c_repo" "FSA_MANAGED" "true"' in SCRIPT


def test_propagation_checks_runtime_budget():
    assert 'budget_check "$c_slug"' in SCRIPT
    assert 'budget_exhausted=1' in SCRIPT


def test_rate_limit_pause_only_follows_real_writes():
    assert 'COMMIT_FILE_CHANGED="true"' in SCRIPT
    assert '"$write_changed" == "true"' in SCRIPT

def _is_rate_limit_response(status, message):
    start = SCRIPT.index("is_rate_limit_response() {")
    end = SCRIPT.index("\n}", start) + 2
    function = SCRIPT[start:end]
    result = subprocess.run(
        ["bash", "-c", function + '\nis_rate_limit_response "$1" "$2"', "bash", status, message],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


def test_sync_template_script_has_valid_bash_syntax():
    subprocess.run(
        ["bash", "-n", str(ROOT / "scripts" / "sync-template.sh")],
        check=True,
        capture_output=True,
        text=True,
    )


def test_rate_limit_classifier_distinguishes_quota_from_permission_failures():
    assert _is_rate_limit_response("429", "Too many requests")
    assert _is_rate_limit_response("403", "API rate limit exceeded")
    assert _is_rate_limit_response("403", "You have triggered an abuse detection mechanism")
    assert not _is_rate_limit_response("403", "Resource not accessible by integration")
    assert not _is_rate_limit_response("404", "Not Found")
    assert not _is_rate_limit_response("200", "")


def test_rate_limited_consumer_is_counted_and_run_is_marked_incomplete():
    start = SCRIPT.index("# Prefetch cache miss")
    end = SCRIPT.index("# Resolve profile filters", start)
    block = SCRIPT[start:end]
    assert 'is_rate_limit_response "$meta_http" "$meta_message"' in block
    assert "quota_exhausted=1" in block
    assert "(( failed++ )) || true" in block
    assert 'OTA_SYNC_INCOMPLETE" "true"' in block
    assert "break" in block


def test_permission_denied_consumer_is_counted_as_failure():
    start = SCRIPT.index("# Prefetch cache miss")
    end = SCRIPT.index("# Resolve profile filters", start)
    block = SCRIPT[start:end]
    assert 'if [[ "$meta_http" == "403" ]]; then' in block
    assert "Permission denied verifying" in block
    assert "(( failed++ )) || true" in block
    assert "continue" in block

