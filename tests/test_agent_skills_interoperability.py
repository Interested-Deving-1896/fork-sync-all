"""Offline tests for deterministic Agent Skills interoperability projections."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts/agent_skills_interoperability.py"
SPEC = importlib.util.spec_from_file_location("agent_skills_interoperability", MODULE_PATH)
interop = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(interop)


def make_record(tmp_path: Path) -> dict:
    root = tmp_path / "sample-skill"
    root.mkdir()
    (root / "SKILL.md").write_text(
        "---\nname: sample-skill\ndescription: A test skill.\n---\nBody.\n",
        encoding="utf-8",
    )
    return {
        "ok": True,
        "format": "agent-skills",
        "path": str(root),
        "name": "sample-skill",
        "description": "A test skill.",
        "metadata": {"capabilities": ["repo.inspect"]},
        "files": [{"path": "SKILL.md", "bytes": (root / "SKILL.md").stat().st_size}],
    }


def make_profile(**updates) -> dict:
    profile = {
        "agent_id": "agent.test",
        "adapter": {"id": "adapter.test", "version": "1.0"},
        "supported_skill_formats": ["agent-skills"],
        "supported_schema_versions": ["agent-skills-v1"],
        "supported_operations": ["discover", "inspect", "validate", "plan"],
        "supported_capabilities": ["repo.inspect"],
        "lossiness": [],
        "observed_at": "2026-12-10T08:00:00Z",
        "evidence": [{"kind": "test", "id": "fixture"}],
    }
    profile.update(updates)
    return profile


def test_normalization_is_digest_pinned_and_repeatable(tmp_path: Path) -> None:
    record = make_record(tmp_path)
    first = interop.normalize_skill_record(record, source_id="workspace:test", observed_at="2026-12-10T08:01:00Z")
    second = interop.normalize_skill_record(record, source_id="workspace:test", observed_at="2026-12-10T08:01:00Z")

    assert first == second
    assert first["package"]["digest"].startswith("sha256:")
    assert first["capabilities"] == [{"capability_id": "repo.inspect", "relationship_state": "pending"}]


def test_digest_rejects_symlinked_package_root(tmp_path: Path) -> None:
    record = make_record(tmp_path)
    root = Path(record["path"])
    linked_root = tmp_path / "linked-skill"
    linked_root.symlink_to(root, target_is_directory=True)
    record["path"] = str(linked_root)

    with pytest.raises(interop.InteroperabilityError, match="package root must not be a symlink"):
        interop.package_digest(record)


def test_digest_rejects_inventory_path_escape(tmp_path: Path) -> None:
    record = make_record(tmp_path)
    record["files"] = [{"path": "../outside"}]

    with pytest.raises(interop.InteroperabilityError, match="escapes"):
        interop.package_digest(record)


def test_digest_rejects_symlinked_parent_directory(tmp_path: Path) -> None:
    record = make_record(tmp_path)
    root = Path(record["path"])
    (root / "real").mkdir()
    (root / "real" / "payload.txt").write_text("payload", encoding="utf-8")
    (root / "linked").symlink_to(root / "real", target_is_directory=True)
    record["files"] = [{"path": "linked/payload.txt"}]

    with pytest.raises(interop.InteroperabilityError, match="regular files"):
        interop.package_digest(record)


def test_digest_rejects_non_object_inventory_entries(tmp_path: Path) -> None:
    record = make_record(tmp_path)
    record["files"] = ["SKILL.md"]

    with pytest.raises(interop.InteroperabilityError, match="must be objects"):
        interop.package_digest(record)


def test_compatibility_accepts_explicit_supported_profile(tmp_path: Path) -> None:
    descriptor = interop.normalize_skill_record(
        make_record(tmp_path), source_id="workspace:test", observed_at="2026-12-10T08:01:00Z"
    )
    descriptor["capabilities"][0]["relationship_state"] = "resolved"
    report = interop.evaluate_compatibility(
        descriptor, make_profile(), evaluated_at="2026-12-10T08:02:00Z"
    )

    assert report["status"] == "compatible"


def test_compatibility_marks_undeclared_capability_unsupported(tmp_path: Path) -> None:
    descriptor = interop.normalize_skill_record(
        make_record(tmp_path), source_id="workspace:test", observed_at="2026-12-10T08:01:00Z"
    )
    descriptor["capabilities"][0]["relationship_state"] = "resolved"
    report = interop.evaluate_compatibility(
        descriptor, make_profile(supported_capabilities=[]), evaluated_at="2026-12-10T08:02:00Z"
    )

    assert report["status"] == "unsupported"
    assert report["unsupported_features"] == ["repo.inspect"]


def test_compatibility_preserves_unknown_and_stale_evidence(tmp_path: Path) -> None:
    descriptor = interop.normalize_skill_record(
        make_record(tmp_path), source_id="workspace:test", observed_at="2026-12-10T08:01:00Z"
    )
    report = interop.evaluate_compatibility(
        descriptor,
        make_profile(observed_at="2026-12-08T08:00:00Z"),
        evaluated_at="2026-12-10T08:02:00Z",
    )

    assert report["status"] == "unknown"
    assert any("stale" in reason for reason in report["reasons"])


def test_lossiness_is_reported_without_claiming_full_compatibility(tmp_path: Path) -> None:
    descriptor = interop.normalize_skill_record(
        make_record(tmp_path), source_id="workspace:test", observed_at="2026-12-10T08:01:00Z"
    )
    descriptor["capabilities"][0]["relationship_state"] = "resolved"
    report = interop.evaluate_compatibility(
        descriptor,
        make_profile(lossiness=["resource-metadata-not-preserved"]),
        evaluated_at="2026-12-10T08:02:00Z",
    )

    assert report["status"] == "compatible_with_warnings"
    assert report["lossy_transformations"] == ["resource-metadata-not-preserved"]


def test_plan_requires_resolved_capability_and_never_dispatches(tmp_path: Path) -> None:
    descriptor = interop.normalize_skill_record(
        make_record(tmp_path), source_id="workspace:test", observed_at="2026-12-10T08:01:00Z"
    )
    with pytest.raises(interop.InteroperabilityError, match="resolved"):
        interop.build_plan(
            descriptor, plan_id="plan-1", target={"kind": "repository", "id": "repo-1"},
            capability_id="repo.inspect", engine_id="engine.repo",
            workflow_binding_id="binding.repo.inspect", operation_id="op-1",
        )
    descriptor["capabilities"][0]["relationship_state"] = "resolved"
    plan = interop.build_plan(
        descriptor, plan_id="plan-1", target={"kind": "repository", "id": "repo-1"},
        capability_id="repo.inspect", engine_id="engine.repo",
        workflow_binding_id="binding.repo.inspect", operation_id="op-1",
    )

    assert plan["mode"] == "plan_only"
    assert plan["authorization"]["decision"] == "not_requested"
    assert plan["dispatch"]["state"] == "not_dispatched"
