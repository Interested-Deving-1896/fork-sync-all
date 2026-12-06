#!/usr/bin/env python3
"""Create a read-only, non-executable automation portability assessment."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import yaml

PROVIDERS = {"github_actions", "gitlab_ci"}
ASSET_KINDS = {
    "action_implementation", "reusable_workflow", "workflow_template", "pipeline",
}


class PlanError(RuntimeError):
    pass


def safe_source(root: Path, source: Path) -> tuple[Path, str]:
    resolved_root = root.resolve()
    candidate = (resolved_root / source) if not source.is_absolute() else source
    try:
        relative_candidate = candidate.absolute().relative_to(resolved_root)
    except ValueError as exc:
        raise PlanError("source file must be inside the selected repository root") from exc
    current = resolved_root
    for part in relative_candidate.parts:
        current = current / part
        if current.is_symlink():
            raise PlanError("source path must not traverse symlinks")
    resolved_source = candidate.resolve()
    if resolved_source == resolved_root or resolved_root not in resolved_source.parents:
        raise PlanError("source file must resolve inside the selected repository root")
    if not resolved_source.is_file():
        raise PlanError("source file must be a regular file")
    return resolved_source, resolved_source.relative_to(resolved_root).as_posix()


def walk_features(value: Any, features: set[str]) -> None:
    if isinstance(value, dict):
        for raw_key, child in value.items():
            key = "on" if raw_key is True else str(raw_key).lower()
            if key in {"on", "workflow", "rules", "only", "except"}:
                features.add("triggers")
            if key == "permissions":
                features.add("permissions")
            if key == "concurrency":
                features.add("concurrency")
            if key == "environment":
                features.add("environment_protection")
            if key in {"matrix", "parallel"}:
                features.add("matrix_or_parallelism")
            if key in {"cache", "caches"}:
                features.add("cache")
            if key in {"artifacts", "upload-artifact", "download-artifact"}:
                features.add("artifacts")
            if key in {"runs-on", "tags", "image", "services"}:
                features.add("runner_or_executor_selection")
            if key in {"deployment", "deploy"}:
                features.add("deployment_semantics")
            if key in {"secrets"}:
                features.add("secret_references")
            if key in {"vars", "variables"}:
                features.add("configuration_variables")
            if key in {"workflow_call", "inputs", "outputs"}:
                features.add("reusable_contract")
            walk_features(child, features)
    elif isinstance(value, list):
        for child in value:
            walk_features(child, features)
    elif isinstance(value, str):
        text = value.lower()
        if "secrets." in text or "ci_job_token" in text:
            features.add("secret_references")
        if "vars." in text or "$ci_" in text:
            features.add("configuration_variables")
        if "upload-artifact" in text or "download-artifact" in text:
            features.add("artifacts")
        if "cache" in text:
            features.add("cache")


def assess(root: Path, source: Path, source_provider: str,
           target_provider: str, asset_kind: str) -> dict:
    if source_provider not in PROVIDERS or target_provider not in PROVIDERS:
        raise PlanError("source and target providers must be supported provider identifiers")
    if asset_kind not in ASSET_KINDS:
        raise PlanError("unsupported automation asset kind")

    resolved, relative_path = safe_source(root, source)
    raw = resolved.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        document = yaml.safe_load(raw.decode("utf-8"))
    except (UnicodeError, yaml.YAMLError) as exc:
        return blocked_plan(source_provider, target_provider, asset_kind,
                            relative_path, digest, "source_yaml_invalid")

    if not isinstance(document, (dict, list)):
        return blocked_plan(source_provider, target_provider, asset_kind,
                            relative_path, digest, "source_yaml_not_a_mapping_or_list")

    if source_provider == "gitlab_ci" and asset_kind != "pipeline":
        raise PlanError("GitLab CI source assets must be classified as pipeline")
    if source_provider == "github_actions" and asset_kind == "pipeline":
        # GitHub workflows are provider-native pipelines, but keep their native
        # classification explicit in the portability plan.
        pass

    features: set[str] = set()
    walk_features(document, features)
    features_list = sorted(features)
    plan_material = "\0".join((source_provider, target_provider, asset_kind,
                                relative_path, digest))
    plan_id = "fsa-portability:" + hashlib.sha256(plan_material.encode()).hexdigest()[:24]

    if source_provider == target_provider:
        status = "lossless"
        reasons: list[str] = []
        conversion = "byte-preserving-native-export"
    elif asset_kind in {"action_implementation", "reusable_workflow", "workflow_template"}:
        status = "unsupported"
        reasons = ["asset_kind_has_no_native_equivalent_in_target_provider"]
        conversion = "not-performed"
    else:
        status = "blocked"
        reasons = ["cross_provider_semantic_equivalence_not_proven"]
        reasons.extend(f"requires_explicit_mapping:{feature}" for feature in features_list)
        conversion = "not-performed"

    return {
        "schema_version": "1.0",
        "plan_id": plan_id,
        "source": {
            "provider": source_provider,
            "asset_kind": asset_kind,
            "path": relative_path,
            "sha256": digest,
        },
        "target": {"provider": target_provider},
        "compatibility": {
            "status": status,
            "detected_features": features_list,
            "reasons": reasons,
        },
        "conversion": conversion,
        "dry_run": True,
        "writes_performed": False,
        "automation_executed": False,
        "secret_values_collected": False,
        "requires_authorization": True,
    }


def blocked_plan(source_provider: str, target_provider: str, asset_kind: str,
                 path: str, digest: str, reason: str) -> dict:
    plan_material = "\0".join((source_provider, target_provider, asset_kind, path, digest))
    return {
        "schema_version": "1.0",
        "plan_id": "fsa-portability:" + hashlib.sha256(plan_material.encode()).hexdigest()[:24],
        "source": {"provider": source_provider, "asset_kind": asset_kind,
                   "path": path, "sha256": digest},
        "target": {"provider": target_provider},
        "compatibility": {"status": "blocked", "detected_features": [], "reasons": [reason]},
        "conversion": "not-performed",
        "dry_run": True,
        "writes_performed": False,
        "automation_executed": False,
        "secret_values_collected": False,
        "requires_authorization": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--source-file", type=Path, required=True)
    parser.add_argument("--source-provider", choices=sorted(PROVIDERS), required=True)
    parser.add_argument("--target-provider", choices=sorted(PROVIDERS), required=True)
    parser.add_argument("--asset-kind", choices=sorted(ASSET_KINDS), required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        plan = assess(args.root, args.source_file, args.source_provider,
                      args.target_provider, args.asset_kind)
    except (PlanError, OSError) as exc:
        print(f"portability assessment failed: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(plan, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if plan["compatibility"]["status"] == "lossless" else 1


if __name__ == "__main__":
    raise SystemExit(main())
