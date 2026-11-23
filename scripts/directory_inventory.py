"""Conservative path-only inventory for directories in a committed Git tree.

Classification is heuristic metadata only. It never infers ownership, provenance,
source identity, license, or authorization from a path.
"""
from __future__ import annotations

from collections import Counter
from pathlib import PurePosixPath
from typing import Any

GENERATED_NAMES = {
    "build", "dist", "out", "target", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "cache", "coverage",
}
SOURCE_CANDIDATE_NAMES = {
    "src", "source", "app", "apps", "lib", "libs", "include", "cmd", "pkg",
    "kernel", "drivers", "modules",
}


def classify_directory(path: str) -> str:
    """Return a deliberately coarse path class; unknown is the safe default."""
    parts = PurePosixPath(path).parts
    folded = tuple(part.casefold() for part in parts)
    name = folded[-1] if folded else ""
    if any(part in GENERATED_NAMES for part in folded):
        return "generated_or_cache_candidate"
    if any(part in {"vendor", "third_party", "third-party", "external"} for part in folded):
        return "vendored_or_imported_candidate"
    if any(part in {".github", ".gitlab", ".devcontainer", "config", "schema"} for part in folded):
        return "configuration_and_automation"
    if any(part in {"test", "tests", "spec", "specs"} for part in folded):
        return "tests"
    if any(part in {"doc", "docs", "documentation"} for part in folded):
        return "documentation"
    if any(part in {"scripts", "tools"} for part in folded):
        return "first_party_tooling_candidate"
    if name in SOURCE_CANDIDATE_NAMES:
        return "source_candidate_unverified"
    return "unclassified"


def inventory_directories(tree_entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize tracked directory paths without reading or executing file content."""
    counts: dict[str, dict[str, int]] = {}

    def ensure_directory(path: str) -> dict[str, int]:
        return counts.setdefault(path, {"tracked_entries": 0, "blobs": 0, "gitlinks": 0})

    for entry in tree_entries:
        path = entry.get("path")
        if not isinstance(path, str) or not path or entry.get("type") == "tree":
            continue
        parts = PurePosixPath(path).parts
        for index in range(1, len(parts)):
            directory = "/".join(parts[:index])
            record = ensure_directory(directory)
            record["tracked_entries"] += 1
            if entry.get("type") == "blob":
                record["blobs"] += 1
            if entry.get("mode") == "160000":
                record["gitlinks"] += 1

        # A gitlink is itself a tracked directory boundary in the parent tree.
        # Include that path as a directory, not only its containing directory.
        if entry.get("mode") == "160000":
            record = ensure_directory(path)
            record["tracked_entries"] += 1
            record["gitlinks"] += 1

    directories = []
    class_counts: Counter[str] = Counter()
    for path in sorted(counts):
        classification = classify_directory(path)
        class_counts[classification] += 1
        directories.append({
            "path": path,
            **counts[path],
            "classification": classification,
            "ownership": "unassigned",
            "provenance": "unknown",
            "classification_is_heuristic": True,
        })
    return {
        "directory_count": len(directories),
        "classification_counts": dict(sorted(class_counts.items())),
        "directories": directories,
        "limitations": [
            "Path classification is heuristic and is not proof of content type.",
            "Directory ownership and source provenance remain unassigned/unknown.",
            "Generated, vendored, and source candidates require content and manifest review.",
        ],
    }
