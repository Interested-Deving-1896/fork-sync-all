#!/usr/bin/env python3
"""Fail-closed exact-SHA freshness classification for GitHub compare evidence."""
from __future__ import annotations
import argparse
import json
import re
import sys
from typing import Any

_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_COUNTS = {"identical": (0, 0), "ahead": (1, 0), "behind": (0, 1), "diverged": (1, 1)}

def classify_compare(payload: Any, expected_base_sha: str, expected_head_sha: str) -> str:
    """Return current/behind only when compare evidence is complete and pinned."""
    if not isinstance(expected_base_sha, str) or not _SHA.fullmatch(expected_base_sha):
        raise ValueError("invalid expected base SHA")
    if not isinstance(expected_head_sha, str) or not _SHA.fullmatch(expected_head_sha):
        raise ValueError("invalid expected head SHA")
    if not isinstance(payload, dict) or payload.get("too_large") is True:
        raise ValueError("missing or truncated compare payload")
    base, head = payload.get("base_commit"), payload.get("head_commit")
    if not isinstance(base, dict) or not isinstance(head, dict):
        raise ValueError("compare commit identities are missing")
    if base.get("sha") != expected_base_sha or head.get("sha") != expected_head_sha:
        raise ValueError("compare response does not match requested SHAs")
    status, ahead, behind = payload.get("status"), payload.get("ahead_by"), payload.get("behind_by")
    if status not in _COUNTS:
        raise ValueError("unsupported compare status")
    if type(ahead) is not int or type(behind) is not int or ahead < 0 or behind < 0:
        raise ValueError("invalid ahead/behind counts")
    if (ahead == 0) != (_COUNTS[status][0] == 0) or (behind == 0) != (_COUNTS[status][1] == 0):
        raise ValueError("compare status and counts are inconsistent")
    return "current" if behind == 0 else "behind"

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--head-sha", required=True)
    args = parser.parse_args()
    try:
        print(classify_compare(json.load(sys.stdin), args.base_sha, args.head_sha))
    except (ValueError, TypeError, json.JSONDecodeError):
        print("unknown")
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
