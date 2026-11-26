#!/usr/bin/env python3
"""Compare README badge inventories without modifying either file.

This tool is deliberately report-only. It reads two local README files and
emits a JSON drift report; it never fetches repositories or writes content.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

BADGE_RE = re.compile(r"\[!\[([^\]]*)\]\(([^)]+)\)\]\(([^)]+)\)")
WORKFLOW_RE = re.compile(r"github\.com/[^/]+/[^/]+/actions/workflows/([^/]+)/badge\.svg")
CLAIM_RE = re.compile(r"\b(certified|certification|compliant|verified)\b", re.IGNORECASE)


def read_badges(path: Path, label: str) -> dict[str, Any]:
    content = path.read_text(encoding="utf-8")
    badges = []
    for match in BADGE_RE.finditer(content):
        alt, image_url, target_url = match.groups()
        workflow = WORKFLOW_RE.search(image_url)
        badges.append({
            "alt": alt,
            "image_url": image_url,
            "target_url": target_url,
            "workflow_file": workflow.group(1) if workflow else None,
            "kind": "workflow-status" if workflow else "general",
            "semantic_review": bool(CLAIM_RE.search(alt) or CLAIM_RE.search(image_url)),
        })

    first_h1 = re.search(r"(?m)^#\s+.+$", content)
    first_badge = BADGE_RE.search(content)
    return {
        "label": label,
        "path": str(path),
        "badge_count": len(badges),
        "badges": badges,
        "first_h1_line": content[:first_h1.start()].count("\n") + 1 if first_h1 else None,
        "first_badge_line": content[:first_badge.start()].count("\n") + 1 if first_badge else None,
        "workflow_badges": [b for b in badges if b["kind"] == "workflow-status"],
        "semantic_review_badges": [b for b in badges if b["semantic_review"]],
    }


def audit(left_path: Path, right_path: Path, left_label: str, right_label: str) -> dict[str, Any]:
    left = read_badges(left_path, left_label)
    right = read_badges(right_path, right_label)
    left_by_image = {b["image_url"]: b for b in left["badges"]}
    right_by_image = {b["image_url"]: b for b in right["badges"]}
    common = sorted(set(left_by_image) & set(right_by_image))
    return {
        "schema_version": 1,
        "mode": "report-only",
        "mutations_performed": False,
        "targets": [left, right],
        "shared_badge_image_urls": common,
        "only_in_left": [left_by_image[k] for k in sorted(set(left_by_image) - set(right_by_image))],
        "only_in_right": [right_by_image[k] for k in sorted(set(right_by_image) - set(left_by_image))],
        "workflow_badges_are_repository_specific": True,
        "notes": [
            "Workflow-status badges are scoped to the repository and workflow encoded in their image URL.",
            "A workflow badge reports workflow run status; it does not independently prove published-site availability.",
            "Semantic-review flags identify wording that may imply certification or verification; they are not a determination that a claim is false.",
            "Badge equality is based on exact image URL; visually similar badges with different URLs remain separate.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path, help="first local README")
    parser.add_argument("right", type=Path, help="second local README")
    parser.add_argument("--left-label", default="left")
    parser.add_argument("--right-label", default="right")
    args = parser.parse_args()
    try:
        report = audit(args.left, args.right, args.left_label, args.right_label)
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
