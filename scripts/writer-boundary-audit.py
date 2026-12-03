#!/usr/bin/env python3
"""Produce a deterministic, read-only inventory of likely mutation call sites.

This is a candidate-discovery aid, not an authorization decision or proof of
complete writer coverage. It performs no network access and never executes
repository code.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0.0"
SCAN_ROOTS = (".github/workflows", ".github/actions", "scripts", "fsa-api")
SUPPORTED_SUFFIXES = {".sh", ".bash", ".py", ".go", ".js", ".jsx", ".ts", ".tsx", ".yml", ".yaml"}
SKIP_DIRS = {".git", "node_modules", "vendor", "__pycache__", ".venv"}

# Labels intentionally describe syntax candidates, not verified provider writes.
PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("git_push_or_ref_write", re.compile(r"\bgit\s+(?:push|update-ref|tag\s+-[af])\b")),
    ("github_workflow_dispatch", re.compile(r"\bgh\s+workflow\s+run\b")),
    ("provider_http_mutation", re.compile(
        r"(?:curl\b[^\n]*(?:-X|--request)\s*(?:POST|PUT|PATCH|DELETE)\b|"
        r"--method\s+(?:POST|PUT|PATCH|DELETE)\b|"
        r"\brequests\.(?:post|put|patch|delete)\s*\(|"
        r"\bhttp\.NewRequest\s*\(\s*['\"](?:POST|PUT|PATCH|DELETE)['\"]|"
        r"\bfetch\s*\([^,\n]+,\s*\{[^}\n]*method\s*:\s*['\"](?:POST|PUT|PATCH|DELETE)['\"])"
    , re.IGNORECASE)),
    ("provider_api_write_call", re.compile(
        r"\b(?:create|update|delete|merge|approve|dispatch|cancel|retry|protect|unprotect)"
        r"_[a-z0-9_]*(?:repo|repository|branch|ref|file|variable|secret|setting|pipeline|workflow|project|release|deployment)"
        r"[a-z0-9_]*\s*\(", re.IGNORECASE)),
    ("workflow_event_or_dispatch", re.compile(
        r"\b(?:workflow_dispatch|repository_dispatch|workflow_run|pipeline_trigger)\b")),
)

def _revision(root: Path, supplied: str | None) -> str:
    if supplied:
        return supplied
    try:
        return subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True, timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"

def _files(root: Path, roots: tuple[str, ...]) -> tuple[list[Path], list[str]]:
    found: list[Path] = []
    missing: list[str] = []
    for relative in roots:
        base = root / relative
        if not base.exists():
            missing.append(relative)
            continue
        if base.is_file():
            candidates = [base]
        else:
            candidates = sorted(base.rglob("*"))
        for path in candidates:
            if not path.is_file() or any(part in SKIP_DIRS for part in path.relative_to(root).parts):
                continue
            if path.suffix.lower() in SUPPORTED_SUFFIXES:
                found.append(path)
    return sorted(set(found)), missing

TRIGGER_PATTERN = re.compile(r"^\\s{0,8}(workflow_dispatch|repository_dispatch|workflow_run|schedule|push|release|workflow_call)\\s*:", re.IGNORECASE)

def build_report(root: Path, revision: str | None = None) -> dict[str, Any]:
    root = root.resolve()
    paths, missing_roots = _files(root, SCAN_ROOTS)
    candidates: list[dict[str, Any]] = []
    trigger_hints: list[dict[str, Any]] = []
    for path in paths:
        relative = path.relative_to(root).as_posix()
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for number, line in enumerate(lines, 1):
            if relative.startswith(".github/workflows/"):
                trigger_match = TRIGGER_PATTERN.search(line)
                if trigger_match:
                    trigger_hints.append({
                        "path": relative,
                        "line": number,
                        "trigger": trigger_match.group(1).lower(),
                    })
            for label, pattern in PATTERNS:
                if pattern.search(line):
                    candidates.append({
                        "path": relative,
                        "line": number,
                        "candidate_class": label,
                        "review_status": "unreviewed",
                    })
    candidates.sort(key=lambda item: (item["path"], item["line"], item["candidate_class"]))
    trigger_hints.sort(key=lambda item: (item["path"], item["line"], item["trigger"]))
    candidate_class_counts = {label: sum(1 for item in candidates if item["candidate_class"] == label)
                              for label, _ in PATTERNS}
    return {
        "schema_version": SCHEMA_VERSION,
        "source_revision": _revision(root, revision),
        "scan_roots": list(SCAN_ROOTS),
        "missing_scan_roots": missing_roots,
        "files_examined": len(paths),
        "candidate_count": len(candidates),
        "candidate_class_counts": candidate_class_counts,
        "trigger_hints": trigger_hints,
        "trigger_hint_count": len(trigger_hints),
        "inventory_complete": False,
        "coverage_status": "candidate_discovery_only",
        "candidates": candidates,
        "limitations": [
            "Static pattern matching can miss aliases, wrappers, generated code, dynamic dispatch, reflection, and indirect provider SDK calls.",
            "Only supported file extensions under the declared scan roots are examined.",
            "Workflow expressions, composite actions fetched from external repositories, reusable workflows outside these roots, and runtime-generated commands may not be resolved.",
            "A candidate is not proof that a mutation executes; absence of a candidate is not proof that a writer is absent.",
            "This report does not inspect credentials, call providers, authorize operations, or execute mutations.",
            "Human review and caller/callee tracing are required before a writer can be classified as gate-integrated.",
        ],
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Repository root to scan")
    parser.add_argument("--revision", help="Exact source revision; otherwise read from git")
    parser.add_argument("--output", help="Write JSON report to this path")
    args = parser.parse_args()
    root = Path(args.root)
    if not root.is_dir():
        print(f"writer-boundary-audit: repository root is not a directory: {root}", file=sys.stderr)
        return 2
    report = build_report(root, args.revision)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        try:
            Path(args.output).write_text(rendered, encoding="utf-8")
        except OSError as exc:
            print(f"writer-boundary-audit: cannot write report: {exc}", file=sys.stderr)
            return 2
    else:
        sys.stdout.write(rendered)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
