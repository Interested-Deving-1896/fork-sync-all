import importlib.util
import json
import subprocess
from pathlib import Path
import pytest
import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/agnostic-engines-runner.py"

def load_module():
    spec = importlib.util.spec_from_file_location("agnostic_engines_runner", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module

def fixture_registry(tmp_path, execution_enabled=False):
    (tmp_path / "engine.py").write_text(
        "import argparse, json\np=argparse.ArgumentParser()\np.add_argument('--input')\na=p.parse_args()\nprint(json.dumps(json.load(open(a.input))))\n",
        encoding="utf-8")
    registry = {"version": 1, "engines": [{
        "id": "sample", "name": "Sample engine", "enabled": True,
        "execution_enabled": execution_enabled, "entrypoint": "engine.py",
        "argv": ["python3", "{entrypoint}", "--input", "{input_file}"], "timeout_seconds": 10}]}
    path = tmp_path / "registry.yml"
    path.write_text(yaml.safe_dump(registry), encoding="utf-8")
    return path, registry

def test_plan_is_non_executing_and_reports_contract(tmp_path):
    runner = load_module(); _, registry = fixture_registry(tmp_path)
    plan = runner.build_plan(registry, "sample", {"hello": "world"}, tmp_path)
    assert plan["mode"] == "plan" and plan["engine_id"] == "sample"
    assert plan["input_keys"] == ["hello"] and plan["provider_writes"] == "not_supported"

def test_disabled_engine_is_rejected(tmp_path):
    runner = load_module(); _, registry = fixture_registry(tmp_path)
    registry["engines"][0]["enabled"] = False
    with pytest.raises(runner.RunnerError, match="not enabled"):
        runner.build_plan(registry, "sample", {}, tmp_path)

def test_unknown_and_duplicate_ids_are_rejected(tmp_path):
    runner = load_module(); _, registry = fixture_registry(tmp_path)
    with pytest.raises(runner.RunnerError, match="exactly one"): runner.resolve_engine(registry, "missing")
    registry["engines"].append(dict(registry["engines"][0]))
    with pytest.raises(runner.RunnerError, match="exactly one"): runner.resolve_engine(registry, "sample")

def test_entrypoint_must_exist_and_stay_inside_repository(tmp_path):
    runner = load_module(); _, registry = fixture_registry(tmp_path)
    registry["engines"][0]["entrypoint"] = "../outside.py"
    with pytest.raises(runner.RunnerError, match="inside the repository"):
        runner.build_plan(registry, "sample", {}, tmp_path)
    registry["engines"][0]["entrypoint"] = "missing.py"
    with pytest.raises(runner.RunnerError, match="does not exist"):
        runner.build_plan(registry, "sample", {}, tmp_path)

def test_input_must_be_json_object(tmp_path):
    runner = load_module(); path = tmp_path / "input.json"; path.write_text("[]", encoding="utf-8")
    with pytest.raises(runner.RunnerError, match="JSON object"): runner.load_input(path)

def test_execution_requires_registry_opt_in(tmp_path):
    runner = load_module(); _, registry = fixture_registry(tmp_path)
    engine = runner.resolve_engine(registry, "sample")
    plan = runner.build_plan(registry, "sample", {"value": 7}, tmp_path)
    with pytest.raises(runner.RunnerError, match="execution is disabled"):
        runner.execute_plan(plan, engine, {"value": 7}, tmp_path)

def test_local_execution_returns_structured_result(tmp_path):
    runner = load_module(); _, registry = fixture_registry(tmp_path, execution_enabled=True)
    engine = runner.resolve_engine(registry, "sample"); payload = {"value": 7}
    plan = runner.build_plan(registry, "sample", payload, tmp_path)
    result = runner.execute_plan(plan, engine, payload, tmp_path)
    assert result["status"] == "succeeded" and json.loads(result["stdout"]) == payload
    assert result["return_code"] == 0

def test_timeout_is_bounded(tmp_path):
    runner = load_module(); _, registry = fixture_registry(tmp_path, execution_enabled=True)
    registry["engines"][0]["argv"] = ["python3", "-c", "import time; time.sleep(2)", "{input_file}"]
    registry["engines"][0]["timeout_seconds"] = 1; engine = registry["engines"][0]
    plan = runner.build_plan(registry, "sample", {}, tmp_path)
    with pytest.raises(subprocess.TimeoutExpired): runner.execute_plan(plan, engine, {}, tmp_path)

def test_invalid_timeout_is_rejected(tmp_path):
    runner = load_module(); _, registry = fixture_registry(tmp_path)
    registry["engines"][0]["timeout_seconds"] = 0
    with pytest.raises(runner.RunnerError, match="timeout_seconds"):
        runner.build_plan(registry, "sample", {}, tmp_path)

def test_registry_discovery_includes_disabled_engines(tmp_path, capsys):
    runner = load_module(); path, registry = fixture_registry(tmp_path)
    registry["engines"][0]["enabled"] = False
    path.write_text(yaml.safe_dump(registry), encoding="utf-8")
    assert runner.main(["--registry", str(path), "list"]) == 0
    assert json.loads(capsys.readouterr().out)["engines"][0]["enabled"] is False
    assert runner.main(["--registry", str(path), "inspect", "--engine", "sample"]) == 0
    assert json.loads(capsys.readouterr().out)["engine"]["id"] == "sample"
    assert runner.main(["--registry", str(path), "inspect", "--engine", "missing"]) == 2

def test_discovery_rejects_duplicate_ids(tmp_path):
    runner = load_module(); path, registry = fixture_registry(tmp_path)
    registry["engines"].append(dict(registry["engines"][0]))
    path.write_text(yaml.safe_dump(registry), encoding="utf-8")
    assert runner.main(["--registry", str(path), "list"]) == 2
