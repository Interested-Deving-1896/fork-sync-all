#!/usr/bin/env python3
"""Read-only README/documentation audit and review-plan orchestrator.

Delegates validation to the existing README subsystem and emits a structured
report. It never rewrites documentation or performs provider/network operations.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Iterable

SCHEMA_VERSION = "1.0"
DOC_SUFFIXES = {".md", ".mdx", ".rst", ".adoc"}
CORE_DOCS = ("README.md",)


def git_output(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True,
        text=False, timeout=30,
    )
    return result.stdout.decode("utf-8", "surrogateescape")


def tracked_paths(root: Path) -> list[str]:
    raw = git_output(root, "ls-files", "-z")
    return [item.decode("utf-8", "surrogateescape") for item in raw.encode("utf-8", "surrogateescape").split(b"\0") if item]


def run_local_check(root: Path, relative_script: str, *args: str) -> dict:
    script = root / relative_script
    if not script.is_file():
        return {"name": relative_script, "status": "unavailable", "exit_code": None}
    try:
        result = subprocess.run(
            [sys.executable, str(script), *args], cwd=root, capture_output=True,
            text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"name": relative_script, "status": "error", "exit_code": None, "detail": str(exc)}
    return {
        "name": relative_script,
        "status": "passed" if result.returncode == 0 else "failed",
        "exit_code": result.returncode,
        "detail": (result.stdout + result.stderr).strip()[:2000],
    }


def build_report(root: Path, paths: Iterable[str], revision: str, checks: list[dict]) -> dict:
    paths = sorted(set(paths))
    docs = [path for path in paths if Path(path).suffix.lower() in DOC_SUFFIXES]
    findings: list[dict] = []
    for required in CORE_DOCS:
        if required not in paths:
            findings.append({"code": "REQUIRED_DOCUMENT_MISSING", "severity": "error", "path": required,
                             "message": "Required top-level README is not tracked."})
    if not any(path.startswith("DOCS/") and path.endswith(".md") for path in docs):
        findings.append({"code": "DOCS_DIRECTORY_EMPTY_OR_MISSING", "severity": "warning", "path": "DOCS/",
                         "message": "No tracked Markdown documentation was found under DOCS/."})
    for check in checks:
        if check["status"] != "passed":
            findings.append({"code": "LOCAL_VALIDATOR_" + check["status"].upper(), "severity": "warning",
                             "path": check["name"], "message": check.get("detail") or "Local validator did not pass."})
    findings.sort(key=lambda item: (item["severity"], item["path"], item["code"]))
    return {
        "schema_version": SCHEMA_VERSION,
        "repository_revision": revision or "unknown",
        "mode": "audit",
        "status": "review_required" if findings else "clear_within_scope",
        "coverage": {
            "status": "complete_for_git_index_scope",
            "tracked_paths_seen": len(paths),
            "documentation_files_seen": len(docs),
            "limitations": [
                "Only Git-tracked files in the supplied working copy are inventoried.",
                "Untracked/ignored files, remote repository state, generated rendered sites and external links are not checked.",
                "A passing local validator is not proof of documentation correctness or runtime feature behavior.",
            ],
        },
        "documents": docs,
        "checks": checks,
        "findings": findings,
        "actions": [
            {"action": "review_finding", "path": item["path"], "finding_code": item["code"]}
            for item in findings
        ],
        "execution": {"network_accessed": False, "repository_content_mutated": False, "report_file_written": False, "provider_write": False},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        paths = tracked_paths(root)
        revision = git_output(root, "rev-parse", "HEAD").strip()
        checks = [
            run_local_check(root, "scripts/readme-subsystem.py", "validate", "--root", str(root)),
            run_local_check(root, "scripts/readme-subsystem.py", "lock", "--root", str(root), "--check"),
            run_local_check(root, "scripts/repair-readme-structure.py", "README.md", "--check"),
        ]
        report = build_report(root, paths, revision, checks)
        report["execution"]["report_file_written"] = bool(args.output)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"readme-refresh-engine: audit failed: {exc}", file=sys.stderr)
        return 2
    return 0 if report["status"] == "clear_within_scope" else 1


if __name__ == "__main__":
    raise SystemExit(main())
