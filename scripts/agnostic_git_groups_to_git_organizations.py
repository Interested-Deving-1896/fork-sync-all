#!/usr/bin/env python3
"""Agnostic Git Groups to Git Organizations Engine (#1493), offline assessment only."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from org_group_mapping_contract import ContractError, assess


def run(document):
    """Assess explicit GitLab top-level Group → GitHub Organization mappings."""
    return assess(document, "gitlab_to_github")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="offline mapping/observation JSON")
    args = parser.parse_args()
    try:
        document = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = run(document)
    except (OSError, json.JSONDecodeError, ContractError) as exc:
        print(f"git-groups-to-organizations: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
