#!/usr/bin/env python3
"""Reproducibly inventory FSA operating-mode signals and consumers in a checkout."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

PATTERNS = {
    "managed_flag": re.compile(r"FSA_MANAGED"),
    "managed_detector": re.compile(r"fsa_is_managed|fsa_should_run_control_plane"),
    "node_detector": re.compile(r"fsa_node_detect|FSA_NODE_POSITION"),
    "chain_override": re.compile(r"FSA_CHAIN_POSITION|chain_position"),
    "upstream_identity": re.compile(r"FSA_UPSTREAM_OWNER"),
    "capability_predicate": re.compile(r"fsa_can_[a-zA-Z0-9_]+"),
}
SCAN_ROOTS = (".github/workflows", ".gitlab", "scripts", "fsa-api", "config", "tests")


def inventory(root: Path) -> dict:
    entries = []
    candidates = {root / name for name in ("AGENTS.md", ".gitlab-ci.yml")}
    for relative in SCAN_ROOTS:
        base = root / relative
        if not base.exists():
            continue
        candidates.update(p for p in base.rglob("*") if p.is_file())
    for path in sorted(p for p in candidates if p.is_file()):
            try:
                content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            hits = []
            for number, line in enumerate(content.splitlines(), 1):
                for category, pattern in PATTERNS.items():
                    if pattern.search(line):
                        hits.append({"line": number, "category": category})
            if hits:
                entries.append({"path": path.relative_to(root).as_posix(), "matches": hits})
    return {
        "inventory_version": "1.0.0",
        "status": "scoped_scan_not_proof_of_completeness",
        "scan_roots": list(SCAN_ROOTS),
        "patterns": sorted(PATTERNS),
        "files_with_matches": len(entries),
        "matches": entries,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    print(json.dumps(inventory(Path(args.root)), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
