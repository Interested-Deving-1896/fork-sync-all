from pathlib import Path
import runpy

MODULE = runpy.run_path("scripts/validate-full-pipeline-contract.py")
validate_registry = MODULE["validate_registry"]
ALLOWED_ROLES = MODULE["ALLOWED_ROLES"]


def make_root(tmp_path: Path, include_dispatch: bool = True) -> Path:
    workflow_dir = tmp_path / ".github" / "workflows"
    workflow_dir.mkdir(parents=True)
    source = "run: bash scripts/flush-stage-dispatch.sh child.yml 10\n" if include_dispatch else "name: Coordinator\n"
    (workflow_dir / "coordinator.yml").write_text(source)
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


def test_declared_dispatch_must_exist_in_runtime_source(tmp_path):
    root = make_root(tmp_path, include_dispatch=False)
    errors = validate_registry(registry(), root)
    assert any("registry dispatches not found in workflow source" in error for error in errors)


def test_unknown_role_is_rejected(tmp_path):
    root = make_root(tmp_path)
    errors = validate_registry(registry(role="miscellaneous"), root)
    assert any("invalid role" in error for error in errors)

def test_unregistered_runtime_dispatch_is_rejected(tmp_path):
    root = make_root(tmp_path)
    data = registry(dispatches=[])
    errors = validate_registry(data, root)
    assert any("runtime dispatches missing from registry" in error for error in errors)
