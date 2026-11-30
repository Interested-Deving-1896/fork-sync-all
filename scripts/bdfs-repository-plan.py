#!/usr/bin/env python3
"""Read-only FSA planner for BDFS repository packaging.

Consumes a caller-supplied, already-resolved source inventory. It never fetches
repositories, executes recipes, invokes package managers, writes artifacts, or
changes BDFS environments. BDFS remains the authority for recipe/schema
validation and package build/install semantics.
"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import PurePosixPath
from typing import Any

COMMIT_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
# Keep APK ecosystems distinct: generic "apk" is ambiguous between Alpine and Android.
FORMATS = {"alpine-apk", "android-apk", "exe", "msi", "dmg", "pkg", "deb", "rpm", "appimage", "oci", "dwarfs", "tar", "tar.zst"}
# Unknown is a state, never a supported architecture.
ARCHES = {"x86_64", "aarch64", "riscv64", "i386", "armv7", "universal"}
MARKERS = {
    "application": {"package.json", "CMakeLists.txt", "meson.build"},
    # Generic manifests such as pyproject.toml, Cargo.toml and go.mod do not
    # distinguish an application from a library; require explicit_kind.
    "integration": {"action.yml", "action.yaml", "plugin.yml", "plugin.yaml"},
    "environment": {"environment.yml", "devcontainer.json", "Dockerfile", "Containerfile"},
    "tool": {"Makefile", "justfile"},
}

class PlanError(ValueError):
    pass

def _safe_path(value: Any) -> str:
    if not isinstance(value, str) or not value or "\\x00" in value:
        raise PlanError("inventory paths must be non-empty strings")
    normalized = value.replace("\\\\", "/")
    path = PurePosixPath(normalized)
    if path.is_absolute() or re.match(r"^[A-Za-z]:", normalized) or any(p in {".", ".."} for p in path.parts):
        raise PlanError(f"unsafe repository-relative path: {value!r}")
    return str(path)

def _source(source: Any) -> dict[str, str]:
    if not isinstance(source, dict):
        raise PlanError("source must be an object")
    if any(not isinstance(source.get(k), str) or not source[k].strip() for k in ("url", "ref", "commit")):
        raise PlanError("source.url, source.ref and source.commit are required")
    commit = source["commit"].lower()
    if not COMMIT_RE.fullmatch(commit):
        raise PlanError("source.commit must be a full 40- or 64-character lowercase hexadecimal object ID")
    return {"url": source["url"].strip(), "ref": source["ref"].strip(), "commit": commit}

def classify(paths: list[str], explicit_kind: str | None = None) -> tuple[str, str]:
    allowed = {"source", "application", "library", "integration", "tool", "environment", "monorepo", "unknown"}
    if explicit_kind:
        if explicit_kind not in allowed or explicit_kind == "unknown":
            raise PlanError("explicit_kind must be source, application, library, integration, tool, environment or monorepo")
        return explicit_kind, "explicit caller classification"
    names = {PurePosixPath(p).name for p in paths}
    if any(p.startswith("packages/") or "/packages/" in f"/{p}/" for p in paths):
        return "monorepo", "repository contains a packages/ component namespace"
    matches = [kind for kind, markers in MARKERS.items() if names.intersection(markers)]
    if len(matches) == 1:
        return matches[0], "single unambiguous build/layout marker family"
    if len(matches) > 1:
        return "unknown", "conflicting repository layout markers; explicit recipe/profile required"
    return "unknown", "no recognized repository layout markers; explicit recipe/profile required"

def build_plan(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise PlanError("input document must be a JSON object")
    source = _source(data.get("source"))
    inventory = data.get("inventory", {})
    if not isinstance(inventory, dict) or not isinstance(inventory.get("paths", []), list):
        raise PlanError("inventory.paths must be an array")
    paths = sorted({_safe_path(p) for p in inventory.get("paths", [])})
    kind, reason = classify(paths, data.get("explicit_kind"))
    recipe = data.get("recipe")
    recipe_present = isinstance(recipe, dict) and bool(recipe.get("path")) and bool(recipe.get("sha256"))
    recipe_path = None
    if recipe_present:
        recipe_path = _safe_path(recipe["path"])
        digest = recipe["sha256"]
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise PlanError("recipe.sha256 must be a 64-character lowercase SHA-256 digest")
        if recipe_path not in paths:
            raise PlanError("recipe.path must exist in the supplied source inventory")
    targets = data.get("targets", [])
    if not isinstance(targets, list):
        raise PlanError("targets must be an array")
    planned_targets = []
    for index, target in enumerate(targets):
        if not isinstance(target, dict):
            raise PlanError(f"targets[{index}] must be an object")
        if any(not isinstance(target.get(k), str) or not target[k].strip() for k in ("os", "architecture", "abi")):
            raise PlanError(f"targets[{index}] requires os, architecture and abi")
        arch = target["architecture"]
        if arch not in ARCHES:
            planned_targets.append({"os": target["os"], "architecture": arch, "abi": target["abi"], "status": "unsupported_architecture"})
            continue
        formats = target.get("formats", [])
        if not isinstance(formats, list) or any(not isinstance(x, str) for x in formats):
            raise PlanError(f"targets[{index}].formats must be an array of strings")
        if not formats:
            planned_targets.append({
                "os": target["os"], "distribution": target.get("distribution"), "release": target.get("release"),
                "architecture": arch, "abi": target["abi"], "formats": [], "unsupported_formats": [],
                "status": "missing_output_formats",
            })
            continue
        unsupported = sorted(set(formats) - FORMATS)
        planned_targets.append({
            "os": target["os"], "distribution": target.get("distribution"), "release": target.get("release"),
            "architecture": arch, "abi": target["abi"], "formats": sorted(set(formats) & FORMATS),
            "unsupported_formats": unsupported, "status": "unsupported_format" if unsupported else "plan_only",
        })
    if not paths:
        decision = "blocked_missing_inventory"
    elif kind == "unknown":
        decision = "requires_explicit_classification"
    elif not recipe_present:
        decision = "requires_bdfs_recipe"
    elif not targets:
        decision = "requires_target_matrix"
    elif any(t["status"] in {"unsupported_architecture", "unsupported_format", "missing_output_formats"} for t in planned_targets):
        decision = "blocked_unsupported_target"
    else:
        decision = "plan_ready"
    return {
        "schema_version": "1.0.0", "engine": "fsa.bdfs_repository_plan", "decision": decision,
        "execution_enabled": False, "mutation_enabled": False, "source": source,
        "classification": {"kind": kind, "reason": reason},
        "inventory": {"path_count": len(paths), "paths": paths},
        "recipe": {"status": "declared_unvalidated" if recipe_present else "missing", "path": recipe_path},
        "targets": planned_targets,
        "boundaries": {
            "source_resolution": "caller_supplied_immutable_commit", "recipe_validation": "BDFS_owned_contract_required",
            "build_execution": "not_performed", "artifact_storage": "not_performed",
            "environment_registration": "not_performed", "publication_signing_installation": "not_performed",
        },
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON file containing resolved source inventory and target matrix")
    parser.add_argument("--output", help="Optional output JSON path; defaults to stdout")
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as stream:
            plan = build_plan(json.load(stream))
        rendered = json.dumps(plan, indent=2, sort_keys=True) + "\\n"
        if args.output:
            with open(args.output, "x", encoding="utf-8") as stream:
                stream.write(rendered)
        else:
            sys.stdout.write(rendered)
        return 0
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
