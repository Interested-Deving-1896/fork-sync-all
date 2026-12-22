#!/usr/bin/env python3
"""Parse public vouch issue-form fields as single-line data, never shell source."""
from __future__ import annotations

import os
import re
import sys

FIELDS = {
    "gitlab_handles": "GitLab handle(s)",
    "codeberg_handle": "Codeberg handle",
    "profile_url": "Canonical profile URL",
}


def parse_issue_body(body: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for key, label in FIELDS.items():
        pattern = re.compile(
            rf"^### {re.escape(label)}\s*\n(.*?)(?=^### |\Z)",
            re.MULTILINE | re.DOTALL,
        )
        match = pattern.search(body)
        value = " ".join(match.group(1).split()) if match else ""
        if value == "_No response_":
            value = ""
        if len(value) > 2048:
            raise ValueError(f"{label} exceeds the 2048-character limit")
        parsed[key] = value
    return parsed


def main() -> int:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if not output_path:
        print("GITHUB_OUTPUT is required", file=sys.stderr)
        return 2
    try:
        values = parse_issue_body(os.environ.get("ISSUE_BODY", ""))
        with open(output_path, "a", encoding="utf-8") as output:
            for key, value in values.items():
                # Values are normalized to one line, preventing output-command injection.
                output.write(f"{key}={value}\n")
    except (OSError, ValueError) as exc:
        print(f"parse-vouch-issue: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
