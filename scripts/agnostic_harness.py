#!/usr/bin/env python3
"""Run a trusted declarative harness manifest without shell evaluation or provider writes."""
from __future__ import annotations
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SCHEMA_ID = "org.fsa.agnostic-harness"
ALLOWED_EXECUTABLES = {"python3", "pytest"}
MAX_STEPS = 64
MAX_TIMEOUT = 300
MAX_OUTPUT = 65536

class HarnessError(ValueError):
    pass

def _confined_path(root: Path, value: str) -> Path:
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise HarnessError("workspace and manifest paths must be non-empty relative paths")
    lexical = root / value
    if lexical.is_symlink():
        raise HarnessError("symlink paths are not accepted")
    candidate = lexical.resolve()
    base = root.resolve()
    if candidate != base and base not in candidate.parents:
        raise HarnessError("path escapes the declared root")
    if candidate.is_symlink():
        raise HarnessError("symlink paths are not accepted")
    return candidate

def validate_manifest(document: object) -> dict:
    if not isinstance(document, dict) or document.get("schema_id") != SCHEMA_ID or document.get("schema_version") != "1.0.0":
        raise HarnessError("unsupported harness manifest")
    if not isinstance(document.get("harness_id"), str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", document["harness_id"]):
        raise HarnessError("invalid harness_id")
    component = document.get("component")
    if not isinstance(component, dict) or not isinstance(component.get("repository"), str) or not component["repository"]:
        raise HarnessError("component.repository is required")
    revision = component.get("revision")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise HarnessError("component.revision must be an immutable 40-character commit SHA")
    steps = document.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise HarnessError(f"steps must contain 1..{MAX_STEPS} entries")
    seen = set()
    normalized = []
    for step in steps:
        if not isinstance(step, dict):
            raise HarnessError("each step must be an object")
        step_id, argv = step.get("id"), step.get("argv")
        if not isinstance(step_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", step_id) or step_id in seen:
            raise HarnessError("step ids must be unique valid identifiers")
        seen.add(step_id)
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) and x and "\x00" not in x for x in argv):
            raise HarnessError(f"{step_id}: argv must be a non-empty string array")
        if Path(argv[0]).name not in ALLOWED_EXECUTABLES:
            raise HarnessError(f"{step_id}: executable is not allowlisted")
        timeout = step.get("timeout_seconds", 60)
        expected = step.get("expected_exit_code", 0)
        if type(timeout) is not int or not 1 <= timeout <= MAX_TIMEOUT:
            raise HarnessError(f"{step_id}: timeout_seconds must be 1..{MAX_TIMEOUT}")
        if type(expected) is not int or not 0 <= expected <= 255:
            raise HarnessError(f"{step_id}: expected_exit_code must be 0..255")
        normalized.append({"id": step_id, "argv": argv, "timeout_seconds": timeout, "expected_exit_code": expected})
    workspace = document.get("workspace", ".")
    if not isinstance(workspace, str) or not workspace or Path(workspace).is_absolute():
        raise HarnessError("workspace must be a relative path")
    return {"harness_id": document["harness_id"], "component": component, "workspace": workspace, "steps": normalized}

def run_harness(document: object, root: Path, execute: bool = False) -> dict:
    manifest = validate_manifest(document)
    workspace = _confined_path(root, manifest["workspace"])
    if not workspace.is_dir():
        raise HarnessError("workspace must be an existing directory")
    results = []
    for step in manifest["steps"]:
        result = {"id": step["id"], "argv": step["argv"], "status": "planned"}
        if execute:
            try:
                completed = subprocess.run(step["argv"], cwd=workspace, shell=False, check=False,
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                           timeout=step["timeout_seconds"], text=True, errors="replace")
                output = completed.stdout or ""
                result.update({"exit_code": completed.returncode,
                               "output": output[:MAX_OUTPUT],
                               "output_truncated": len(output) > MAX_OUTPUT,
                               "status": "passed" if completed.returncode == step["expected_exit_code"] else "failed"})
            except subprocess.TimeoutExpired as exc:
                raw = exc.stdout or b""
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8", errors="replace")
                result.update({"status": "timed_out", "output": raw[:MAX_OUTPUT], "output_truncated": len(raw) > MAX_OUTPUT})
        results.append(result)
        if execute and result["status"] != "passed":
            break
    return {"report_version": "1.0.0", "engine": "agnostic-harness", "mode": "execute" if execute else "plan",
            "harness_id": manifest["harness_id"], "component": manifest["component"],
            "results": results, "summary": {"steps": len(results),
            "passed": sum(x["status"] == "passed" for x in results),
            "failed": sum(x["status"] == "failed" for x in results),
            "timed_out": sum(x["status"] == "timed_out" for x in results)},
            "execution": {"provider_reads": False, "provider_writes": False,
                          "workflow_dispatch": False, "shell_evaluation": False}}

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--execute", action="store_true", help="execute trusted allowlisted argv steps; default is plan-only")
    args = parser.parse_args(argv)
    try:
        report = run_harness(json.loads(args.manifest.read_text(encoding="utf-8")), args.root, args.execute)
        print(json.dumps(report, sort_keys=True, indent=2))
        return 0 if not args.execute or report["summary"]["failed"] == 0 and report["summary"]["timed_out"] == 0 else 1
    except (OSError, json.JSONDecodeError, HarnessError) as exc:
        print(json.dumps({"reported": False, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
