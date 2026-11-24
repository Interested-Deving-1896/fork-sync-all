"""Regression guards for the monorepo importer safety boundary.

These checks are intentionally static and supplement (not replace) end-to-end
Git integration tests with isolated temporary repositories.
"""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
IMPORTER = (ROOT / "scripts/merge-to-monorepo.sh").read_text()
GH_API = (ROOT / "scripts/includes/gh-api.sh").read_text()


def test_importer_never_uses_force_push_fallback():
    push_section = IMPORTER.split("# Fast-forward-only push.", 1)[1]
    assert "--force-with-lease" not in push_section
    assert "--force " not in push_section
    assert "force-push is prohibited" in push_section


def test_importer_never_fakes_source_merge_with_ours_strategy():
    assert "-s ours" not in IMPORTER
    assert "ours-only merge" in IMPORTER


def test_lfs_fetch_failure_is_fatal_when_lfs_is_enabled():
    assert 'git -C "$work_dir" lfs fetch --all' in IMPORTER
    lfs_section = IMPORTER.split('git -C "$work_dir" lfs fetch --all', 1)[1].split("\n  fi", 1)[0]
    assert "return 1" in lfs_section


def test_source_preparation_and_incomplete_merge_block_destination_push():
    preparation_guard = IMPORTER.index('if [[ "$failed" -ne 0 || ${#src_dirs[@]} -ne "$total" ]]')
    setup = IMPORTER.index('setup_monorepo "$mono_dir"')
    merge_guard = IMPORTER.index('if [[ "$merged" -ne "$total" ]]')
    push = IMPORTER.index('git -C "$mono_dir" push')
    assert preparation_guard < setup < merge_guard < push
    assert "destination was not created, cloned, or pushed" in IMPORTER[preparation_guard:setup]
    assert "destination was not pushed" in IMPORTER[merge_guard:push]


def test_repository_creation_uses_owner_aware_helper_and_requested_privacy():
    assert 'gh_create_repo "${MONOREPO_OWNER}" "${MONOREPO_NAME}" "${MONOREPO_PRIVATE}"' in IMPORTER
    assert 'endpoint="${_GH_API}/user/repos"' in GH_API
    assert 'endpoint="${_GH_API}/orgs/${owner}/repos"' in GH_API
    assert '"private":sys.argv[2]=="true"' in GH_API


def test_nparent_errors_do_not_fall_back_to_partial_sequential_import():
    assert 'N-parent merge failed; refusing sequential fallback or destination push' in IMPORTER
    assert 'N-parent source fetch' in IMPORTER or 'Fetch failed for' in IMPORTER


def test_history_rewrite_failure_is_reported_to_caller():
    rewrite = IMPORTER.split('if ! git -C "$work_dir" filter-repo', 1)[1].split("\n  return 0", 1)[0]
    assert "return 1" in rewrite
    assert "History rewrite failed" in rewrite


def test_nparent_collision_and_tree_import_failures_abort_without_fallback():
    nparent = IMPORTER.split("nparent_merge() {", 1)[1].split("# ── Sequential merge", 1)[0]
    assert "N-parent import is unsafe with a destination collision; aborting" in nparent
    assert "read-tree failed" in nparent
    assert "return 1" in nparent
    assert "sequential_merge" not in nparent


def test_nparent_source_metadata_stays_aligned_after_preparation_failures():
    assert 'src_subdirs+=("$subdir")' in IMPORTER
    assert 'local subdir="${src_subdirs[$i]}"' in IMPORTER
    assert 'N-parent source/parent count mismatch; aborting' in IMPORTER



def test_read_only_preflight_runs_before_destination_setup():
    preflight = IMPORTER.index("# Read-only preflight:")
    setup = IMPORTER.index('setup_monorepo "$mono_dir"')
    assert preflight < setup
    assert "Duplicate destination subdirectory" in IMPORTER[preflight:setup]
    assert "Unsafe destination subdirectory" in IMPORTER[preflight:setup]
    assert "only HTTPS github.com repository URLs" in IMPORTER[preflight:setup]


