#!/usr/bin/env python3
"""Render validated structured Origins provenance as README Markdown."""
from __future__ import annotations

import sys

import yaml

from origins import OriginsValidationError, _UniqueKeyLoader, normalize_manifest

RELATIONSHIP_LABELS = {
    "fork": "Forked from",
    "extracted-logic": "Logic extracted from",
    "inspired-by": "Inspired by",
    "reference": "Used as reference",
    "schema-adopted": "Schema adopted from",
    "pattern-adopted": "Pattern adopted from",
}
ORDER = tuple(RELATIONSHIP_LABELS)


def render_markdown(model: dict[str, list[dict[str, str]]]) -> str:
    """Render only records accepted by the shared Origins normalizer."""
    groups: dict[str, list[dict[str, str]]] = {}
    for item in model["influences"]:
        groups.setdefault(item["relationship"], []).append(item)

    lines: list[str] = []
    for relationship in ORDER:
        if relationship not in groups:
            continue
        lines.extend((f"### {RELATIONSHIP_LABELS[relationship]}", "", "| Project | What |", "|---|---|"))
        for item in groups[relationship]:
            project = f'[{item["source"]}]({item["url"]})'
            detail = item["what"]
            if item.get("artifact"):
                detail += f' (`{item["artifact"]}`)'
            if item.get("notes"):
                detail += f' — {item["notes"]}'
            lines.append(f"| {project} | {detail} |")
        lines.append("")
    return "\n".join(lines).rstrip()


def main() -> int:
    try:
        data = yaml.load(sys.stdin.read(), Loader=_UniqueKeyLoader)
        model = normalize_manifest(data)
    except (yaml.YAMLError, OriginsValidationError) as exc:
        print(f"Origins provenance rejected: {exc}", file=sys.stderr)
        return 2
    rendered = render_markdown(model)
    if rendered:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
