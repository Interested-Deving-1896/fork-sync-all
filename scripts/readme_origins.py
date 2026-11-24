#!/usr/bin/env python3
"""Read-only extractor for links in a README's level-two Origins section.

These records preserve host, repository slug, and canonical URL only. They do
not infer relationship/build semantics and never authorize network or execution.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from urllib.parse import urlsplit

HOSTS = {
    "github.com": "github",
    "invent.kde.org": "kde",
    "gitlab.com": "gitlab",
}
LINK_RE = re.compile(r"https://(?:github\\.com|invent\\.kde\\.org|gitlab\\.com)/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", re.I)
GITLAB_ROUTE_SEGMENTS = {
    "issues", "merge_requests", "milestones", "snippets", "wikis",
    "commit", "commits", "tags", "branches", "releases", "pipelines",
    "jobs", "activity", "settings", "members",
}


def extract_readme_references(markdown: str, internal_owner: str = "Interested-Deving-1896",
                              external_only: bool = False) -> list[dict[str, str]]:
    """Extract deterministic repository references from only the ## Origins section."""
    lines = markdown.splitlines()
    in_section = False
    section_lines: list[str] = []
    for line in lines:
        if re.match(r"^##\s+Origins\s*$", line, re.I):
            in_section = True
            continue
        if in_section and re.match(r"^##\s+", line):
            break
        if in_section:
            section_lines.append(line)

    found: dict[tuple[str, str], dict[str, str]] = {}
    for match in LINK_RE.finditer("\n".join(section_lines)):
        raw_url = match.group(0).rstrip(".,;:!?)]}")
        parsed = urlsplit(raw_url)
        host = HOSTS.get((parsed.hostname or "").lower())
        parts = [part for part in parsed.path.strip("/").split("/") if part]
        if not host or len(parts) < 2 or any(part in {".", ".."} for part in parts):
            continue
        if host in {"github", "kde"}:
            # GitHub and KDE project namespaces are owner-or-group/repository.
            # Ignore a trailing tree/blob/etc. path if a README links to one.
            parts = parts[:2]
        else:
            # GitLab permits arbitrarily nested group paths. Strip a GitLab
            # UI route suffix (/-/tree/..., /issues, etc.) while preserving
            # every namespace component preceding the project route.
            route_index = next(
                (index for index, part in enumerate(parts[2:], start=2)
                 if part == "-" or part.casefold() in GITLAB_ROUTE_SEGMENTS),
                len(parts),
            )
            parts = parts[:route_index]
            if len(parts) < 2:
                continue
        slug = "/".join(parts)
        if host == "github" and parts[0].casefold() == internal_owner.casefold():
            host = "internal"
        if external_only and (host == "internal" or
                              (host == "gitlab" and parts[0].casefold() == "openos-project")):
            continue
        url = f"https://{parsed.hostname.lower()}/{slug}"
        key = (host, slug.casefold())
        found.setdefault(key, {"host": host, "slug": slug, "url": url})
    return sorted(found.values(), key=lambda item: (item["host"], item["slug"].casefold()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", default="Interested-Deving-1896")
    parser.add_argument("--external-only", action="store_true")
    parser.add_argument("--format", choices=("tsv", "json"), default="tsv")
    args = parser.parse_args()
    records = extract_readme_references(sys.stdin.read(), args.owner, args.external_only)
    if args.format == "json":
        print(json.dumps(records, indent=2))
    else:
        for item in records:
            print(f'{item["host"]}|{item["slug"]}|{item["url"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