def test_branch_map_is_passed_as_data_not_interpolated_python_source():
    branch_map = IMPORTER.split("map_branch() {", 1)[1].split("\n}", 1)[0]
    assert 'json.loads(sys.argv[1])' in branch_map
    assert '"$BRANCH_MAP" "$src" "$MONOREPO_BRANCH"' in branch_map
    assert "json.loads('${BRANCH_MAP}')" not in branch_map
    assert "print(m.get('${src}'" not in branch_map


def test_all_sources_are_prepared_before_destination_setup_or_merge():
    prepare = IMPORTER.index('prepare_source_repo "$url" "$subdir" "$src_dir"')
    setup = IMPORTER.index('setup_monorepo "$mono_dir"')
    sequential = IMPORTER.index('sequential_merge "$mono_dir"')
    nparent = IMPORTER.index('nparent_merge "$mono_dir"')
    failure_guard = IMPORTER.index('Source preparation incomplete')
    assert prepare < failure_guard < setup < sequential
    assert setup < nparent
    assert "destination was not created, cloned, or pushed" in IMPORTER[failure_guard:setup]


def test_preflight_escaping_handles_crlf_urls_and_branch_map_lines():
    expected_cr_strip = 'line="${line%%$' + "'" + r"\r" + "'}" + '"'
    assert expected_cr_strip in IMPORTER
    assert r"github\.com" in IMPORTER
    assert r"(\.git)?" in IMPORTER
    assert r'print("\n".join' in IMPORTER

def test_default_branch_detection_survives_filter_repo_removing_origin(tmp_path):
    import os
    import re
    import subprocess

    match = re.search(r"detect_default_branch\(\) \{.*?\n\}", IMPORTER, re.S)
    assert match, "detect_default_branch function must remain available"
    repo = tmp_path / "source"
    repo.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", "--initial-branch=develop", str(repo)],
        check=True,
    )
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
        check=True,
    )
    (repo / "README.md").write_text("source" + chr(10))
    subprocess.run(["git", "-C", str(repo), "add", "README.md"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "--quiet", "-m", "initial"],
        check=True,
    )
    # The rewritten clone has no origin remote; its checked-out branch must
    # still be detected rather than silently assuming main.
    result = subprocess.run(
        ["bash", "-c", match.group(0) + chr(10) + 'detect_default_branch "$1"' + chr(10), "_", str(repo)],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "BRANCH_MAP": '{"develop":"release/1.0"}'},
    )
    assert result.stdout.strip() == "develop"



def test_sequential_import_publishes_every_mapped_destination_branch():
    assert 'publish_branches=("$MONOREPO_BRANCH")' in IMPORTER
    sequential = IMPORTER.split("sequential_merge() {", 1)[1].split("# ── Main", 1)[0]
    assert 'publish_branches+=("$dest_branch")' in sequential
    assert 'for branch_name in "${publish_branches[@]}"; do' in IMPORTER
    assert 'push_refspecs+=("refs/heads/${branch_name}:refs/heads/${branch_name}")' in IMPORTER
    assert '"${push_refspecs[@]}"' in IMPORTER
    assert "--atomic" in IMPORTER


def test_new_mapped_branches_start_from_configured_baseline():
    sequential = IMPORTER.split("sequential_merge() {", 1)[1].split("# ── Main", 1)[0]
    assert 'checkout -b "$dest_branch" "$MONOREPO_BRANCH"' in sequential
    assert "whichever mapped branch happened to be processed immediately before" in sequential

def test_nparent_ref_and_checkout_updates_fail_closed():
    nparent = IMPORTER.split("nparent_merge() {", 1)[1].split("# ── Sequential merge", 1)[0]
    assert 'write-tree 2>/dev/null)' in nparent
    assert 'Unable to write N-parent merge tree' in nparent
    assert 'Unable to create N-parent merge commit' in nparent
    assert 'update-ref "refs/heads/${MONOREPO_BRANCH}" "$commit_sha" "$mono_head"' in nparent
    assert 'Unable to update N-parent destination branch' in nparent
    assert 'checkout --force "$MONOREPO_BRANCH"' in nparent
    assert 'Unable to check out completed N-parent destination branch' in nparent
    assert 'checkout "$MONOREPO_BRANCH" -- 2>/dev/null || true' not in nparent



