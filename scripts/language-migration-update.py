#!/usr/bin/env python3
"""Read-only language/toolchain inventory and advisory upgrade assessment.

This tool never downloads runtimes, edits project files, runs package managers,
or changes repositories. Latest-version facts must be supplied by a separately
verified release-data adapter; the core deliberately has no network dependency.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

ENGINE_VERSION = "0.1.0"
VERSION_RE = re.compile(r"(?<![A-Za-z0-9])v?(\d+(?:\.\d+){1,3})(?!\d)")


def numeric_version(value: str) -> tuple[int, ...] | None:
    match = VERSION_RE.search(value.strip())
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def classify(detected: str | None, latest: str | None) -> str:
    if not detected:
        return "unknown"
    if not latest:
        return "release_data_required"
    if not re.fullmatch(r"v?\d+(?:\.\d+){1,3}", detected.strip()):
        return "manual_review"
    if not re.fullmatch(r"v?\d+(?:\.\d+){1,3}", latest.strip()):
        return "manual_review"
    current, target = numeric_version(detected), numeric_version(latest)
    if current is None or target is None:
        return "manual_review"
    if current == target:
        return "current"
    if current < target:
        return "update_available"
    return "newer_than_reference"


MARKERS = {
    "python": [".python-version", "pyproject.toml", "setup.cfg", "tox.ini", "runtime.txt"],
    "javascript-typescript": [".nvmrc", ".node-version", "package.json", "deno.json", "deno.jsonc"],
    "java": [".java-version", "pom.xml", "build.gradle", "build.gradle.kts"],
    "go": ["go.mod", "go.work"],
    "rust": ["rust-toolchain", "rust-toolchain.toml", "Cargo.toml"],
    "dotnet": ["global.json"],
    "ruby": [".ruby-version", "Gemfile"],
    "php": [".php-version", "composer.json"],
    "shell": [],
}


def scan(root: Path, release_data: dict[str, Any] | None = None) -> dict[str, Any]:
    release_data = release_data or {}
    inventory = []
    for language, markers in MARKERS.items():
        found = []
        for marker in markers:
            for path in root.rglob(marker):
                if any(part in {".git", ".venv", "node_modules", "vendor", "dist", "build"} for part in path.parts):
                    continue
                try:
                    sample = path.read_text(encoding="utf-8", errors="replace")[:65536]
                except OSError:
                    continue
                version = None
                if path.name in {".python-version", ".nvmrc", ".node-version", ".java-version", ".ruby-version", ".php-version"}:
                    version = sample.strip().splitlines()[0] if sample.strip() else None
                elif path.name == "go.mod":
                    match = re.search(r"(?m)^\s*go\s+(\d+(?:\.\d+){1,2})", sample)
                    # The Go directive is a minimum language version, not an exact toolchain pin.
                    version = f">={match.group(1)}" if match else None
                elif path.name == "rust-toolchain.toml":
                    match = re.search(r'(?m)^\s*channel\s*=\s*["\']([^"\']+)', sample)
                    version = match.group(1) if match else None
                elif path.name == "global.json":
                    try:
                        version = json.loads(sample).get("sdk", {}).get("version")
                    except (ValueError, AttributeError):
                        version = None
                elif path.name == "package.json":
                    try:
                        pkg = json.loads(sample)
                        version = pkg.get("engines", {}).get("node")
                    except (ValueError, AttributeError):
                        version = None
                elif path.name == "pyproject.toml":
                    match = re.search(r"(?m)^\s*requires-python\s*=\s*['\"]([^'\"]+)", sample)
                    version = match.group(1) if match else None
                found.append({"path": str(path.relative_to(root)), "declared_version_or_constraint": version})
        if found:
            latest = release_data.get(language, {}).get("latest_stable")
            for item in found:
                item["status"] = classify(item["declared_version_or_constraint"], latest)
            inventory.append({"language_id": language, "sources": found})
    return {"engine_version": ENGINE_VERSION, "root": str(root), "mode": "read_only_inventory", "languages": inventory}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="repository directory to scan")
    parser.add_argument("--release-data", type=Path, help="JSON mapping language IDs to latest_stable versions")
    parser.add_argument("--output", type=Path, help="optional JSON output path (writes only this requested report file)")
    args = parser.parse_args()
    releases = json.loads(args.release_data.read_text(encoding="utf-8")) if args.release_data else {}
    report = scan(args.root, releases)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
