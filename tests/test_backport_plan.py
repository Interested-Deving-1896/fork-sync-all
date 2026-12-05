import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "backport_plan", Path(__file__).resolve().parents[1] / "scripts" / "backport-plan.py"
)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)

A = "a" * 40
B = "b" * 40
C = "c" * 40
M = "d" * 40
T = "e" * 40


def snapshot(command="/backport to stable28", merged=True, state="closed", association="CONTRIBUTOR"):
    return {
        "schema_version": "1.0",
        "command": command,
        "repository": {"owner": "example", "name": "project"},
        "source_pr": {
            "number": 42, "state": state, "merged": merged, "head_sha": M,
            "commits": [
                {"sha": A, "parents": [T]},
                {"sha": B, "parents": [A]},
                {"sha": M, "parents": [A, B]},
            ],
        },
        "actor": {"association": association},
        "target": {"branch": "stable28", "head_sha": T, "allowed_branches": ["stable28"]},
    }


def test_full_request_selects_non_merge_commits_and_is_non_executable():
    report = module.build_plan(snapshot())
    assert report["status"] == "plan_ready"
    assert report["selected_commits"] == [A, B]
    assert report["excluded_merge_commits"] == [M]
    assert report["execution_enabled"] is False
    assert report["network_accessed"] is False
    assert report["force_push"] is False


def test_partial_request_resolves_exact_source_commit_prefix():
    report = module.build_plan(snapshot(f"/backport {B[:8]} to stable28"))
    assert report["selected_commits"] == [B]


def test_standard_unmerged_request_waits_for_merge():
    report = module.build_plan(snapshot(merged=False, state="open"))
    assert report["status"] == "waiting_for_merge"
    assert report["execution_enabled"] is False


def test_immediate_mode_requires_writer_association_and_policy_approval():
    report = module.build_plan(snapshot("/backport! to stable28", merged=False, state="open", association="COLLABORATOR"))
    assert report["status"] == "requires_policy_approval"
    assert report["request"]["mode"] == "immediate"
    assert report["authorization_required"] is True


def test_immediate_mode_does_not_accept_contributor_association():
    report = module.build_plan(snapshot("/backport! to stable28", merged=False, state="open", association="CONTRIBUTOR"))
    assert report["status"] == "blocked"
    assert any("immediate mode requires" in item for item in report["blockers"])


def test_closed_unmerged_pr_is_blocked():
    report = module.build_plan(snapshot(merged=False, state="closed"))
    assert report["status"] == "blocked"


def test_target_must_be_allowlisted():
    data = snapshot()
    data["target"]["allowed_branches"] = []
    report = module.build_plan(data)
    assert report["status"] == "blocked"
    assert any("allowlist" in item for item in report["blockers"])


def test_invalid_branch_traversal_is_rejected():
    report = module.build_plan(snapshot("/backport to ../main"))
    assert report["status"] == "blocked"


def test_unknown_commit_selector_is_blocked():
    report = module.build_plan(snapshot("/backport ffffffff to stable28"))
    assert report["status"] == "blocked"
    assert any("does not resolve" in item for item in report["blockers"])


def test_plan_is_deterministic():
    data = snapshot()
    assert module.build_plan(data) == module.build_plan(data)


def test_malformed_source_commit_is_rejected():
    data = snapshot()
    data["source_pr"]["commits"][0]["sha"] = "not-a-commit"
    try:
        module.build_plan(data)
    except module.PlanError:
        pass
    else:
        raise AssertionError("malformed source commit must be rejected")

def test_git_invalid_branch_components_are_rejected():
    report = module.build_plan(snapshot("/backport to feature..broken"))
    assert report["status"] == "blocked"


def test_observed_commit_list_must_end_at_source_head():
    data = snapshot()
    data["source_pr"]["head_sha"] = "f" * 40
    report = module.build_plan(data)
    assert report["status"] == "blocked"
    assert any("does not end" in item for item in report["blockers"])


def test_merged_source_pr_must_be_closed():
    report = module.build_plan(snapshot(merged=True, state="open"))
    assert report["status"] == "blocked"


def test_unexpected_snapshot_fields_are_rejected():
    data = snapshot()
    data["token"] = "not-allowed"
    try:
        module.build_plan(data)
    except module.PlanError:
        pass
    else:
        raise AssertionError("unexpected credential-bearing fields must be rejected")


def test_commit_parent_observation_is_required():
    data = snapshot()
    del data["source_pr"]["commits"][0]["parents"]
    try:
        module.build_plan(data)
    except module.PlanError:
        pass
    else:
        raise AssertionError("missing parent observations must be rejected")


def test_repository_identity_rejects_url_or_credential_material():
    data = snapshot()
    data["repository"]["name"] = "project?token=secret"
    try:
        module.build_plan(data)
    except module.PlanError:
        pass
    else:
        raise AssertionError("repository identity must not contain URL or credential material")
