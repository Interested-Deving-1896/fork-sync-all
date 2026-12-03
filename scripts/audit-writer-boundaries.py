#!/usr/bin/env python3
"""Build a conservative, read-only inventory of likely mutation primitives.

This is a lexical discovery aid, not a complete call graph, authorization
proof, or assertion that a discovered command is reachable. Unknown/dynamic
writers remain possible; inventory_complete is therefore always false.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

DEFAULT_EXCLUDED_DIRS = {
    ".git", ".venv", "venv", "node_modules", "vendor", "dist", "build",
    "__pycache__", ".pytest_cache",
}
TEXT_SUFFIXES = {
    ".sh", ".bash", ".py", ".go", ".yml", ".yaml", ".js", ".ts", ".tsx",
    ".jsx", ".json", ".toml", ".ini", ".cfg",
}
SPECIAL_NAMES = {".gitlab-ci.yml", "Dockerfile", "Makefile"}

# Each expression is intentionally broad. A finding is a review lead, not
# proof that a provider mutation occurs.
RULES = [
    ("git-push", "git", re.compile(r"\bgit\s+push\b", re.I)),
    ("github-cli-write", "github", re.compile(
        r"\bgh\s+api\b[^\n]*(?:\s-X\s*(?:POST|PUT|PATCH|DELETE)\b|"
        r"\s--method\s+(?:POST|PUT|PATCH|DELETE)\b)", re.I)),
    ("gitlab-cli-write", "gitlab", re.compile(
        r"\bglab\s+api\b[^\n]*(?:\s-X\s*(?:POST|PUT|PATCH|DELETE)\b|"
        r"\s--method\s+(?:POST|PUT|PATCH|DELETE)\b)", re.I)),
    ("curl-write", "http", re.compile(
        r"\bcurl\b[^\n]*(?:\s-X\s*(?:POST|PUT|PATCH|DELETE)\b|"
        r"\s--request\s+(?:POST|PUT|PATCH|DELETE)\b|"
        r"\s--data(?:-raw|-binary)?(?:=|\s))", re.I)),
    ("python-http-client-write", "http", re.compile(
        r"\b(?:requests|httpx)\.(?:post|put|patch|delete)\s*\(", re.I)),
    ("python-urllib-write", "http", re.compile(
        r"\burlopen\s*\(\s*Request\b|\bRequest\s*\([^)]*method\s*=\s*"
        r"[\"'](?:POST|PUT|PATCH|DELETE)[\"']", re.I)),
    ("provider-sdk-write", "provider-sdk", re.compile(
        r"\.(?:create|update|delete|edit|dispatch|push|merge|"
        r"create_pipeline|create_deployment)\s*\(", re.I)),
    ("provider-endpoint-write", "provider-api", re.compile(
        r"/(?:actions/workflows/[^\"'\s]+/dispatches|"
        r"projects/[^\"'\s]+/pipeline|pipelines|deployments|"
        r"contents/[^\"'\s]+)", re.I)),
]

def git_value(root: Path, *args: str) -> str | None:
    try:
        return subprocess.check_output(
            ["git", "-C", str(root), *args],
            text=True, stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None

def eligible(path: Path, root: Path) -> bool:
    rel = path.relative_to(root)
    if any(part in DEFAULT_EXCLUDED_DIRS for part in rel.parts):
        return False
    return path.name in SPECIAL_NAMES or path.suffix.lower() in TEXT_SUFFIXES

def scan(root: Path) -> dict:
    root = root.resolve()
    revision = git_value(root, "rev-parse", "HEAD")
    findings = []
    scanned_files = 0
    for base, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in DEFAULT_EXCLUDED_DIRS)
        for name in sorted(files):
            path = Path(base) / name
            if not eligible(path, root):
                continue
            try:
                raw = path.read_bytes()
                text = raw.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            scanned_files += 1
            blob_sha = git_value(root, "hash-object", str(path))
            content_sha256 = hashlib.sha256(raw).hexdigest()
            for line_number, line in enumerate(text.splitlines(), 1):
                for rule_id, provider, pattern in RULES:
                    if pattern.search(line):
                        findings.append({
                            "path": path.relative_to(root).as_posix(),
                            "line": line_number,
                            "rule": rule_id,
                            "provider_hint": provider,
                            "source_blob_sha": blob_sha,
                            "content_sha256": content_sha256,
                            "excerpt": line.strip()[:240],
                            "reachability": "unresolved",
                            "authorization_coverage": "unverified",
                            "readback_verification": "unverified",
                        })
    findings.sort(key=lambda item: (
        item["path"], item["line"], item["rule"]
    ))
    return {
        "schema_version": "writer-candidate-inventory-v1",
        "repository_revision": revision,
        "scanned_file_count": scanned_files,
        "finding_count": len(findings),
        "findings": findings,
        "inventory_complete": False,
        "authorization_conclusion": "none",
        "limitations": [
            "Lexical matching only; no control-flow, call-graph, reachability, or data-flow analysis.",
            "Dynamic code, generated commands, aliases, indirect SDK calls, shell expansions, and remote reusable workflows may be missed.",
            "The scan excludes .git, virtual environments, vendor, node_modules, build, dist, and Python cache directories.",
            "A match is a review lead, not proof of a reachable mutation; absence of a match is not proof of no writer.",
            "This report does not establish authorization, writer coverage, provider acceptance, or independent read-back.",
        ],
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args()
    report = scan(args.root)
    if args.format == "json":
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"revision: {report['repository_revision'] or 'unavailable'}")
        print(f"files scanned: {report['scanned_file_count']}")
        print(f"candidate findings: {report['finding_count']}")
        print("inventory complete: no (static lexical scan only)")
        for item in report["findings"]:
            print(f"{item['path']}:{item['line']} [{item['rule']}] {item['excerpt']}")
        for limitation in report["limitations"]:
            print(f"limitation: {limitation}")
    # A discovery report is not a gate and never claims completeness.
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
