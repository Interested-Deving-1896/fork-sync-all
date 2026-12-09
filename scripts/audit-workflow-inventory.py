#!/usr/bin/env python3
"""Read-only audit of workflow trigger-document group classification.

The current documentation generator intentionally keeps a fallback to
"Utility / On-Demand". This audit makes those implicit assignments visible
without changing generated documentation or workflow configuration.

Usage:
    python3 scripts/audit-workflow-inventory.py [repo-root]
    python3 scripts/audit-workflow-inventory.py [repo-root] --strict
    python3 scripts/audit-workflow-inventory.py [repo-root] --json
"""

from __future__ import annotations

import argparse
import ast
import json
from collections import Counter
from pathlib import Path
from typing import Iterable

GENERATOR = Path("scripts/generate-workflow-triggers-doc.py")
WORKFLOW_DIR = Path(".github/workflows")
FALLBACK_GROUP = "Unclassified / Needs Owner Review"


def load_groups(generator_path: Path) -> list[tuple[str, list[str]]]:
    """Read the literal GROUPS declaration without importing/executing generator."""
    tree = ast.parse(generator_path.read_text(encoding="utf-8"), filename=str(generator_path))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "GROUPS"
            for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            groups = []
            for group_name, patterns in value:
                if not isinstance(group_name, str) or not isinstance(patterns, list):
                    raise ValueError("GROUPS must contain (string, list) pairs")
                if not all(isinstance(pattern, str) and pattern for pattern in patterns):
                    raise ValueError(f"GROUPS contains an invalid pattern: {group_name}")
                groups.append((group_name, patterns))
            if not groups:
                raise ValueError("GROUPS must not be empty")
            return groups
    raise ValueError(f"GROUPS declaration not found in {generator_path}")


def classify(filename: str, groups: Iterable[tuple[str, list[str]]]) -> dict:
    """Return the first-match group and every matching rule for transparency."""
    matches = [
        {"group": group_name, "pattern": pattern, "group_index": group_index}
        for group_index, (group_name, patterns) in enumerate(groups)
        for pattern in patterns
        if pattern in filename
    ]
    if matches:
        first = matches[0]
        return {
            "group": first["group"],
            "explicit": True,
            "matched_patterns": matches,
        }
    return {
        "group": FALLBACK_GROUP,
        "explicit": False,
        "matched_patterns": [],
    }


def audit(workflows_dir: Path, groups: Iterable[tuple[str, list[str]]]) -> dict:
    """Audit top-level workflow files; does not parse or modify workflow contents."""
    files = sorted(
        path.name for path in workflows_dir.iterdir()
        if path.is_file() and path.suffix in {".yml", ".yaml"}
    ) if workflows_dir.is_dir() else []
    entries = []
    counts: Counter[str] = Counter()
    for filename in files:
        classification = classify(filename, groups)
        counts[classification["group"]] += 1
        entries.append({"file": filename, **classification})
    implicit = [entry["file"] for entry in entries if not entry["explicit"]]
    overlapping = [
        {"file": entry["file"], "matches": entry["matched_patterns"]}
        for entry in entries if len(entry["matched_patterns"]) > 1
    ]
    return {
        "workflow_count": len(files),
        "group_counts": dict(sorted(counts.items())),
        "implicit_fallback_count": len(implicit),
        "implicit_fallback_files": implicit,
        "overlapping_rule_count": len(overlapping),
        "overlapping_rule_files": overlapping,
        "entries": entries,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo_root", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("--strict", action="store_true",
                        help="return non-zero when any workflow uses implicit fallback")
    parser.add_argument("--json", action="store_true",
                        help="print deterministic machine-readable JSON")
    args = parser.parse_args()

    root = args.repo_root.resolve()
    try:
        groups = load_groups(root / GENERATOR)
        report = audit(root / WORKFLOW_DIR, groups)
    except (OSError, SyntaxError, ValueError) as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"Workflow inventory: {report['workflow_count']} files")
        for group, count in report["group_counts"].items():
            print(f"  {group}: {count}")
        print(f"Implicit fallback assignments: {report['implicit_fallback_count']}")
        for filename in report["implicit_fallback_files"]:
            print(f"  [implicit] {filename}")
        print(f"Overlapping rule matches (first match wins): {report['overlapping_rule_count']}")
        for entry in report["overlapping_rule_files"]:
            rules = ", ".join(
                f"{match['group']}:{match['pattern']}"
                for match in entry["matches"]
            )
            print(f"  [overlap] {entry['file']}: {rules}")

    return 1 if args.strict and report["implicit_fallback_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
