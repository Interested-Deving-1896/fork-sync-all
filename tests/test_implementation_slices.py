"""Offline contract tests for the FSA Implementation Slice Engine."""
import json
from conftest import run_validator


def valid_input():
    return {
        "schema_version": "1.0",
        "objective": {
            "id": "objective-kernel-stack",
            "statement": "Implement a safe kernel target integration.",
            "source_ref": "https://github.com/example/project/issues/1",
            "source_revision": "a" * 40,
            "constraints": ["plan-only", "no provider writes"]
        },
        "slices": [
            {
                "key": "contract",
                "title": "Define the versioned contract",
                "scope": ["Add the input schema", "Document required fields"],
                "non_goals": ["Do not dispatch workflows"],
                "owner": {"domain": "FSA", "repository": "fork-sync-all"},
                "depends_on": [],
                "outputs": ["schema file", "contract documentation"],
                "acceptance": ["Schema rejects missing required fields"],
                "tests": ["Schema fixture validation"],
                "evidence": ["Exact-head CI result"]
            },
            {
                "key": "consumer",
                "title": "Add a contract consumer",
                "scope": ["Validate a supplied contract"],
                "non_goals": ["Do not execute the requested operation"],
                "owner": {"domain": "FSA", "repository": "fork-sync-all"},
                "depends_on": ["contract"],
                "outputs": ["deterministic plan"],
                "acceptance": ["Invalid contracts fail closed"],
                "tests": ["Offline consumer tests"],
                "evidence": ["Test output and commit SHA"],
                "side_effect": "read_only"
            }
        ]
    }


def run_slice(tmp_path, data):
    path = tmp_path / "slice-input.json"
    path.write_text(json.dumps(data))
    return run_validator("implementation-slice.py", str(path))


def test_valid_plan_is_deterministic_and_non_executable(tmp_path):
    data = valid_input()
    code, output = run_slice(tmp_path, data)
    assert code == 0
    plan = json.loads(output)
    assert plan["mode"] == "plan_only"
    assert plan["execution_enabled"] is False
    assert plan["scheduler_enabled"] is False
    assert plan["dispatch_enabled"] is False
    assert plan["slice_count"] == 2
    assert [s["key"] for s in plan["slices"]] == ["consumer", "contract"]
    assert plan["slices"][0]["depends_on"] == ["contract"]
    code2, output2 = run_slice(tmp_path, data)
    assert code2 == 0
    assert json.loads(output2)["slice_set_digest"] == plan["slice_set_digest"]


def test_rejects_missing_acceptance_and_tests(tmp_path):
    data = valid_input()
    data["slices"][0]["acceptance"] = []
    data["slices"][0]["tests"] = []
    code, output = run_slice(tmp_path, data)
    assert code == 1
    assert "acceptance" in output
    assert "tests" in output


def test_rejects_unknown_dependency(tmp_path):
    data = valid_input()
    data["slices"][1]["depends_on"] = ["missing"]
    code, output = run_slice(tmp_path, data)
    assert code == 1
    assert "unknown slice" in output


def test_rejects_dependency_cycle(tmp_path):
    data = valid_input()
    data["slices"][0]["depends_on"] = ["consumer"]
    code, output = run_slice(tmp_path, data)
    assert code == 1
    assert "dependency cycle" in output


def test_rejects_duplicate_slice_keys(tmp_path):
    data = valid_input()
    data["slices"][1]["key"] = "contract"
    code, output = run_slice(tmp_path, data)
    assert code == 1
    assert "unique" in output


def test_rejects_missing_owner(tmp_path):
    data = valid_input()
    data["slices"][0]["owner"] = {"domain": "FSA"}
    code, output = run_slice(tmp_path, data)
    assert code == 1
    assert "owner requires" in output


def test_rejects_raw_credentials(tmp_path):
    data = valid_input()
    data["slices"][0]["token"] = "never-store"
    code, output = run_slice(tmp_path, data)
    assert code == 1
    assert "raw credentials are forbidden" in output


def test_rejects_invalid_source_revision(tmp_path):
    data = valid_input()
    data["objective"]["source_revision"] = "main"
    code, output = run_slice(tmp_path, data)
    assert code == 1
    assert "immutable" in output


def test_missing_input_fails_closed(tmp_path):
    code, output = run_validator("implementation-slice.py", str(tmp_path / "missing.json"))
    assert code == 2
    assert "cannot read input" in output
