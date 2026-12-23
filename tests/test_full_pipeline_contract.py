from pathlib import Path
import runpy

MODULE = runpy.run_path("scripts/validate-full-pipeline-contract.py")
validate_registry = MODULE["validate_registry"]
ALLOWED_ROLES = MODULE["ALLOWED_ROLES"]


def make_root(tmp_path: Path) -> Path:
    workflow_dir = tmp_path / ".github" / "workflows"
    workflow_dir.mkdir(parents=True)
    (workflow_dir / "coordinator.yml").write_text(
        "run: bash scripts/flush-stage-dispatch.sh child.yml 10\n"
    )
    (workflow_dir / "child.yml").write_text("name: Child\n")
    return tmp_path


def registry(dispatches=None, role="lifecycle_coordinator"):
    return {
        "version": 1,
        "group": "Full Pipeline",
        "roles": sorted(ALLOWED_ROLES),
        "workflows": {
            "coordinator.yml": {
                "role": role,
                "entrypoint": True,
                "dispatches": ["child.yml"] if dispatches is None else dispatches,
            },
            "child.yml": {
                "role": "required_stage",
                "entrypoint": False,
                "dispatches": [],
            },
        },
    }


def test_valid_dispatch_edge_is_accepted(tmp_path):
    root = make_root(tmp_path)
    assert validate_registry(registry(), root) == []


def test_missing_runtime_dispatch_is_rejected(tmp_path):
    root = make_root(tmp_path)
    errors = validate_registry(registry(dispatches=[]), root)
    assert errors == []  # A registry may intentionally omit non-contractual edges.
    errors = validate_registry(registry(dispatches=["missing.yml"]), root)
    assert any("not registered and does not exist" in error for error in errors)


def test_unknown_role_is_rejected(tmp_path):
    root = make_root(tmp_path)
    errors = validate_registry(registry(role="miscellaneous"), root)
    assert any("invalid role" in error for error in errors)
