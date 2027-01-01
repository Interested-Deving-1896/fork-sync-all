"""Dry-run safety coverage for documentation and artifact publisher workflows."""

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

PUBLISH_WORKFLOWS = (
    "generate-book-pages.yml",
    "update-book-index.yml",
    "sync-eggs-docs-to-book.yml",
    "generate-dep-graph.yml",
    "generate-sbom.yml",
    "check-accessibility.yml",
    "bdfs-package.yml",
    "validate-config.yml",
    "post-flush-prep.yml",
)

LIVE_ONLY = "inputs.dry_run != true"
STRING_LIVE_ONLY = "github.event.inputs.dry_run != 'true'"
DRY_RUN = "inputs.dry_run == true"
STRING_DRY_RUN = "github.event.inputs.dry_run == 'true'"


def workflow_text(name: str) -> str:
    return (WORKFLOWS / name).read_text()


def workflow(name: str) -> dict:
    return yaml.safe_load(workflow_text(name))


def step(name: str, job: str, step_name: str) -> dict:
    steps = workflow(name)["jobs"][job]["steps"]
    return next(item for item in steps if item.get("name") == step_name)


def assert_live_only(item: dict) -> None:
    condition = str(item.get("if", ""))
    assert LIVE_ONLY in condition
    assert STRING_LIVE_ONLY in condition


def assert_dry_run_only(item: dict) -> None:
    condition = str(item.get("if", ""))
    assert DRY_RUN in condition
    assert STRING_DRY_RUN in condition


def test_all_publishers_expose_boolean_dry_run_dispatch_input() -> None:
    for name in PUBLISH_WORKFLOWS:
        text = workflow_text(name)
        assert "workflow_dispatch:" in text, name
        assert "dry_run:" in text, name
        assert "type: boolean" in text, name


def test_document_generation_runs_but_git_writes_are_live_only() -> None:
    cases = (
        ("generate-book-pages.yml", "generate", "Generate pages", "Publish generated pages as a pull request"),
        ("update-book-index.yml", "update", "Regenerate all book pages", "Publish book index as a pull request"),
    )
    for name, job, build_name, publish_name in cases:
        assert "if" not in step(name, job, build_name), name
        publisher = step(name, job, publish_name)
        assert LIVE_ONLY in str(publisher.get("if", ""))
        assert STRING_LIVE_ONLY in str(publisher.get("if", ""))
        assert publisher.get("env", {}).get("GH_TOKEN") == "${{ github.token }}"
        assert "scripts/publish-generated-pr.sh" in publisher.get("run", "")

    helper = (ROOT / "scripts" / "publish-generated-pr.sh").read_text()
    assert 'git switch -c "$branch"' in helper
    assert 'git push origin "HEAD:refs/heads/$branch"' in helper
    assert 'gh auth setup-git' in helper
    assert helper.index(': "${GH_TOKEN:?') < helper.index('gh auth setup-git')
    assert helper.index('gh auth setup-git') < helper.index('git push origin "HEAD:refs/heads/$branch"')
    assert 'GITHUB_RUN_ATTEMPT' in helper
    assert 'GITHUB_RUN_ID}-attempt-${GITHUB_RUN_ATTEMPT}' in helper
    assert "gh pr create" in helper
    assert "--base main" in helper
    assert "git push origin main" not in helper

    index_publish = step(
        "update-book-index.yml", "update", "Publish book index as a pull request"
    )["run"]
    assert "DOCS/generated/" in index_publish
    assert "DOCS/workflow-triggers.md" in index_publish
    # DOCS/README.md and DOCS/AGENTS.md are intentionally ignored build-time copies.
    stage = step("update-book-index.yml", "update", "Stage README + AGENTS into DOCS/")["run"]
    assert "cp README.md DOCS/README.md" in stage
    assert "cp AGENTS.md DOCS/AGENTS.md" in stage
    assert "DOCS/README.md" not in index_publish
    assert "DOCS/AGENTS.md" not in index_publish
    assert "docs/workflow-triggers.md" in index_publish

    assert_dry_run_only(step("generate-book-pages.yml", "generate", "Report dry-run changes"))
    assert_dry_run_only(step("update-book-index.yml", "update", "Report dry-run changes"))


def test_cross_repository_egg_docs_sync_keeps_its_own_dry_run_guard() -> None:
    publisher = step(
        "sync-eggs-docs-to-book.yml", "sync-docs", "Commit and push if changed"
    )
    assert_live_only(publisher)
    checkout = step(
        "sync-eggs-docs-to-book.yml", "sync-docs", "Checkout penguins-eggs-book"
    )
    assert checkout.get("with", {}).get("token") == "${{ secrets.SYNC_TOKEN }}"


