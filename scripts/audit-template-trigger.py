#!/usr/bin/env python3
"""Audit whether template-manifest source paths can trigger automatic propagation.

This is an offline contract check. It never dispatches workflows, queries providers,
or changes trigger filters. It reports uncovered literal source paths, unchecked
glob patterns, and profiles whose effective include set is unbounded.
"""
from __future__ import annotations

import argparse
import fnmatch
import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - exercised by CLI environment
    print("audit-template-trigger: PyYAML is required", file=sys.stderr)
    raise SystemExit(2)


def load_yaml(path: Path, label: str) -> dict[str, Any]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"{label}: cannot read valid YAML: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label}: root must be a mapping")
    return value


def workflow_push_paths(workflow: dict[str, Any]) -> list[str]:
    events = workflow.get("on", workflow.get(True, {})) or {}
    if not isinstance(events, dict):
        raise ValueError("workflow: 'on' must be a mapping")
    push = events.get("push", {}) or {}
    if not isinstance(push, dict):
        raise ValueError("workflow: 'on.push' must be a mapping")
    paths = push.get("paths", []) or []
    if not isinstance(paths, list) or any(not isinstance(p, str) or not p for p in paths):
        raise ValueError("workflow: 'on.push.paths' must be a list of non-empty strings")
    return paths


def source_path(entry: str) -> str:
    # Manifest entries may map source:destination. Only the source change can
    # activate the push path filter.
    return entry.split(":", 1)[0].strip()


def audit(manifest: dict[str, Any], trigger_paths: list[str]) -> dict[str, Any]:
    profiles = manifest.get("profiles")
    if not isinstance(profiles, dict):
        raise ValueError("manifest: 'profiles' must be a mapping")
    uncovered: list[dict[str, str]] = []
    unverified_globs: list[dict[str, str]] = []
    unbounded: list[str] = []
    malformed: list[str] = []

    for profile_name, profile in profiles.items():
        if not isinstance(profile, dict):
            malformed.append(str(profile_name))
            continue
        includes = profile.get("include", []) or []
        if not isinstance(includes, list):
            malformed.append(str(profile_name))
            continue
        if not includes:
            unbounded.append(str(profile_name))
            continue
        for raw in includes:
            if not isinstance(raw, str) or not raw.strip():
                malformed.append(str(profile_name))
                continue
            path = source_path(raw)
            # Do not silently treat glob-to-glob containment as proven. Record
            # every glob for explicit manual/fixture-backed analysis.
            if any(char in path for char in "*?["):
                unverified_globs.append({"profile": str(profile_name), "pattern": path})
                continue
            if not any(fnmatch.fnmatchcase(path, pattern) for pattern in trigger_paths):
                uncovered.append({"profile": str(profile_name), "path": path})

    return {
        "trigger_paths": trigger_paths,
        "uncovered": uncovered,
        "unverified_globs": unverified_globs,
        "unbounded_profiles": sorted(set(unbounded)),
        "malformed_profiles": sorted(set(malformed)),
        "automatic_propagation_safe_to_expand": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", type=Path, default=Path(".github/workflows/sync-template.yml"))
    parser.add_argument("--manifest", type=Path, default=Path("config/template-manifest.yml"))
    args = parser.parse_args()
    try:
        workflow = load_yaml(args.workflow, "workflow")
        manifest = load_yaml(args.manifest, "manifest")
        result = audit(manifest, workflow_push_paths(workflow))
    except ValueError as exc:
        print(f"audit-template-trigger: ERROR: {exc}", file=sys.stderr)
        return 2

    print("audit-template-trigger: offline report (no provider access or mutations)")
    print(f"push trigger path filters: {len(result['trigger_paths'])}")
    print(f"uncovered literal manifest paths: {len(result['uncovered'])}")
    for item in result["uncovered"]:
        print(f"  UNTRIGGERED [{item['profile']}] {item['path']}")
    for item in result["unverified_globs"]:
        print(f"  UNVERIFIED GLOB [{item['profile']}] {item['pattern']}")
    for profile in result["unbounded_profiles"]:
        print(f"  UNBOUNDED [{profile}] profile has no finite include list")
    for profile in result["malformed_profiles"]:
        print(f"  INVALID [{profile}] profile include data is malformed")
    print("automatic trigger expansion: NOT authorized by this audit")
    return 1 if result["malformed_profiles"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
