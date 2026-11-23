#!/usr/bin/env python3
"""Read-only reconciliation of subtree/submodule declarations and directory inventory.

This validator intentionally never initializes, updates, fetches, or mutates Git
repositories. It inspects the current checkout and config/subtree-manifest.yml.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from urllib.parse import urlsplit
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - exercised by CLI error path
    yaml = None


def git(repo: Path, *args: str) -> bytes:
    result = subprocess.run(["git", *args], cwd=repo, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=False)
    if result.returncode:
        message = result.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(message or f"git {' '.join(args)} failed")
    return result.stdout


def gitmodules(repo: Path) -> dict[str, dict[str, str]]:
    if not (repo / ".gitmodules").exists():
        return {}
    raw = git(repo, "config", "-f", ".gitmodules", "--null", "--list")
    result: dict[str, dict[str, str]] = {}
    for item in raw.decode("utf-8", "replace").split("\0"):
        if not item or "\n" not in item:
            continue
        key, value = item.split("\n", 1)
        if not key.startswith("submodule.") or "." not in key[9:]:
            continue
        name, field = key[9:].rsplit(".", 1)
        result.setdefault(name, {})[field] = value
    return result


def gitlinks(repo: Path) -> dict[str, str]:
    raw = git(repo, "ls-tree", "-r", "-z", "HEAD")
    found: dict[str, str] = {}
    for record in raw.split(b"\0"):
        if not record:
            continue
        metadata, path = record.split(b"\t", 1)
        mode, _kind, sha = metadata.decode("ascii").split()
        if mode == "160000":
            found[path.decode("utf-8", "surrogateescape")] = sha
    return found


def canonical_url(value: str) -> str:
    """Normalize URL transport/host without changing case-sensitive path data."""
    value = value.strip()
    if value.startswith("git@github.com:"):
        value = "https://github.com/" + value.split(":", 1)[1]
    elif value.startswith("ssh://git@github.com/"):
        value = "https://github.com/" + value.split("/", 3)[-1]

    parsed = urlsplit(value)
    if not parsed.scheme or not parsed.netloc:
        return value.rstrip("/").removesuffix(".git")

    scheme = parsed.scheme.casefold()
    host = (parsed.hostname or "").casefold()
    port = parsed.port
    default_port = (scheme == "https" and port == 443) or (scheme == "http" and port == 80)
    netloc = host if port is None or default_port else f"{host}:{port}"
    path = parsed.path.rstrip("/")
    if path.endswith(".git"):
        path = path[:-4]
    return f"{scheme}://{netloc}{path}"


def classify(path: str) -> str:
    parts = Path(path).parts
    name = parts[-1].casefold() if parts else path.casefold()
    if name in {"node_modules", "__pycache__", ".pytest_cache", "dist", "build", "out", "target", "cache"}:
        return "generated_or_cache"
    if any(part.casefold() == "vendor" for part in parts):
        return "vendored_or_imported"
    if path == ".github" or path.startswith(".github/") or path.startswith("config/"):
        return "configuration_and_automation"
    if path == "scripts" or path.startswith("scripts/"):
        return "first_party_tooling"
    if path == "tests" or path.startswith("tests/"):
        return "tests"
    if path.startswith("docs/") or path == "docs":
        return "documentation"
    return "unclassified"


def audit(repo_root: str | Path, manifest_path: str | Path | None = None) -> dict[str, Any]:
    repo = Path(repo_root).resolve()
    manifest = Path(manifest_path) if manifest_path else Path("config/subtree-manifest.yml")
    if not manifest.is_absolute():
        manifest = repo / manifest
    findings: list[dict[str, Any]] = []
    incomplete: list[str] = []
    try:
        head = git(repo, "rev-parse", "HEAD").decode().strip()
        tree = git(repo, "rev-parse", "HEAD^{tree}").decode().strip()
        links = gitlinks(repo)
        modules = gitmodules(repo)
        tracked = [x.decode("utf-8", "surrogateescape") for x in
                   git(repo, "ls-tree", "-r", "-z", "--name-only", "HEAD").split(b"\0") if x]
    except RuntimeError as exc:
        return {"schema_version": 1, "status": "partial", "read_only": True,
                "repository": str(repo), "head": None, "gitlinks": [], "gitmodules": [],
                "directories": [], "findings": [], "incomplete_reasons": [str(exc)]}

    if yaml is None:
        incomplete.append("PyYAML is unavailable; manifest could not be parsed.")
        data: dict[str, Any] = {}
    elif not manifest.is_file():
        incomplete.append(f"Manifest not found: {manifest}")
        data = {}
    else:
        try:
            loaded = yaml.safe_load(manifest.read_text(encoding="utf-8"))
            data = loaded if isinstance(loaded, dict) else {}
        except (OSError, yaml.YAMLError) as exc:
            incomplete.append(f"Manifest parse failed: {exc}")
            data = {}

    declared_submodules = data.get("submodules") or []
    declared_subtrees = data.get("subtrees") or []
    if not isinstance(declared_submodules, list) or not isinstance(declared_subtrees, list):
        incomplete.append("Manifest submodules/subtrees fields must be lists.")
        declared_submodules, declared_subtrees = [], []

    module_by_path: dict[str, tuple[str, dict[str, str]]] = {}
    for name, fields in modules.items():
        path = fields.get("path")
        if not path:
            findings.append({"code": "gitmodules_missing_path", "severity": "blocked", "name": name})
            continue
        if path in module_by_path:
            findings.append({"code": "duplicate_gitmodules_path", "severity": "blocked", "path": path})
        module_by_path[path] = (name, fields)

    manifest_by_path: dict[str, dict[str, Any]] = {}
    for item in declared_submodules:
        if not isinstance(item, dict) or not item.get("name") or not item.get("url") or not item.get("path"):
            findings.append({"code": "invalid_manifest_submodule", "severity": "blocked", "entry": item})
            continue
        path = str(item["path"])
        if path in manifest_by_path:
            findings.append({"code": "duplicate_manifest_path", "severity": "blocked", "path": path})
        manifest_by_path[path] = item
        registered = module_by_path.get(path)
        if not registered:
            findings.append({"code": "manifest_submodule_missing_gitmodules", "severity": "blocked", "path": path})
        elif canonical_url(str(item["url"])) != canonical_url(registered[1].get("url", "")):
            findings.append({"code": "submodule_url_mismatch", "severity": "blocked", "path": path,
                             "manifest_url": item["url"], "gitmodules_url": registered[1].get("url")})
        if path not in links:
            findings.append({"code": "manifest_submodule_missing_gitlink", "severity": "blocked", "path": path})

    for path in module_by_path:
        if path not in manifest_by_path:
            findings.append({"code": "orphan_gitmodules_declaration", "severity": "warning", "path": path})
    for path, sha in links.items():
        if path not in module_by_path:
            findings.append({"code": "orphan_gitlink", "severity": "blocked", "path": path, "sha": sha})
        if path not in manifest_by_path:
            findings.append({"code": "gitlink_missing_manifest_entry", "severity": "blocked", "path": path, "sha": sha})

    declared_prefixes: list[dict[str, str]] = []
    for item in declared_subtrees:
        if not isinstance(item, dict) or not item.get("name") or not item.get("remote"):
            findings.append({"code": "invalid_manifest_subtree", "severity": "blocked", "entry": item})
            continue
        prefix = str(item.get("prefix") or f"vendor/{item['name']}")
        declared_prefixes.append({"name": str(item["name"]), "path": prefix})
        if not (repo / prefix).exists():
            findings.append({"code": "manifest_subtree_path_missing", "severity": "warning", "path": prefix})

    all_paths = list(manifest_by_path) + [x["path"] for x in declared_prefixes]
    for i, left in enumerate(all_paths):
        for right in all_paths[i + 1:]:
            if left == right or left.startswith(right.rstrip("/") + "/") or right.startswith(left.rstrip("/") + "/"):
                findings.append({"code": "managed_path_collision_or_nesting", "severity": "blocked",
                                 "paths": sorted([left, right])})

    directory_set: set[str] = set(links)
    for tracked_path in tracked:
        parent = Path(tracked_path).parent
        while parent != Path("."):
            directory_set.add(parent.as_posix())
            parent = parent.parent
    directory_records = [{"path": p, "classification": classify(p), "ownership": "unassigned"}
                         for p in sorted(directory_set)]
    severities = {f["severity"] for f in findings}
    status = "partial" if incomplete else "blocked" if "blocked" in severities else "warning" if findings else "clean"
    return {"schema_version": 1, "status": status, "read_only": True, "repository": str(repo),
            "head": head, "tree": tree,
            "gitmodules": [{"name": n, **v} for n, v in sorted(modules.items())],
            "gitlinks": [{"path": p, "commit": s} for p, s in sorted(links.items())],
            "manifest_submodules": sorted(manifest_by_path),
            "manifest_subtrees": sorted(declared_prefixes, key=lambda x: x["path"]),
            "directories": directory_records, "findings": findings, "incomplete_reasons": incomplete,
            "summary": {"gitmodules": len(modules), "gitlinks": len(links),
                        "manifest_submodules": len(manifest_by_path), "directories": len(directory_records)}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--markdown-out", default=None)
    args = parser.parse_args()
    report = audit(args.repo_root, args.manifest)
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.json_out:
        Path(args.json_out).write_text(encoded, encoding="utf-8")
    else:
        sys.stdout.write(encoded)
    if args.markdown_out:
        lines = [f"# Submodule and directory inventory: {report['repository']}", "",
                 f"- Status: **{report['status']}**", "- Read-only: yes", "",
                 "## Summary", "", "| Resource | Count |", "|---|---:|"]
        lines.extend(f"| {key} | {value} |" for key, value in report.get("summary", {}).items())
        lines += ["", "## Findings", ""]
        lines.extend(f"- **{x['severity']}** `{x['code']}`: `{x.get('path', '')}`" for x in report["findings"])
        if not report["findings"]:
            lines.append("- None.")
        lines += ["", "## Incomplete evidence", ""]
        lines.extend(f"- {x}" for x in report["incomplete_reasons"] or ["None."])
        Path(args.markdown_out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if report["status"] in {"clean", "warning"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