def test_dependency_graph_script_defensively_suppresses_git_writes() -> None:
    workflow_source = workflow_text("generate-dep-graph.yml")
    script_source = (ROOT / "scripts" / "generate-dep-graph.sh").read_text()

    assert (
        "DRY_RUN: ${{ inputs.dry_run == true || "
        "github.event.inputs.dry_run == 'true' }}"
    ) in workflow_source
    assert (
        "PUSH_TO_REPO: ${{ github.event_name != 'workflow_dispatch' || "
        "inputs.push_to_repo == true }}"
    ) in workflow_source
    assert 'if [[ "$PUSH_TO_REPO" == "true" && "$DRY_RUN" != "true" ]]; then' in script_source
    assert 'DRY_RUN must be true or false' in script_source


def test_sbom_dry_run_keeps_generation_and_suppresses_artifact_upload() -> None:
    config = workflow("generate-sbom.yml")
    build_steps = config["jobs"]["generate"]["steps"]
    for build_name in (
        "Generate CycloneDX SBOM",
        "Generate SPDX SBOM",
        "Augment SBOM metadata",
        "Enrich SBOM components",
        "Score SBOM quality",
    ):
        assert "if" not in next(item for item in build_steps if item.get("name") == build_name)

    assert_live_only(step("generate-sbom.yml", "generate", "Upload SBOM artifacts"))
    assert_dry_run_only(step("generate-sbom.yml", "generate", "Report dry-run completion"))


def test_book_workflow_is_validation_only_and_cannot_publish_pages() -> None:
    config = workflow("deploy-book.yml")
    triggers = config.get(True, {})
    assert set(triggers) == {"workflow_dispatch"}
    assert not (triggers["workflow_dispatch"] or {}).get("inputs")
    assert config.get("permissions") == {"contents": "read"}
    assert set(config["jobs"]) == {"build"}
    build = config["jobs"]["build"]
    assert build.get("permissions") == {"contents": "read"}
    assert "if" not in step("deploy-book.yml", "build", "Build")
    assert "if" not in step(
        "deploy-book.yml", "build", "Validate rendered documentation links"
    )

    source = workflow_text("deploy-book.yml")
    for forbidden in (
        "actions/upload-pages-artifact",
        "actions/deploy-pages",
        "pages: write",
        "id-token: write",
        "push:",
    ):
        assert forbidden not in source
    assert "workflow_dispatch:" in source

def test_accessibility_dry_run_audits_without_upload_or_git_write() -> None:
    assert "dry_run" not in str(step("check-accessibility.yml", "audit", "Run accessibility audit").get("if", ""))
    assert_live_only(step("check-accessibility.yml", "audit", "Upload accessibility artifacts"))
    assert_live_only(step("check-accessibility.yml", "audit", "Cache npm global packages"))
    assert_live_only(step("check-accessibility.yml", "audit", "Commit audio + Braille outputs"))
    assert_dry_run_only(step("check-accessibility.yml", "audit", "Report dry-run completion"))
    checkout = step("check-accessibility.yml", "audit", "Checkout")
    assert checkout.get("with", {}).get("token") == "${{ github.token }}"


def test_remaining_flush_artifacts_are_suppressed_in_dry_run() -> None:
    bdfs_upload = step("bdfs-package.yml", "package", "Upload artifact")
    assert "inputs.dry_run" in str(bdfs_upload.get("if", ""))

    validate_upload = step(
        "validate-config.yml", "scan-agent-configs", "Upload AgentShield report"
    )
    assert_live_only(validate_upload)


def test_post_flush_rehearsal_does_not_write_quota_variable() -> None:
    cases = (
        ("pre-flush-prep.yml", "prep"),
        ("post-flush-prep.yml", "verify"),
    )
    for workflow_name, job_name in cases:
        quota = step(workflow_name, job_name, "Quota pre-flight")
        value = quota["env"]["QUOTA_WRITE_VAR"]
        assert "inputs.dry_run == true" in value
        assert "github.event.inputs.dry_run == 'true'" in value
        assert "'false' || 'true'" in value


def test_publisher_auth_fix_retriggers_generated_documentation_on_main() -> None:
    config = workflow("update-workflow-triggers-doc.yml")
    triggers = config.get("on", config.get(True, {}))

    for event in ("push", "pull_request"):
        paths = triggers[event]["paths"]
        assert "scripts/publish-generated-pr.sh" in paths
        assert "tests/test_publish_workflow_dry_run_safety.py" in paths
