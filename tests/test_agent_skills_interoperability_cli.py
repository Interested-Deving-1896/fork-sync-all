"""Integration tests for the read-only interoperability CLI and API projection."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import yaml


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/agent-skills-interoperability.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def fixture_workspace(tmp_path: Path) -> tuple[Path, Path]:
    workspace = tmp_path / "workspace"
    skills = workspace / ".agents/skills/example-skill"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text(
        "---\nname: example-skill\ndescription: Example skill for interoperability.\n---\n\n# Example\n",
        encoding="utf-8",
    )
    config = tmp_path / "agent-skills.yml"
    config.write_text(yaml.safe_dump({
        "schema_version": 1,
        "policy": {"allowed_roots": [".agents/skills"]},
        "providers": {
            "agents": {
                "format": "agent-skills",
                "discovery_paths": [".agents/skills"],
                "export_path": ".agents/skills",
            }
        },
    }), encoding="utf-8")
    return workspace, config


def test_cli_lists_digest_pinned_descriptors_without_execution(tmp_path: Path) -> None:
    workspace, config = fixture_workspace(tmp_path)
    result = run_cli(
        "--config", str(config),
        "--workspace-root", str(workspace),
        "list",
        "--observed-at", "2026-12-11T12:00:00Z",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["mode"] == "read_only"
    assert payload["count"] == 1
    descriptor = payload["items"][0]
    assert descriptor["skill_id"] == "example-skill"
    assert descriptor["package"]["digest"].startswith("sha256:")
    assert payload["execution"] == "none"
    assert payload["dispatch"] == "not_dispatched"


def test_cli_evaluates_explicit_agent_profile_and_preserves_unknown(tmp_path: Path) -> None:
    workspace, config = fixture_workspace(tmp_path)
    listed = run_cli(
        "--config", str(config),
        "--workspace-root", str(workspace),
        "list",
        "--observed-at", "2026-12-11T12:00:00Z",
    )
    descriptor_path = tmp_path / "descriptor.json"
    descriptor_path.write_text(json.dumps(json.loads(listed.stdout)["items"][0]), encoding="utf-8")
    profile_path = tmp_path / "profile.json"
    profile_path.write_text(json.dumps({
        "agent_id": "test-agent",
        "adapter": {"id": "test-adapter", "version": "1"},
        "supported_skill_formats": ["agent-skills"],
        "supported_schema_versions": ["agent-skills-v1"],
        "supported_operations": ["discover", "inspect", "validate", "plan"],
        "observed_at": "2026-12-11T12:00:00Z",
    }), encoding="utf-8")

    result = run_cli(
        "evaluate",
        "--descriptor", str(descriptor_path),
        "--profile", str(profile_path),
        "--evaluated-at", "2026-12-11T12:01:00Z",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)["report"]
    assert report["status"] == "unknown"
    assert any("supported-capabilities" in reason for reason in report["reasons"])


def test_interoperability_api_projection_is_toggle_gated_and_read_only() -> None:
    routes = yaml.safe_load((ROOT / "fsa-api/config/fsa-routes.yml").read_text(encoding="utf-8"))["routes"]
    route = next(item for item in routes if item["path"] == "/api/fsa/skills/interoperability")
    adapter = (ROOT / "fsa-api/core/adapters/skills/interoperability.sh").read_text(encoding="utf-8")

    assert route["method"] == "GET"
    assert route["toggle"] == "skills"
    assert route.get("auth", False) is False
    assert "agent-skills-interoperability.py" in adapter
    assert "list --provider" in adapter
    assert "dispatch" not in adapter.lower()
