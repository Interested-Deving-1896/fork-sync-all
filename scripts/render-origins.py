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


def _table_cell(value: str) -> str:
    """Keep untrusted provenance text inside one Markdown table cell."""
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _inline_code(value: str) -> str:
    """Wrap untrusted text in a code span with a delimiter longer than its backticks."""
    value = value.replace("\r", " ").replace("\n", " ")
    longest = max((len(run) for run in __import__("re").findall(r"`+", value)), default=0)
    delimiter = "`" * (longest + 1)
    padding = " " if value.startswith("`") or value.endswith("`") else ""
    return f"{delimiter}{padding}{value}{padding}{delimiter}"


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
            project = f'[{_table_cell(item["source"])}]({item["url"]})'
            detail = _table_cell(item["what"])
            if item.get("artifact"):
                detail += f' (`{_inline_code(item["artifact"])}`)'
            if item.get("notes"):
                detail += f' — {_table_cell(item["notes"])}'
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
