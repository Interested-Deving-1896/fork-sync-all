#!/usr/bin/env python3
"""Inventory local references to repositories in an FSA identity registry.

The scanner reports file paths, line numbers, reference kinds, and matched
repository locators only. It never emits source-line contents or reads files
whose paths indicate secrets, credentials, keys, certificates, or environment
configuration.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "vendor", "dist", "build",
             ".venv", "venv", "__pycache__", ".terraform"}
SKIP_NAME_PARTS = ("secret", "credential", "password", "token", "private-key",
                   "private_key", "certificate", ".env", "id_rsa", "id_ed25519")
TEXT_SUFFIXES = {".md", ".mdx", ".rst", ".txt", ".yml", ".yaml", ".json", ".toml",
                 ".ini", ".cfg", ".sh", ".bash", ".zsh", ".py", ".js", ".ts",
                 ".tsx", ".jsx", ".go", ".rs", ".c", ".h", ".xml", ".html",
                 ".properties", ".gradle", ".mk", ".dockerfile"}
MAX_FILE_BYTES = 2_000_000


def _reference_kind(path: str) -> str:
    lowered = path.lower()
    if ".gitmodules" in lowered or "submodule" in lowered:
        return "submodule"
    if "/.github/workflows/" in "/" + lowered or lowered.endswith((".yml", ".yaml")):
        return "workflow-or-ci"
    if "readme" in Path(path).name.lower() or "badge" in lowered:
        return "documentation-or-badge"
    if Path(path).name.lower() in {"package.json", "pyproject.toml", "cargo.toml",
                                   "go.mod", "composer.json", "gemfile"}:
        return "package-metadata"
    if Path(path).suffix.lower() in {".md", ".mdx", ".rst", ".txt"}:
        return "documentation"
    return "source-or-configuration"


def _locators(registry: dict[str, Any]) -> list[tuple[str, str]]:
    values: dict[str, str] = {}
    for repo in registry.get("repositories", []):
        if not isinstance(repo, dict):
            continue
        candidates = [repo.get("current_full_name"), repo.get("intended_future_full_name")]
        candidates.extend(repo.get("aliases", []))
        candidates.extend([repo.get("canonical_url"), repo.get("clone_url")])
        for value in candidates:
            if isinstance(value, str) and value.strip():
                values[value.strip()] = str(repo.get("current_full_name", "unknown"))
    return sorted(((value, owner) for value, owner in values.items()),
                  key=lambda item: len(item[0]), reverse=True)


def inventory_references(registry: dict[str, Any], roots: list[Path]) -> dict[str, Any]:
    locators = _locators(registry)
    if not locators:
        return {"status": "needs-review", "findings": [], "reason": "registry-has-no-locators"}
    patterns = [(re.compile(r"(?<![A-Za-z0-9_.-])" + re.escape(value) +
                            r"(?![A-Za-z0-9_.-])", re.IGNORECASE), value, owner)
                for value, owner in locators]
    findings: list[dict[str, Any]] = []
    scanned_files = 0
    skipped_files = 0
    for root in roots:
        if not root.exists():
            skipped_files += 1
            continue
        candidates = [root] if root.is_file() else (
            path for path in root.rglob("*")
            if path.is_file() and not any(part in SKIP_DIRS for part in path.parts)
        )
        for path in candidates:
            if not path.is_file():
                continue
            name = path.name.lower()
            if any(part in name or part in str(path).lower() for part in SKIP_NAME_PARTS):
                skipped_files += 1
                continue
            if path.suffix.lower() not in TEXT_SUFFIXES and name not in {".gitmodules", "dockerfile", "makefile"}:
                skipped_files += 1
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    skipped_files += 1
                    continue
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                skipped_files += 1
                continue
            scanned_files += 1
            for line_number, line in enumerate(text.splitlines(), 1):
                seen: set[str] = set()
                for pattern, locator, owner in patterns:
                    if pattern.search(line) and locator not in seen:
                        seen.add(locator)
                        findings.append({
                            "path": str(path),
                            "line": line_number,
                            "kind": _reference_kind(str(path)),
                            "repository": owner,
                            "locator": locator,
                        })
    findings.sort(key=lambda item: (item["path"], item["line"], item["locator"]))
    return {
        "status": "findings" if findings else "clean",
        "repositories_indexed": len(registry.get("repositories", [])),
        "files_scanned": scanned_files,
        "files_skipped": skipped_files,
        "reference_count": len(findings),
        "findings": findings,
        "source_lines_emitted": False,
        "writes_performed": False,
        "scope_note": "Local files only; remote webhooks, secrets, and inaccessible repositories are not inspected.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True)
    parser.add_argument("--root", action="append", required=True,
                        help="Local file or directory to scan; may be repeated")
    args = parser.parse_args(argv)
    try:
        registry = json.loads(Path(args.registry).read_text(encoding="utf-8"))
        roots = [Path(value) for value in args.root]
        output = inventory_references(registry, roots)
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "error", "reason": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0 if output["status"] in {"clean", "findings"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
