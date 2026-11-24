#!/usr/bin/env python3
"""Build a read-only, ownership-aware inventory from README registry sources.

This tool never writes to repositories. Registry membership is provenance, not
permission: only an explicit managed template-consumer entry can be considered
a template write candidate, and protected/delegated/disabled entries remain
non-writable. Conflicts and unknowns fail closed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_consumers(path: Path) -> list[dict[str, Any]]:
    try:
        import yaml  # type: ignore
    except ImportError as exc:
        raise RuntimeError("PyYAML is required to parse config/template-consumers.yml") from exc
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    consumers = data.get("consumers", [])
    if not isinstance(consumers, list):
        raise ValueError("template-consumers.yml: consumers must be a list")
    return consumers


def slug(value: str) -> str:
    return value.strip().casefold()


def normalize_repo(value: str, default_owner: str = "Interested-Deving-1896") -> str | None:
    value = value.strip().strip("/")
    if not value:
        return None
    if "://" in value:
        parsed = urlparse(value)
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) < 2:
            return None
        owner, repo = parts[-2], parts[-1]
        if repo.endswith(".git"):
            repo = repo[:-4]
        return f"{owner}/{repo}"
    if "/" in value:
        owner, repo = value.split("/", 1)
        return f"{owner}/{repo}"
    return f"{default_owner}/{value}"


def build_inventory(consumers: list[dict[str, Any]], imports: list[dict[str, Any]],
                    manifest: dict[str, Any], subsystem: dict[str, Any]) -> dict[str, Any]:
    rows: dict[str, dict[str, Any]] = {}

    def get(repo: str) -> dict[str, Any]:
        key = slug(repo)
        if key not in rows:
            rows[key] = {
                "repository": repo,
                "registries": [],
                "template": None,
                "import": None,
                "mirror_readme_policy": None,
                "profile_role": None,
                "write_authority": "none",
                "classification": "unresolved",
                "findings": [],
            }
        return rows[key]

    for entry in consumers:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        repo = normalize_repo(entry["name"])
        if not repo:
            continue
        row = get(repo)
        row["registries"].append("template-consumers.yml")
        if row["template"] is not None:
            row["findings"].append("duplicate template-consumer declaration")
        row["template"] = {
            "tier": entry.get("tier", "managed"),
            "profile": entry.get("profile", "full"),
            "disabled": bool(entry.get("disabled", False)),
            "skip_osp_setup": bool(entry.get("skip_osp_setup", False)),
        }

    for entry in imports:
        if not isinstance(entry, dict):
            continue
        target = entry.get("target_name")
        if not isinstance(target, str):
            continue
        repo = normalize_repo(target)
        if not repo:
            continue
        row = get(repo)
        row["registries"].append("registered-imports.json")
        if row["import"] is not None:
            row["findings"].append("duplicate registered-import target")
        row["import"] = {
            "platform": entry.get("platform"),
            "source_url": entry.get("source_url"),
            "added": entry.get("added"),
        }

    source = manifest.get("source", {}).get("namespace", "Interested-Deving-1896")
    for project in manifest.get("projects", []):
        if not isinstance(project, dict) or not isinstance(project.get("name"), str):
            continue
        repo = f"{source}/{project['name']}"
        row = get(repo)
        row["registries"].append("live-chain-manifest.json")
        row["mirror_readme_policy"] = project.get("readme_policy")
        if project.get("readme_policy") == "exception":
            row["findings"].append("mirror README exception: " + str(project.get("reason", "reason missing")))

    for key, project in subsystem.get("projects", {}).items():
        if not isinstance(project, dict):
            continue
        repo = normalize_repo(f"{project.get('namespace', '')}/{project.get('project', '')}")
        if not repo:
            continue
        row = get(repo)
        row["registries"].append("readme-subsystem.json")
        row["profile_role"] = project.get("role")
        row["profile_branch"] = project.get("branch")
        row["profile_surface"] = project.get("profile_surface", {}).get("path")

    for row in rows.values():
        row["registries"] = sorted(set(row["registries"]))
        template = row["template"]
        if template:
            tier = template["tier"]
            if tier == "protected":
                row["classification"] = "protected-mirror-or-source"
            elif tier == "delegated":
                row["classification"] = "delegated-consumer"
            elif template["disabled"]:
                row["classification"] = "disabled-consumer"
            elif tier == "managed":
                row["classification"] = "managed-template-consumer"
                # sync-template.sh globally excludes README.md.
                row["write_authority"] = "non-readme-template-files-only"
            else:
                row["classification"] = "unresolved"
                row["findings"].append(f"unknown template tier: {tier}")
        elif row["profile_role"] == "generated-consumer":
            row["classification"] = "generated-profile-consumer"
        elif row["profile_role"] == "content-source":
            row["classification"] = "canonical-profile-content-source"
        elif row["import"]:
            row["classification"] = "external-or-registered-import"
            row["findings"].append("import registration is provenance only; it grants no README write permission")
        elif row["mirror_readme_policy"] == "managed":
            row["classification"] = "mirror-audit-only"
            row["findings"].append("managed mirror policy is an audit scope, not write authorization")
        elif row["mirror_readme_policy"] == "exception":
            row["classification"] = "mirror-readme-exception"
        else:
            row["classification"] = "unresolved"
            row["findings"].append("no explicit README ownership or write policy found")

        if row["template"] and any("duplicate template-consumer" in finding for finding in row["findings"]):
            row["classification"] = "unresolved"
            row["write_authority"] = "none"
        if row["template"] and row["mirror_readme_policy"] == "exception":
            row["findings"].append("template and mirror README policies differ; require human review")
            if row["classification"] == "writable-template-consumer":
                row["classification"] = "unresolved"
                row["write_authority"] = "none"
        if row["template"] and row["profile_role"] in {"content-source", "generated-consumer"}:
            row["findings"].append("profile subsystem is the README owner; template sync excludes README.md")
            row["write_authority"] = "none"
            row["classification"] = (
                "canonical-profile-content-source"
                if row["profile_role"] == "content-source"
                else "generated-profile-consumer"
            )

    projects = sorted(rows.values(), key=lambda item: item["repository"].casefold())
    counts: dict[str, int] = defaultdict(int)
    for project in projects:
        counts[project["classification"]] += 1
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "read-only",
        "source_registries": {
            "template_consumers": "config/template-consumers.yml",
            "registered_imports": "registered-imports.json",
            "live_chain_manifest": "config/live-chain-manifest.json",
            "readme_subsystem": "config/readme-subsystem.json",
        },
        "counts": dict(sorted(counts.items())),
        "total_unique_repositories": len(projects),
        "projects": projects,
        "safety": {
            "writes_performed": False,
            "import_registration_grants_write_permission": False,
            "mirror_managed_policy_grants_write_permission": False,
            "unknown_or_conflicting_policy_defaults_to_no_write": True,
        },
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# README fleet registry reconciliation", "",
        "**Mode:** read-only — no repository writes or README repairs are performed.", "",
        f"Generated: `{report['generated_at']}`", "",
        f"Unique repositories: **{report['total_unique_repositories']}**", "",
        "| Classification | Repositories |", "|---|---:|",
    ]
    lines.extend(f"| {name} | {count} |" for name, count in report["counts"].items())
    lines += ["", "## Inventory", "",
              "| Repository | Classification | Registries | Write authority | Findings |",
              "|---|---|---|---|---|"]
    for item in report["projects"]:
        findings = "; ".join(item["findings"]).replace("|", "\\|") or "—"
        registries = ", ".join(item["registries"])
        lines.append(f"| `{item['repository']}` | {item['classification']} | {registries} | {item['write_authority']} | {findings} |")
    lines += ["", "## Safety contract", "",
              "- Registered imports are provenance records, not permission to edit READMEs.",
              "- A managed mirror-chain policy grants audit scope only, not write authority.",
              "- Protected, delegated, disabled, unresolved and conflicting entries are non-writable.",
              "- This report does not fetch repository READMEs or infer their content health.",
              ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template-consumers", type=Path, default=ROOT / "config/template-consumers.yml")
    parser.add_argument("--registered-imports", type=Path, default=ROOT / "registered-imports.json")
    parser.add_argument("--manifest", type=Path, default=ROOT / "config/live-chain-manifest.json")
    parser.add_argument("--subsystem", type=Path, default=ROOT / "config/readme-subsystem.json")
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-markdown", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = build_inventory(
            load_consumers(args.template_consumers),
            load_json(args.registered_imports),
            load_json(args.manifest),
            load_json(args.subsystem),
        )
        args.output_json.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        args.output_markdown.write_text(render_markdown(report), encoding="utf-8")
        print(render_markdown(report))
        return 0
    except (OSError, ValueError, RuntimeError, TypeError, json.JSONDecodeError) as exc:
        print(f"readme-fleet-inventory: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
