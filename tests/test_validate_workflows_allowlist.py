import os
import re
import shutil
import subprocess
from pathlib import Path


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_allowlist_validator_scans_every_workflow():
    workflows = [
        name for name in os.listdir(os.path.join(REPO_ROOT, ".github", "workflows"))
        if name.endswith((".yml", ".yaml"))
    ]
    result = subprocess.run(
        ["bash", "scripts/validate-workflows.sh"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"all {len(workflows)} workflows are on the allowlist" in result.stdout


def test_avcarf_validation_workflows_are_explicitly_allowlisted():
    script = Path(REPO_ROOT, "scripts", "validate-workflows.sh").read_text(encoding="utf-8")
    match = re.search(r"ALLOWED_WORKFLOWS=\(\n(.*?)\n\)", script, re.DOTALL)
    assert match, "expected the strict ALLOWED_WORKFLOWS array"
    for filename in (
        "validate-avcarf-git-inspector.yml",
        "validate-avcarf-contracts.yml",
    ):
        assert f'"{filename}"' in match.group(1)


def test_unknown_workflow_is_rejected_by_the_strict_allowlist(tmp_path):
    root = Path(tmp_path)
    workflow_dir = root / ".github" / "workflows"
    includes_dir = root / "scripts" / "includes"
    workflow_dir.mkdir(parents=True)
    includes_dir.mkdir(parents=True)
    shutil.copy2(
        Path(REPO_ROOT, "scripts", "validate-workflows.sh"),
        root / "scripts" / "validate-workflows.sh",
    )
    shutil.copy2(
        Path(REPO_ROOT, "scripts", "includes", "budget.sh"),
        includes_dir / "budget.sh",
    )
    unknown = "unregistered-avcarf-test.yml"
    (workflow_dir / unknown).write_text("name: unregistered test\n", encoding="utf-8")

    result = subprocess.run(
        ["bash", str(root / "scripts" / "validate-workflows.sh")],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert f"UNKNOWN WORKFLOW: {unknown}" in result.stderr
    assert "blocking propagation" in result.stderr

def test_claim_calibration_workflow_is_explicitly_allowlisted():
    script = Path(REPO_ROOT, "scripts", "validate-workflows.sh").read_text(encoding="utf-8")
    match = re.search(r"ALLOWED_WORKFLOWS=\\(\\n(.*?)\\n\\)", script, re.DOTALL)
    assert match, "expected the strict ALLOWED_WORKFLOWS array"
    assert '"claim-calibration.yml"' in match.group(1)
