#!/usr/bin/env python3
"""Provider-neutral local runner for registered FSA engines."""
from __future__ import annotations
import argparse, json, os, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import yaml

class RunnerError(ValueError):
    """Invalid registry, request, or execution contract."""

def load_yaml(path: Path) -> dict[str, Any]:
    try: value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc: raise RunnerError(f"cannot read registry {path}: {exc}") from exc
    if not isinstance(value, dict) or value.get("version") != 1: raise RunnerError("registry must be a version 1 YAML mapping")
    return value

def load_input(path: Path | None) -> dict[str, Any]:
    if path is None: return {}
    try: value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc: raise RunnerError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict): raise RunnerError("engine input must be a JSON object")
    return value

def resolve_engine(registry: dict[str, Any], engine_id: str) -> dict[str, Any]:
    engines = registry.get("engines")
    if not isinstance(engines, list): raise RunnerError("registry engines must be a list")
    matches = [e for e in engines if isinstance(e, dict) and e.get("id") == engine_id]
    if len(matches) != 1: raise RunnerError(f"engine {engine_id!r} must match exactly one registry entry")
    if matches[0].get("enabled") is not True: raise RunnerError(f"engine {engine_id!r} is not enabled")
    return matches[0]

def build_plan(registry: dict[str, Any], engine_id: str, payload: dict[str, Any], root: Path) -> dict[str, Any]:
    engine = resolve_engine(registry, engine_id); argv = engine.get("argv")
    if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
        raise RunnerError(f"engine {engine_id!r} must declare a non-empty argv string list")
    entrypoint = engine.get("entrypoint")
    if not isinstance(entrypoint, str) or not entrypoint: raise RunnerError("engine entrypoint is required")
    entry_path = (root / entrypoint).resolve()
    try: entry_path.relative_to(root.resolve())
    except ValueError as exc: raise RunnerError("engine entrypoint must remain inside the repository") from exc
    if not entry_path.is_file(): raise RunnerError(f"engine entrypoint does not exist: {entrypoint}")
    timeout = engine.get("timeout_seconds", 300)
    if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 3600:
        raise RunnerError("timeout_seconds must be an integer from 1 to 3600")
    rendered = [x.replace("{entrypoint}", str(entry_path)).replace("{engine_id}", engine_id).replace("{input_file}", "<runner-generated-json>") for x in argv]
    return {"version": 1, "engine_id": engine_id, "engine_name": str(engine.get("name", engine_id)),
            "mode": "plan", "entrypoint": entrypoint, "argv_template": rendered,
            "timeout_seconds": timeout, "input_keys": sorted(payload),
            "network_access": "not_granted_by_runner_contract", "provider_writes": "not_supported"}

def execute_plan(plan: dict[str, Any], engine: dict[str, Any], payload: dict[str, Any], root: Path) -> dict[str, Any]:
    if engine.get("execution_enabled") is not True: raise RunnerError("execution is disabled for this engine in the registry")
    if not engine.get("argv") or not any("{input_file}" in x for x in engine["argv"]):
        raise RunnerError("executable engines must accept the runner-generated JSON input file")
    with tempfile.TemporaryDirectory(prefix="fsa-engine-runner-") as temp_dir:
        input_file = Path(temp_dir) / "input.json"
        input_file.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
        argv = [x.replace("{entrypoint}", str((root / engine["entrypoint"]).resolve()))
                 .replace("{engine_id}", plan["engine_id"]).replace("{input_file}", str(input_file))
                for x in engine["argv"]]
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": os.environ.get("PYTHONPATH", "")}
        result = subprocess.run(argv, cwd=root, env=env, text=True, capture_output=True,
                                timeout=plan["timeout_seconds"], check=False, shell=False)
        return {**plan, "mode": "execute", "status": "succeeded" if result.returncode == 0 else "failed",
                "return_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr,
                "completed_at": datetime.now(timezone.utc).isoformat()}

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=Path("config/agnostic-engines-runner.yml"))
    parser.add_argument("--root", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="List registered engines without executing them")
    inspect = sub.add_parser("inspect", help="Show one registered engine")
    inspect.add_argument("--engine", required=True)
    for name in ("plan", "run"):
        cmd = sub.add_parser(name); cmd.add_argument("--engine", required=True)
        cmd.add_argument("--input", type=Path); cmd.add_argument("--output", type=Path)
        if name == "run": cmd.add_argument("--allow-execution", action="store_true")
    args = parser.parse_args(argv)
    try:
        registry = load_yaml(args.registry)
        if args.command in {"list", "inspect"}:
            engines = registry.get("engines")
            if not isinstance(engines, list) or not all(isinstance(e, dict) and isinstance(e.get("id"), str) for e in engines):
                raise RunnerError("registry engines must be a list of entries with string IDs")
            ids = [e["id"] for e in engines]
            if len(ids) != len(set(ids)):
                raise RunnerError("registry engine IDs must be unique")
            if args.command == "inspect":
                matches = [e for e in engines if e["id"] == args.engine]
                if not matches: raise RunnerError(f"unknown engine {args.engine!r}")
                result = {"version": 1, "engine": matches[0]}
            else:
                result = {"version": 1, "engines": sorted(engines, key=lambda e: e["id"])}
            sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
            return 0
        payload = load_input(args.input)
        engine = resolve_engine(registry, args.engine); plan = build_plan(registry, args.engine, payload, args.root)
        if args.command == "run":
            if not args.allow_execution: raise RunnerError("run requires explicit --allow-execution; use plan for read-only planning")
            result = execute_plan(plan, engine, payload, args.root)
        else: result = plan
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True); args.output.write_text(rendered, encoding="utf-8")
        else: sys.stdout.write(rendered)
        return 0 if result.get("status", "planned") in {"planned", "succeeded"} else 1
    except (RunnerError, subprocess.TimeoutExpired, OSError) as exc:
        print(f"[agnostic-engines-runner] error: {exc}", file=sys.stderr); return 2

if __name__ == "__main__": raise SystemExit(main())
