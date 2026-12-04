""""Tests for the non-executing architecture/hardware PR/MR planner."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PLANNER = ROOT / "scripts" / "arch-hw-prmr-plan.py"


def manifest():
    return {
        "schema_version": "1.0",
        "project": {"id": "sample/project"},
        "source": {
            "repository": "owner/repository",
            "head_sha": "a" * 40,
            "pull_request": 12,
        },
        "targets": [
            {
                "id": "linux-arm64",
                "architecture": "arm64",
                "os": "linux",
                "abi": "gnu",
                "build": {"target": "aarch64-unknown-linux-gnu", "strategy": "cross"},
                "runtime": {"required": True, "strategy": "emulated"},
                "required": True,
                "hardware": {"cpu_features": [], "gpu": [], "npu": [], "devices": []},
            },
            {
                "id": "linux-amd64",
                "architecture": "amd64",
                "os": "linux",
                "abi": "gnu",
                "build": {"target": "x86_64-unknown-linux-gnu", "strategy": "native"},
                "runtime": {"required": True, "strategy": "native"},
                "required": True,
            },
        ],
    }


def run_plan(tmp_path, data, *extra):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(PLANNER), str(path), *extra],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_plan_is_deterministic_and_does_not_execute(tmp_path):
    first = run_plan(tmp_path, manifest())
    second = run_plan(tmp_path, manifest())
    assert first.returncode == 0
    assert first.stdout == second.stdout
    plan = json.loads(first.stdout)
    assert plan["execution_enabled"] is False
    assert plan["mode"] == "plan"
    assert plan["summary"]["unresolved_count"] == 2
    assert all(item["execution_performed"] is False for item in plan["targets"])


def test_architecture_aliases_normalize_but_original_is_preserved(tmp_path):
    result = run_plan(tmp_path, manifest())
    plan = json.loads(result.stdout)
    by_id = {item["id"]: item for item in plan["targets"]}
    assert by_id["linux-arm64"]["architecture"] == "aarch64"
    assert by_id["linux-arm64"]["declared_architecture"] == "arm64"
    assert by_id["linux-amd64"]["architecture"] == "x86_64"


def test_unknown_architecture_is_visible_as_unsupported(tmp_path):
    data = manifest()
    data["targets"][0]["architecture"] = "future-isa"
    result = run_plan(tmp_path, data)
    assert result.returncode == 0
    target = next(item for item in json.loads(result.stdout)["targets"] if item["id"] == "linux-arm64")
    assert target["status"] == "unsupported"
    assert target["reason"]


def test_capability_snapshot_only_plans_attested_matching_target(tmp_path):
    caps = {
        "targets": [
            {
                "runner_id": "hosted-x64",
                "architecture": "x86_64",
                "os": "linux",
                "abi": "gnu",
                "build_modes": ["native"],
                "runtime_modes": ["native"],
                "hardware": [],
            }
        ]
    }
    cap_path = tmp_path / "capabilities.json"
    cap_path.write_text(json.dumps(caps), encoding="utf-8")
    result = run_plan(tmp_path, manifest(), "--capabilities", str(cap_path))
    assert result.returncode == 0
    plan = json.loads(result.stdout)
    by_id = {item["id"]: item for item in plan["targets"]}
    assert by_id["linux-amd64"]["status"] == "unverified"
    assert by_id["linux-amd64"]["runner_id"] is None
    assert "untrusted" in by_id["linux-amd64"]["reason"]
    assert by_id["linux-arm64"]["status"] == "unavailable"


def test_device_lab_is_never_executed_by_planner(tmp_path):
    data = manifest()
    data["targets"][0]["runtime"]["strategy"] = "device_lab"
    result = run_plan(tmp_path, data)
    target = next(item for item in json.loads(result.stdout)["targets"] if item["id"] == "linux-arm64")
    assert target["status"] == "unavailable"
    assert "separate authorization" in target["reason"]
    assert target["execution_performed"] is False


def test_invalid_source_sha_fails_closed(tmp_path):
    data = manifest()
    data["source"]["head_sha"] = "main"
    result = run_plan(tmp_path, data)
    assert result.returncode == 1
    assert "$.source.head_sha: string does not match required pattern" in result.stderr


def test_duplicate_target_ids_fail_closed(tmp_path):
    data = manifest()
    data["targets"][1]["id"] = data["targets"][0]["id"]
    result = run_plan(tmp_path, data)
    assert result.returncode == 1
    assert "duplicate target id" in result.stderr



def test_manifest_rejects_unknown_root_property(tmp_path):
    data = manifest()
    data["unexpected"] = True
    result = run_plan(tmp_path, data)
    assert result.returncode == 1
    assert "$.unexpected: additional property is not allowed" in result.stderr


def test_manifest_rejects_unknown_nested_property(tmp_path):
    data = manifest()
    data["targets"][0]["build"]["shell_command"] = "unsafe"
    result = run_plan(tmp_path, data)
    assert result.returncode == 1
    assert "$.targets[0].build.shell_command: additional property is not allowed" in result.stderr


def test_manifest_enforces_schema_enum_and_type_constraints(tmp_path):
    data = manifest()
    data["targets"][0]["endianness"] = "middle"
    data["targets"][1]["runtime"]["required"] = "yes"
    result = run_plan(tmp_path, data)
    assert result.returncode == 1
    assert "$.targets[0].endianness: must be one of" in result.stderr
    assert "$.targets[1].runtime.required: expected type boolean" in result.stderr


def test_manifest_enforces_string_length_constraints(tmp_path):
    data = manifest()
    data["project"]["id"] = "x" * 257
    result = run_plan(tmp_path, data)
    assert result.returncode == 1
    assert "$.project.id: string exceeds maxLength" in result.stderr
