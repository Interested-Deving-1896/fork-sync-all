#!/usr/bin/env python3
"""Build a deterministic, offline inventory of every declared repository scope."""
from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parents[1]
INPUTS = (
    "registered-imports.json",
    "config/template-consumers.yml",
    "config/live-chain-manifest.json",
    ".gitmodules",
    "config/subtree-manifest.yml",
    "config/shell-tools-registry.yml",
    "config/gitlab-mirror-sources.yml",
    "config/gitlab-subgroups.yml",
    "config/gitlab-subgroups-ooc.yml",
)


def read_text(root: Path, relative: str) -> str | None:
    path = root / relative
    return path.read_text(encoding="utf-8") if path.is_file() else None


def repo_identity(value: str, default_owner: str = "Interested-Deving-1896") -> tuple[str, str, str]:
    raw = value.strip()
    if not raw:
        raise ValueError("empty repository identity")
    if "://" in raw:
        parsed = urlparse(raw)
        host = (parsed.hostname or "").lower()
        path = parsed.path.strip("/")
    elif raw.startswith("git@") and ":" in raw:
        host, path = raw[4:].split(":", 1)
        host = host.lower()
    else:
        host, path = "github.com", raw
    path = re.sub(r"\.git$", "", path).strip("/")
    parts = [part for part in path.split("/") if part]
    if host in ("github.com", "www.github.com") and len(parts) >= 2:
        return "github", "/".join(parts[:2]), "https://github.com/" + "/".join(parts[:2])
    if host in ("gitlab.com", "www.gitlab.com") and len(parts) >= 2:
        return "gitlab", "/".join(parts), "https://gitlab.com/" + "/".join(parts)
    if len(parts) == 1 and host == "github.com":
        parts.insert(0, default_owner)
        return "github", "/".join(parts), "https://github.com/" + "/".join(parts)
    return (host or "unknown"), path or raw, raw