def test_new_remote_creation_is_deferred_until_local_merges_validate():
    setup = IMPORTER.split("setup_monorepo() {", 1)[1].split("\n}", 1)[0]
    assert "git init --quiet --initial-branch" in setup
    assert "gh_create_repo" not in setup
    remote_setup = IMPORTER.index('prepare_destination_remote "$mono_dir"')
    merged_guard = IMPORTER.index('if [[ "$merged" -ne "$total" ]]')
    assert merged_guard < remote_setup
    remote_function = IMPORTER.split("prepare_destination_remote() {", 1)[1].split("\n}", 1)[0]
    assert "gh_create_repo" in remote_function


def test_lfs_payloads_are_staged_and_uploaded_before_git_ref_publication():
    assert 'cp -a "$src_dir/.git/lfs/objects/."' in IMPORTER
    assert 'git -C "$mono_dir" lfs fsck' in IMPORTER
    assert 'git -C "$mono_dir" lfs push --all origin' in IMPORTER
    lfs_push = IMPORTER.index('git -C "$mono_dir" lfs push --all origin')
    git_push = IMPORTER.index('git -C "$mono_dir" push origin')
    assert lfs_push < git_push
    lfs_section = IMPORTER[lfs_push:git_push]
    assert "error" in lfs_section
    assert "refusing destination ref publication" in lfs_section


def test_importer_and_workflow_default_to_non_publishing_dry_run():
    workflow = (ROOT / ".github/workflows/merge-to-monorepo.yml").read_text()
    assert 'DRY_RUN="${DRY_RUN:-true}"' in IMPORTER
    assert 'DRY_RUN must be true or false' in IMPORTER
    assert 'dry_run:' in workflow
    assert '      dry_run:\n        description:' in workflow
    assert '        default: true\n' in workflow.split('      dry_run:', 1)[1]
    assert 'DRY_RUN: ${{ inputs.dry_run }}' in workflow

    dry_run = IMPORTER.index('if [[ "$DRY_RUN" == "true" ]]')
    remote_setup = IMPORTER.index('prepare_destination_remote "$mono_dir"')
    lfs_upload = IMPORTER.index('git -C "$mono_dir" lfs push --all origin')
    git_push = IMPORTER.index('git -C "$mono_dir" push origin')
    mirror_dispatch = IMPORTER.index('add-mirror-repo.yml/dispatches')
    assert dry_run < remote_setup < lfs_upload < git_push < mirror_dispatch
    dry_run_section = IMPORTER[dry_run:remote_setup]
    assert 'budget_report' in dry_run_section
    assert 'exit 0' in dry_run_section


