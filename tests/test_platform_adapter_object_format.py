import subprocess
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TEST_SCRIPT = ROOT / "scripts/tests/test-platform-adapter-object-format.sh"


def test_platform_adapter_git_object_format_contract() -> None:
    result = subprocess.run(
        ["bash", str(TEST_SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "platform-adapter Git object-format contract: ok" in result.stdout

def test_platform_sync_detects_source_before_create_and_verifies_destination() -> None:
    script = (ROOT / "scripts/git-platform-sync.sh").read_text()
    body = script.split("_sync_repo() {", 1)[1].split("\n}", 1)[0]
    assert body.index("git clone --bare") < body.index("pa_local_git_object_format")
    assert body.index("pa_local_git_object_format") < body.index("pa_create_repo")
    assert body.index("pa_repo_object_format") < body.index("_git_push_retry")
    assert "pa_git_object_format_supported" in body


def test_clone_org_detects_and_verifies_format_before_any_push() -> None:
    script = (ROOT / "scripts/clone-org.sh").read_text()
    body = script.split("clone_and_push() {", 1)[1].split("\n}\n\n# ── Main", 1)[0]
    assert body.index("git clone") < body.index("git_repo_object_format")
    assert body.index("git_repo_object_format") < body.index("gh_create_repo")
    assert body.index("gh_repo_hash_algorithm") < body.index("push_branches_encoded")
    assert body.index("gh_repo_exists") < body.index("gh_create_repo")
    assert 'case "$exists_rc" in' in body and "lookup status" in body
    assert "object-format mismatch" in body.lower()


def test_platform_adapter_does_not_assume_non_github_format_support() -> None:
    adapter = (ROOT / "scripts/includes/platform-adapter.sh").read_text()
    assert '[[ "$PA_PLATFORM" == "github" && "$PA_HOST" == "https://github.com" ]]' in adapter
    assert '"${PA_API}/repos/${namespace}/${project}/hash-algorithm"' in adapter
    assert "No verified Git object-format creation contract" in adapter
    assert '"hash_algorithm":sys.argv[3]' in adapter

def test_platform_sync_distinguishes_missing_from_unknown_destination() -> None:
    script = (ROOT / "scripts/git-platform-sync.sh").read_text()
    adapter = (ROOT / "scripts/includes/platform-adapter.sh").read_text()
    assert "target_exists_rc" in script
    assert '[[ "$PA_LAST_HTTP_CODE" == "404" ]] && return 1' in adapter
    assert "return 2" in adapter
    assert "refusing create" in adapter

def test_architecture_repo_creation_requests_sha256_on_github_com() -> None:
    source = ROOT / "scripts/create-arch-repos.py"
    spec = importlib.util.spec_from_file_location("create_arch_repos_test", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    calls: list[list[str]] = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if "repos/Interested-Deving-1896/demo" in command and "--jq" in command:
            return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 404: Not Found")
        if "--method" in command and "POST" in command:
            return SimpleNamespace(returncode=0, stdout="{}", stderr="")
        if "repos/Interested-Deving-1896/demo/hash-algorithm" in command:
            return SimpleNamespace(
                returncode=0, stdout='{"hash_algorithm":"sha256"}', stderr=""
            )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    with patch.object(module.subprocess, "run", side_effect=fake_run), patch.object(
        module.time, "sleep"
    ):
        assert module.create_repo("demo", "description", "https://example.invalid", ["kernel"])

    create_command = calls[1]
    assert create_command[:4] == ["gh", "api", "--hostname", "github.com"]
    assert "--method" in create_command and "POST" in create_command
    assert "orgs/Interested-Deving-1896/repos" in create_command
    assert "hash_algorithm=sha256" in create_command
    assert "private=false" in create_command
    assert "auto_init=false" in create_command


def test_architecture_repo_lookup_is_pinned_to_github_com() -> None:
    source = ROOT / "scripts/create-arch-repos.py"
    spec = importlib.util.spec_from_file_location("create_arch_repos_lookup_test", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    with patch.object(
        module.subprocess,
        "run",
        return_value=SimpleNamespace(returncode=0, stdout="demo", stderr=""),
    ) as run:
        assert module.repo_exists("demo") == 0
    assert run.call_args.args[0][:4] == ["gh", "api", "--hostname", "github.com"]

def test_architecture_repo_creation_refuses_unknown_existence_state() -> None:
    source = ROOT / "scripts/create-arch-repos.py"
    spec = importlib.util.spec_from_file_location("create_arch_repos_unknown_test", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    with patch.object(
        module.subprocess,
        "run",
        return_value=SimpleNamespace(returncode=1, stdout="", stderr="HTTP 403: Forbidden"),
    ) as run:
        assert not module.create_repo("demo", "description", "", ["kernel"])
    assert run.call_count == 1

def test_repo_manifest_import_checks_source_and_target_formats_before_push() -> None:
    script = (ROOT / "scripts/repo-manifest.sh").read_text()
    body = script.split("do_import() {", 1)[1].split("\n}\n\n# ── Dispatch", 1)[0]
    assert body.index("git clone --mirror") < body.index("git_repo_object_format")
    assert body.index("git_repo_object_format") < body.index("gh_create_repo")
    assert body.index("gh_repo_hash_algorithm") < body.index("push_branches_encoded")
    assert "gh_repo_exists" in body and "exists_rc" in body
    assert "|| true" not in body[body.index("gh_create_repo"):body.index("local target_url") ]


def test_bootstrap_org_verifies_fork_format_and_has_no_manual_create_fallback() -> None:
    script = (ROOT / "scripts/bootstrap-org.sh").read_text()
    body = script.split("fork_or_push_repo() {", 1)[1].split("\n}\n\nset_template_flag", 1)[0]
    assert "gh_repo_hash_algorithm" in body
    assert "gh_repo_exists" in body
    assert "object-format mismatch" in body.lower()
    assert "refusing manual create fallback" in body
    assert "push bootstrap-target" not in body

def test_architecture_repo_audit_tracks_new_dry_run_output_and_org_api() -> None:
    script = (ROOT / "scripts/audit-arch-repos.sh").read_text()
    assert 'grep "\\[dry-run\\] gh repo create"' in script
    assert '"orgs/${USER}/repos?per_page=100&page=${page}"' in script
    assert 'gh api --hostname github.com' in script

def test_changed_shell_scripts_parse_with_bash_n() -> None:
    paths = [
        "scripts/includes/platform-adapter.sh",
        "scripts/includes/gh-api.sh",
        "scripts/git-platform-sync.sh",
        "scripts/clone-org.sh",
        "scripts/repo-manifest.sh",
        "scripts/bootstrap-org.sh",
        "scripts/audit-arch-repos.sh",
        "scripts/tests/test-platform-adapter-object-format.sh",
        "scripts/merge-to-monorepo.sh",
        "scripts/mirror-rpm.sh",
        "scripts/mirror-flatpak.sh",
        "scripts/sync-template.sh",
        "scripts/import-repo.sh",
        "scripts/mirror-orgs.sh",
        "scripts/sync-registered-imports.sh",
        "scripts/sync-to-gitlab.sh",
        "scripts/mirror-osp-to-gitlab.sh",
        "scripts/sync-from-gitlab.sh",
        "scripts/sync-registered-imports.sh",
    ]
    for relative_path in paths:
        result = subprocess.run(
            ["bash", "-n", str(ROOT / relative_path)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, f"{relative_path}: {result.stderr}"


def test_monorepo_rejects_empty_source_set_before_destination_setup() -> None:
    script = (ROOT / "scripts/merge-to-monorepo.sh").read_text()
    main = script.split("# ── Main", 1)[1]
    assert main.index('(( total > 0 ))') < main.index('setup_monorepo "$mono_dir"')
    assert "No valid source repository entries were supplied; refusing destination creation" in main


def test_monorepo_captures_source_format_before_history_rewrite() -> None:
    script = (ROOT / "scripts/merge-to-monorepo.sh").read_text()
    prepare = script.split("prepare_source_repo() {", 1)[1].split("\n}\n\n# ── N-parent merge", 1)[0]
    assert prepare.index("git_repo_object_format") < prepare.index("filter-repo")
    assert "source_format" in prepare and "target_format" in prepare
    assert "Native object-format mismatch" in prepare


def test_monorepo_destination_creation_is_source_format_aware_and_fail_closed() -> None:
    script = (ROOT / "scripts/merge-to-monorepo.sh").read_text()
    setup = script.split("setup_monorepo() {", 1)[1].split("\n}\n\n# ── Single repo preparation", 1)[0]
    assert 'gh_repo_exists "${MONOREPO_OWNER}/${MONOREPO_NAME}"' in setup
    assert 'gh_repo_hash_algorithm "${MONOREPO_OWNER}/${MONOREPO_NAME}"' in setup
    assert "Monorepo destination existence is unknown" in setup
    assert '"hash_algorithm":"sha256"' in setup
    assert "Native object-format mismatch" in script
    assert "gh_api POST" in setup


def test_monorepo_shell_script_parses() -> None:
    result = subprocess.run(
        ["bash", "-n", str(ROOT / "scripts/merge-to-monorepo.sh")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_github_pages_repository_creation_requests_and_verifies_sha256() -> None:
    for relative_path, repo_name in (
        ("scripts/mirror-rpm.sh", "rpm-repo"),
        ("scripts/mirror-flatpak.sh", "flatpak-repo"),
    ):
        script = (ROOT / relative_path).read_text()
        assert f'gh_repo_exists "${{TARGET_ORG}}/{repo_name}"' in script
        assert '"hash_algorithm":"sha256"' in script
        assert f'gh_repo_hash_algorithm "${{TARGET_ORG}}/{repo_name}"' in script
        assert '[[ "$created_format" == "sha256" ]]' in script
        assert "repository existence is unknown" in script
        assert 'git init --object-format="$target_format"' in script


def test_template_create_mode_uses_tri_state_lookup_and_sha256_readback() -> None:
    script = (ROOT / "scripts/sync-template.sh").read_text()
    create = script.split("run_create() {", 1)[1].split("\n}\n\n# ── main", 1)[0]
    assert 'gh_repo_exists "${GITHUB_OWNER}/${NEW_REPO_NAME}"' in create
    assert 'hash_algorithm: "sha256"' in create
    assert 'gh_repo_hash_algorithm "${GITHUB_OWNER}/${NEW_REPO_NAME}"' in create
    assert '[[ "$created_format" == "sha256" ]]' in create
    assert "Repository existence is unknown" in create
    assert "Existing repo format is unknown" in create


def test_import_repo_uses_tri_state_existence_for_primary_and_mirror_targets() -> None:
    script = (ROOT / "scripts/import-repo.sh").read_text()
    assert 'gh_repo_exists "${GITHUB_OWNER}/${target_name}"' in script
    assert 'case "$local_exists_rc" in' in script
    assert 'error "Target existence is unknown' in script
    assert 'gh_repo_exists "${org}/${target_name}"' in script
    assert 'case "$org_exists_rc" in' in script
    assert "refusing mirror create/push" in script


def test_mirror_orgs_confirms_graphql_absence_with_rest_404_before_create() -> None:
    script = (ROOT / "scripts/mirror-orgs.sh").read_text()
    body = script.split("ensure_repo_exists() {", 1)[1].split("\n}\n\nsync_default_branch", 1)[0]
    assert 'gh_repo_exists "${org}/${repo}"' in body
    assert 'gh_repo_exists "${org}/${repo}"' in body
    assert "destination existence is unknown" in body
    assert "destination inventory is incomplete" in body
    assert 'gh_create_repo "$org" "$repo" "$source_format"' in body


def test_registered_imports_confirms_missing_targets_before_creation() -> None:
    script = (ROOT / "scripts/sync-registered-imports.sh").read_text()
    body = script.split("ensure_gh_repo() {", 1)[1].split("\n}\n\nsync_entry()", 1)[0]
    assert 'gh_repo_exists "${GITHUB_OWNER}/${target_name}"' in body
    assert "Only an authoritative 404 permits repository creation" in script
    assert "Target existence is unknown" in body
    assert 'gh_create_repo "$GITHUB_OWNER" "$target_name" "$source_format"' in body
    assert 'gh_repo_hash_algorithm "${GITHUB_OWNER}/${target_name}"' in body


def test_gitlab_destination_writers_fail_closed_without_native_format_contract() -> None:
    for relative_path in ("scripts/sync-to-gitlab.sh", "scripts/mirror-osp-to-gitlab.sh"):
        script = (ROOT / relative_path).read_text()
        assert "pa_git_object_format_supported" in script
        assert "GitLab native Git object-format capability is unverified" in script
        assert "refusing" in script


def test_gitlab_to_github_sync_checks_source_and_destination_format_before_push() -> None:
    script = (ROOT / "scripts/sync-from-gitlab.sh").read_text()
    body = script.split("sync_repo() {", 1)[1].split("\n}\n\n# ── main", 1)[0]
    assert body.index("pa_local_git_object_format") < body.index("push_branches_decoded")
    assert body.index("pa_repo_object_format") < body.index("push_branches_decoded")
    assert "Git object-format mismatch" in body
    assert "Cannot verify GitHub destination object format; refusing push" in body


def test_kde_gitlab_mirror_is_disabled_until_provider_format_contract_is_verified() -> None:
    import ast

    source = (ROOT / "scripts/init-kde-groups-mirror.py").read_text()
    ast.parse(source)
    assert "GITLAB_NATIVE_OBJECT_FORMAT_CONTRACT_VERIFIED = False" in source
    assert "GitLab native Git object-format capability is unverified" in source
    assert source.index("GITLAB_NATIVE_OBJECT_FORMAT_CONTRACT_VERIFIED") < source.index("# Fetch all KDE groups")