def build_scope(root: Path) -> dict[str, Any]:
    if yaml is None:
        raise RuntimeError("PyYAML is required")
    records: dict[tuple[str, str], dict[str, Any]] = {}
    input_hashes: dict[str, str] = {}
    missing: list[str] = []

    for name in INPUTS:
        text = read_text(root, name)
        if text is None:
            missing.append(name)
        else:
            input_hashes[name] = hashlib.sha256(text.encode("utf-8")).hexdigest()

    def add(value: str, registry: str, relation: str, declared_as: str,
            default_owner: str = "Interested-Deving-1896", metadata: dict[str, Any] | None = None) -> None:
        platform, repository, canonical_url = repo_identity(value, default_owner)
        key = (platform.casefold(), repository.casefold())
        item = records.setdefault(key, {
            "platform": platform, "repository": repository, "canonical_url": canonical_url,
            "declarations": [],
        })
        declaration = {"registry": registry, "relation": relation, "declared_as": declared_as}
        if metadata:
            declaration.update({k: v for k, v in metadata.items() if v is not None})
        if declaration not in item["declarations"]:
            item["declarations"].append(declaration)

    imports_text = read_text(root, "registered-imports.json")
    if imports_text:
        imports = json.loads(imports_text)
        if not isinstance(imports, list):
            raise ValueError("registered-imports.json must be a list")
        for index, entry in enumerate(imports):
            if not isinstance(entry, dict) or not isinstance(entry.get("source_url"), str):
                raise ValueError(f"registered-imports.json entry {index} has no source_url")
            source = entry["source_url"]
            add(source, "registered-imports.json", "upstream_source", source,
                metadata={"target_name": entry.get("target_name"), "declared_platform": entry.get("platform")})
            target = entry.get("target_name")
            if isinstance(target, str) and target.strip():
                add(target, "registered-imports.json", "sync_target", target,
                    metadata={"source_url": source, "declared_platform": entry.get("platform")})

    consumers_text = read_text(root, "config/template-consumers.yml")
    if consumers_text:
        data = yaml.safe_load(consumers_text) or {}
        for entry in data.get("consumers", []):
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
                continue
            add(entry["name"], "config/template-consumers.yml", "template_consumer",
                entry["name"], metadata={"tier": entry.get("tier", "managed"),
                "profile": entry.get("profile"), "disabled": bool(entry.get("disabled", False))})

    live_text = read_text(root, "config/live-chain-manifest.json")
    if live_text:
        data = json.loads(live_text)
        source_namespace = (data.get("source") or {}).get("namespace", "Interested-Deving-1896")
        mirrors = data.get("mirrors") or []
        for project in data.get("projects") or []:
            if not isinstance(project, dict) or not isinstance(project.get("name"), str):
                continue
            name = project["name"]
            add(f"{source_namespace}/{name}", "config/live-chain-manifest.json",
                "live_chain_source", name, metadata={"readme_policy": project.get("readme_policy")})
            for mirror in mirrors:
                namespace = mirror.get("namespace")
                platform = mirror.get("platform", "github")
                if namespace and platform == "github":
                    add(f"{namespace}/{name}", "config/live-chain-manifest.json",
                        "declared_mirror_counterpart", name, metadata={"source_repository": f"{source_namespace}/{name}"})

    gitmodules_text = read_text(root, ".gitmodules")
    if gitmodules_text:
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        parser.read_string(gitmodules_text)
        for section in parser.sections():
            if not section.startswith("submodule "):
                continue
            url = parser.get(section, "url", fallback="").strip()
            path = parser.get(section, "path", fallback="").strip()
            if url:
                add(url, ".gitmodules", "submodule_source", section[len("submodule "):].strip().strip('"'),
                    metadata={"path": path or None})

    subtree_text = read_text(root, "config/subtree-manifest.yml")
    if subtree_text:
        data = yaml.safe_load(subtree_text) or {}
        for entry in data.get("submodules") or []:
            if isinstance(entry, dict) and isinstance(entry.get("url"), str):
                add(entry["url"], "config/subtree-manifest.yml", "manifest_submodule",
                    entry.get("name") or entry["url"], metadata={"path": entry.get("path"), "branch": entry.get("branch")})
        for entry in data.get("subtrees") or []:
            if isinstance(entry, dict) and isinstance(entry.get("remote"), str):
                add(entry["remote"], "config/subtree-manifest.yml", "subtree_source",
                    entry.get("name") or entry["remote"], metadata={"prefix": entry.get("prefix"), "branch": entry.get("branch")})
        umbrella = data.get("umbrella") or {}
        if umbrella.get("enabled") is True:
            for entry in umbrella.get("children") or []:
                if isinstance(entry, dict) and isinstance(entry.get("url"), str):
                    add(entry["url"], "config/subtree-manifest.yml", "umbrella_child",
                        entry.get("name") or entry["url"], metadata={"prefix": umbrella.get("prefix"), "branch": entry.get("branch")})

    for registry in ("config/gitlab-subgroups.yml", "config/gitlab-subgroups-ooc.yml"):
        group_text = read_text(root, registry)
        if group_text:
            group_data = yaml.safe_load(group_text) or {}
            for subgroup in (group_data.get("subgroups") or {}).values():
                if not isinstance(subgroup, dict):
                    continue
                group_path = subgroup.get("path")
                for repo_name in subgroup.get("repos") or []:
                    if isinstance(group_path, str) and isinstance(repo_name, str):
                        add(f"https://gitlab.com/{group_path}/{repo_name}", registry,
                            "declared_gitlab_mirror_target", repo_name,
                            metadata={"subgroup": group_path})

    tools_text = read_text(root, "config/shell-tools-registry.yml")
    if tools_text:
        data = yaml.safe_load(tools_text) or {}
        for entry in data.get("tools") or []:
            if isinstance(entry, dict) and isinstance(entry.get("upstream"), str):
                add(entry["upstream"], "config/shell-tools-registry.yml", "vendored_tool_upstream",
                    entry.get("repo") or entry["upstream"], metadata={"vendor_path": entry.get("repo")})

    output = []
    for item in records.values():
        item["declarations"].sort(key=lambda x: (x["registry"], x["relation"], x["declared_as"]))
        item["revision_pinned"] = any(
            d.get("revision") or d.get("commit") or d.get("sha") for d in item["declarations"]
        )
        output.append(item)
    output.sort(key=lambda x: (x["platform"].casefold(), x["repository"].casefold()))
    platform_counts = dict(sorted(Counter(x["platform"] for x in output).items()))
    registry_counts = dict(sorted(Counter(d["registry"] for x in output for d in x["declarations"]).items()))
    return {
        "schema_version": 1,
        "read_only": True,
        "network_access": False,
        "repository_count": len(output),
        "platform_counts": platform_counts,
        "declaration_counts_by_registry": registry_counts,
        "input_sha256": dict(sorted(input_hashes.items())),
        "missing_inputs": sorted(missing),
        "repositories": output,
        "limitations": [
            "This is a declaration-scope inventory, not proof that a repository exists or is accessible.",
            "No remote metadata, tree, content, license, provenance, ownership, or immutable source revision is fetched or inferred.",
            "Mirror counterparts and sync targets are declared relationships, not authorization to write or propagate.",
            "Non-GitHub platforms require a separate provider adapter and remain explicitly represented.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Declared repository source-scope inventory", "",
        "- Schema: " + str(report["schema_version"]),
        "- Read-only: yes",
        "- Network access: no",
        "- Unique declared repository identities: " + str(report["repository_count"]),
        "", "## Platforms", "",
        "| Platform | Declared repositories |", "|---|---:|",
    ]
    for platform, count in report["platform_counts"].items():
        lines.append(f"| {platform} | {count} |")
    lines += ["", "## Declarations by registry", "", "| Registry | Repository declarations |", "|---|---:|"]
    for registry, count in report["declaration_counts_by_registry"].items():
        lines.append(f"| {registry} | {count} |")
    lines += ["", "## Repository identities", "", "| Platform | Repository | Declaration sources |", "|---|---|---|"]
    for item in report["repositories"]:
        sources = ", ".join(sorted({d["registry"] for d in item["declarations"]}))
        lines.append(f"| {item['platform']} | {item['repository']} | {sources} |")
    lines += ["", "## Limitations", ""]
    lines.extend("- " + item for item in report["limitations"])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--json-out", required=True)
    parser.add_argument("--markdown-out", required=True)
    args = parser.parse_args()
    try:
        report = build_scope(Path(args.root))
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError, configparser.Error) as exc:
        print(f"scope inventory failed: {exc}", file=sys.stderr)
        return 2
    Path(args.json_out).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(args.markdown_out).write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"repository_count": report["repository_count"],
                      "platform_counts": report["platform_counts"],
                      "declaration_counts_by_registry": report["declaration_counts_by_registry"]}, sort_keys=True))
    return 0 if not report["missing_inputs"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