def _init_git_repo(path, branch="main", files=None):
    import subprocess

    path.mkdir()
    subprocess.run(["git", "init", "--quiet", f"--initial-branch={branch}", str(path)], check=True)
    subprocess.run(["git", "-C", str(path), "config", "user.name", "Importer Test"], check=True)
    subprocess.run(["git", "-C", str(path), "config", "user.email", "importer-test@example.invalid"], check=True)
    for name, content in (files or {}).items():
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content + chr(10))
    subprocess.run(["git", "-C", str(path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(path), "commit", "--quiet", "--allow-empty", "-m", "fixture"], check=True)


def _run_extracted_nparent(tmp_path, source_files, destination_files):
    import os
    import re
    import subprocess

    match = re.search(r"nparent_merge\(\) \{.*?\n\}", IMPORTER, re.S)
    assert match, "nparent_merge function must remain available"
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    _init_git_repo(source, files=source_files)
    _init_git_repo(destination, files=destination_files)
    command = (
        'info() { :; }\n'
        'warn() { echo "$*" >&2; }\n'
        'budget_check() { return 0; }\n'
        'MONOREPO_BRANCH=main\n'
        'src_subdirs=("services/a")\n'
        + match.group(0)
        + '\nnparent_merge "$1" "$2"\n'
    )
    result = subprocess.run(
        ["bash", "-c", command, "_", str(destination), str(source)],
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"},
    )
    return result, destination


def test_nparent_merge_builds_real_multi_parent_commit(tmp_path):
    import subprocess

    result, destination = _run_extracted_nparent(
        tmp_path,
        {"services/a/source.txt": "source payload"},
        {"README.md": "destination baseline"},
    )
    assert result.returncode == 0, result.stderr
    parents = subprocess.check_output(
        ["git", "-C", str(destination), "rev-list", "--parents", "-n", "1", "HEAD"],
        text=True,
    ).split()
    assert len(parents) == 3, "destination commit must have itself plus two parents"
    assert (destination / "services/a/source.txt").read_text() == "source payload\n"
    assert (destination / "README.md").read_text() == "destination baseline\n"


def test_nparent_merge_rejects_existing_destination_subdirectory(tmp_path):
    import subprocess

    result, destination = _run_extracted_nparent(
        tmp_path,
        {"services/a/source.txt": "source payload"},
        {"services/a/existing.txt": "keep me"},
    )
    assert result.returncode != 0
    assert "Path collision" in result.stderr
    assert subprocess.check_output(
        ["git", "-C", str(destination), "rev-list", "--count", "HEAD"], text=True
    ).strip() == "1", "failed import must leave destination HEAD unchanged"
    assert (destination / "services/a/existing.txt").read_text() == "keep me\n"
    assert not (destination / "services/a/source.txt").exists()


def test_lfs_payloads_survive_source_fetch_destination_upload_and_clone(tmp_path):
    import os
    import shutil
    import subprocess

    if not shutil.which("git-lfs"):
        import pytest
        pytest.skip("git-lfs is not installed")

    def git(repo, *args, env=None):
        subprocess.run(["git", "-C", str(repo), *args], check=True, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    source_remote = tmp_path / "source.git"
    source = tmp_path / "source"
    prepared = tmp_path / "prepared"
    destination = tmp_path / "destination"
    destination_remote = tmp_path / "destination.git"
    consumer = tmp_path / "consumer"
    subprocess.run(["git", "init", "--bare", str(source_remote)], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    subprocess.run(["git", "init", "--bare", str(destination_remote)], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    subprocess.run(["git", "--git-dir", str(source_remote), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
    subprocess.run(["git", "--git-dir", str(destination_remote), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
    subprocess.run(["git", "init", "--initial-branch=main", str(source)], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    git(source, "config", "user.name", "LFS Test")
    git(source, "config", "user.email", "lfs-test@example.invalid")
    git(source, "lfs", "install", "--local")
    git(source, "lfs", "track", "*.bin")
    payload = os.urandom(128 * 1024)
    (source / "payload.bin").write_bytes(payload)
    git(source, "add", ".gitattributes", "payload.bin")
    git(source, "commit", "-m", "add LFS payload")
    git(source, "remote", "add", "origin", str(source_remote))
    git(source, "push", "origin", "main")

    skip_smudge = {**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"}
    subprocess.run(["git", "clone", str(source_remote), str(prepared)], check=True,
                   env=skip_smudge, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    git(prepared, "lfs", "fetch", "--all")

    subprocess.run(["git", "init", "--initial-branch=main", str(destination)], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    git(destination, "config", "user.name", "LFS Test")
    git(destination, "config", "user.email", "lfs-test@example.invalid")
    git(destination, "lfs", "install", "--local")
    git(destination, "remote", "add", "source", str(source_remote))
    git(destination, "fetch", "source", "main")
    subprocess.run(["git", "-C", str(destination), "checkout", "-b", "main", "FETCH_HEAD"],
                   check=True, env=skip_smudge, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    shutil.copytree(prepared / ".git/lfs/objects", destination / ".git/lfs/objects",
                    dirs_exist_ok=True)
    git(destination, "remote", "add", "origin", str(destination_remote))
    git(destination, "lfs", "fsck")
    git(destination, "lfs", "push", "--all", "origin")
    git(destination, "push", "origin", "main")
    subprocess.run(["git", "clone", str(destination_remote), str(consumer)], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    git(consumer, "lfs", "install", "--local")
    git(consumer, "lfs", "pull")
    assert (consumer / "payload.bin").read_bytes() == payload


def test_sequential_merge_imports_source_and_tracks_mapped_branch(tmp_path):
    import os
    import re
    import subprocess

    def extract(name):
        match = re.search(rf"{name}\(\) \{{.*?\n\}}", IMPORTER, re.S)
        assert match, f"{name} function must remain available"
        return match.group(0)

    source = tmp_path / "source"
    destination = tmp_path / "destination"
    _init_git_repo(source, branch="develop", files={"services/a/source.txt": "source payload"})
    _init_git_repo(destination, files={"README.md": "destination baseline"})
    command = (
        "info() { :; }\n"
        "warn() { echo \"$*\" >&2; }\n"
        "MONOREPO_BRANCH=main\n"
        "publish_branches=(main)\n"
        + extract("detect_default_branch") + "\n"
        + extract("map_branch") + "\n"
        + extract("sequential_merge")
        + '\nsequential_merge "$1" "$2" "services/a" "https://github.com/example/source"\n'
        + "declare -p publish_branches\n"

    )
    result = subprocess.run(
        ["bash", "-c", command, "_", str(destination), str(source)],
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "BRANCH_MAP": '{"develop":"release/1.0"}'},
    )
    assert result.returncode == 0, result.stderr
    assert 'declare -a publish_branches=([0]="main" [1]="release/1.0")' in result.stdout
    assert subprocess.check_output(
        ["git", "-C", str(destination), "branch", "--show-current"], text=True
    ).strip() == "release/1.0"
    parents = subprocess.check_output(
        ["git", "-C", str(destination), "rev-list", "--parents", "-n", "1", "HEAD"],
        text=True,
    ).split()
    assert len(parents) == 3
    assert (destination / "services/a/source.txt").read_text() == "source payload\n"
    assert (destination / "README.md").read_text() == "destination baseline\n"


def test_sequential_merge_conflict_aborts_without_changing_destination_tree(tmp_path):
    import os
    import re
    import subprocess

    def extract(name):
        match = re.search(rf"{name}\(\) \{{.*?\n\}}", IMPORTER, re.S)
        assert match, f"{name} function must remain available"
        return match.group(0)

    source = tmp_path / "source"
    destination = tmp_path / "destination"
    _init_git_repo(source, branch="develop", files={"services/a/conflict.txt": "source version"})
    _init_git_repo(destination, files={"services/a/conflict.txt": "destination version"})
    command = (
        "set -o pipefail\n"
        "info() { :; }\n"
        "warn() { echo \"$*\" >&2; }\n"
        "MONOREPO_BRANCH=main\n"
        "BRANCH_MAP='{}'\n"
        "publish_branches=(main)\n"
        + extract("detect_default_branch") + "\n"
        + extract("map_branch") + "\n"
        + extract("sequential_merge")
        + '\nsequential_merge "$1" "$2" "services/a" "https://github.com/example/source"\n'
    )
    result = subprocess.run(
        ["bash", "-c", command, "_", str(destination), str(source)],
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"},
    )
    assert result.returncode != 0
    assert "Merge conflict" in result.stderr
    assert subprocess.check_output(
        ["git", "-C", str(destination), "rev-list", "--count", "HEAD"], text=True
    ).strip() == "1", "failed merge must not create a destination merge commit"
    assert (destination / "services/a/conflict.txt").read_text() == "destination version\n"


def test_sequential_merge_is_idempotent_for_same_source_commit(tmp_path):
    import os
    import re
    import subprocess

    def extract(name):
        match = re.search(rf"{name}\(\) \{{.*?\n\}}", IMPORTER, re.S)
        assert match, f"{name} function must remain available"
        return match.group(0)

    source = tmp_path / "source"
    destination = tmp_path / "destination"
    _init_git_repo(source, branch="develop", files={"services/a/source.txt": "stable payload"})
    _init_git_repo(destination, files={"README.md": "destination baseline"})
    command = (
        "set -o pipefail\n"
        "info() { :; }\n"
        "warn() { echo \"$*\" >&2; }\n"
        "MONOREPO_BRANCH=main\n"
        "BRANCH_MAP='{}'\n"
        "publish_branches=(main)\n"
        + extract("detect_default_branch") + "\n"
        + extract("map_branch") + "\n"
        + extract("sequential_merge")
        + '\nsequential_merge "$1" "$2" "services/a" "https://github.com/example/source" || exit 11\n'
        + 'first=$(git -C "$1" rev-list --count HEAD)\n'
        + 'sequential_merge "$1" "$2" "services/a" "https://github.com/example/source" || exit 12\n'
        + 'second=$(git -C "$1" rev-list --count HEAD)\n'
        + 'printf "COUNTS=%s,%s\\n" "$first" "$second"\n'
    )
    result = subprocess.run(
        ["bash", "-c", command, "_", str(destination), str(source)],
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"},
    )
    assert result.returncode == 0, result.stderr
    assert "COUNTS=3,3" in result.stdout
    assert (destination / "services/a/source.txt").read_text() == "stable payload\n"


def test_destination_validation_requires_matching_identity_active_repo_and_push_access():
    import os
    import re
    import subprocess

    match = re.search(r"validate_existing_destination\(\) \{.*?\n\}", IMPORTER, re.S)
    assert match, "destination validator must remain available"
    function = match.group(0)
    prefix = (
        'MONOREPO_OWNER=Expected-Owner\n'
        'MONOREPO_NAME=expected-repo\n'
        'error() { echo "$*" >&2; exit 1; }\n'
        + function
        + '\nvalidate_existing_destination "$1"\n'
    )

    def validate(payload):
        return subprocess.run(
            ["bash", "-c", prefix, "_", payload],
            capture_output=True,
            text=True,
            env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"},
        )

    valid = '{"owner":{"login":"expected-owner"},"name":"Expected-Repo","archived":false,"disabled":false,"permissions":{"push":true}}'
    assert validate(valid).returncode == 0
    wrong_owner = '{"owner":{"login":"other-owner"},"name":"expected-repo","permissions":{"push":true}}'
    assert validate(wrong_owner).returncode != 0
    no_push = '{"owner":{"login":"expected-owner"},"name":"expected-repo","permissions":{"pull":true}}'
    assert validate(no_push).returncode != 0
    archived = '{"owner":{"login":"expected-owner"},"name":"expected-repo","archived":true,"permissions":{"push":true}}'
    assert validate(archived).returncode != 0


def test_missing_lfs_payload_blocks_destination_git_ref_publication(tmp_path):
    import os
    import re
    import shutil
    import subprocess

    if not shutil.which("git-lfs"):
        import pytest
        pytest.skip("git-lfs is not installed")

    destination = tmp_path / "destination"
    remote = tmp_path / "destination.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    subprocess.run(["git", "--git-dir", str(remote), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
    subprocess.run(["git", "init", "--initial-branch=main", str(destination)], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def git(*args):
        subprocess.run(["git", "-C", str(destination), *args], check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    git("config", "user.name", "LFS Failure Test")
    git("config", "user.email", "lfs-failure@example.invalid")
    git("lfs", "install", "--local")
    git("lfs", "track", "*.bin")
    (destination / "payload.bin").write_bytes(os.urandom(32 * 1024))
    git("add", ".gitattributes", "payload.bin")
    git("commit", "-m", "add LFS payload")
    git("remote", "add", "origin", str(remote))
    shutil.rmtree(destination / ".git/lfs/objects")

    stage = IMPORTER.split("# Stage and verify LFS payloads locally.", 1)[1].split(
        "# Dry-run validates source preparation", 1
    )[0]
    push = IMPORTER.split("# Fast-forward-only push.", 1)[1].split('echo ""', 1)[0]
    command = (
        "set -o pipefail\n"
        "error() { echo \\"$*\\" >&2; exit 99; }\n"
        "sanitize() { cat; }\n"
        "info() { :; }\n"
        "USE_GIT_LFS=true\n"
        'mono_dir="$1"\n'
        "src_dirs=()\n"
        "publish_branches=(main)\n"
        + stage
        + '\npush_refspecs=()\nfor branch_name in "${publish_branches[@]}"; do push_refspecs+=("refs/heads/${branch_name}:refs/heads/${branch_name}"); done\n'
        + push
    )
    result = subprocess.run(
        ["bash", "-c", command, "_", str(destination)],
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"},
    )
    assert result.returncode == 99, result.stderr
    assert "Git LFS object verification failed" in result.stderr
    refs = subprocess.run(
        ["git", "--git-dir", str(remote), "show-ref"],
        capture_output=True,
        text=True,
    )
    assert refs.returncode != 0 and not refs.stdout.strip(), "failed LFS verification must publish no Git refs"
