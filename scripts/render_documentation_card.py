#!/usr/bin/env python3
"""Render a validated FSA Documentation Card to Markdown or a README preview."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

from validate_documentation_card import validate

START = "<!-- FSA:DOCUMENTATION-CARD:START -->"
END = "<!-- FSA:DOCUMENTATION-CARD:END -->"


def markdown_text(value: object) -> str:
    text = str(value).lower() if isinstance(value, bool) else str(value)
    text = html.escape(text, quote=False)
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|>])", r"\\\1", text).replace("\r", " ").replace("\n", " ")


def render_card(card: dict) -> str:
    validate(card)
    if card["presentation"]["format"] != "markdown":
        raise ValueError("the offline renderer currently supports Markdown cards only")
    lines = [
        f"# {markdown_text(card['title'])}",
        "",
        markdown_text(card["summary"]),
        "",
        "| Fact | Value | Evidence |",
        "|---|---|---|",
    ]
    for fact in card["facts"]:
        lines.append(
            f"| {markdown_text(fact['key'])} | {markdown_text(fact['value'])} | "
            f"{markdown_text(fact['evidence_class'])} |"
        )
    lines.extend([
        "",
        f"Source: {markdown_text(card['source']['repository'])} "
        f"at commit `{card['source']['revision']}` "
        f"(collected {markdown_text(card['source']['collected_at'])}).",
        "",
        f"Generator contract: `{card['schema_version']}`; preview only, not published.",
    ])
    return "\n".join(lines) + "\n"


def render_readme_preview(readme: str, card_markdown: str) -> str:
    if readme.count(START) != 1 or readme.count(END) != 1:
        raise ValueError("README template must contain exactly one managed-region start and end marker")
    start = readme.index(START)
    end = readme.index(END)
    if end <= start:
        raise ValueError("README managed-region markers are out of order")
    after_start = start + len(START)
    return readme[:after_start] + "\n\n" + card_markdown.rstrip() + "\n\n" + readme[end:]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("card", type=Path, help="documentation-card JSON input")
    parser.add_argument("--readme-template", type=Path, help="optional README template containing the FSA managed-region markers")
    parser.add_argument("--output", type=Path, help="write output to a separate file; otherwise print to stdout")
    args = parser.parse_args()
    try:
        card = json.loads(args.card.read_text(encoding="utf-8"))
        markdown = render_card(card)
        if args.output and args.output.resolve() == args.card.resolve():
            raise ValueError("output must not overwrite the card input")
        if args.readme_template:
            if args.output is None:
                raise ValueError("--output is required with --readme-template so the source README is never overwritten")
            if args.output.resolve() == args.readme_template.resolve():
                raise ValueError("output must be a separate path from the README template")
            markdown = render_readme_preview(args.readme_template.read_text(encoding="utf-8"), markdown)
        if args.output:
            args.output.write_text(markdown, encoding="utf-8")
        else:
            sys.stdout.write(markdown)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"cannot render documentation card: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
