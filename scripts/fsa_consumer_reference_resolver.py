#!/usr/bin/env python3
"""Resolve statically visible local workflow, GitLab, shell and Python references.

This is an offline source-level graph aid. It never executes repository code,
fetches remote content, or claims runtime reachability/completeness.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import shlex
from pathlib import Path
from typing import Iterable

EXCLUDED_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules"}
MAX_FILE_BYTES = 2_000_000
GH_USES = re.compile(r"""\buses:\s*['"]?(\./\.github/workflows/[^\s'"#]+\.ya?ml)""")
GITLAB_LOCAL = re.compile(r"""(?m)^\s*(?:-\s*)?(?:local|file):\s*['"]?([^\s'"#]+\.ya?ml)""")
SHELL_SOURCE = re.compile(r"""(?m)(?:^|[;&|]\s*)(?:source|\.)\s+([^\n;|&]+)""")
DYNAMIC = re.compile(r"""\$\{|\$\(|\$[A-Za-z_][A-Za-z0-9_]*|\*|\x60|\beval\b""")
PYTHON_SUFFIXES = {".py"}


def _files(root: Path) -> Iterable[Path]:
    """Yield eligible paths, including symlinks so exclusions are reportable."""
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            yield path
            continue
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in EXCLUDED_DIRS for part in rel.parts):
            continue
        yield path


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _resolve(root: Path, source: Path, raw: str) -> tuple[str, str]:
    candidate = (source.parent / raw).resolve()
    try:
        rel = candidate.relative_to(root.resolve()).as_posix()
    except ValueError:
        return "outside_repository", raw
    if candidate.is_file():
        return "resolved", rel
    candidate = (root / raw).resolve()
    try:
        rel = candidate.relative_to(root.resolve()).as_posix()
    except ValueError:
        return "outside_repository", raw
    return ("resolved", rel) if candidate.is_file() else ("missing_local_target", rel)


def _python_refs(path: Path, content: str) -> list[tuple[str, str]]:
    try:
        tree = ast.parse(content, filename=str(path))
    except SyntaxError:
        return [("python_parse_error", "")]
    refs: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            refs.extend(("python_import", alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                refs.append(("python_relative_import", "." * node.level + (node.module or "")))
            elif node.module:
                refs.append(("python_import", node.module))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "__import__":
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                refs.append(("python_static_dynamic_import", node.args[0].value))
            else:
                refs.append(("python_dynamic_import", ""))
    return refs


def resolve(root: Path) -> dict:
    root = root.resolve()
    known: dict[str, Path] = {}
    oversized: list[str] = []
    unreadable: list[str] = []
    symlinks: list[str] = []
    for path in _files(root):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            symlinks.append(rel)
            continue
        try:
            size = path.stat().st_size
        except OSError:
            unreadable.append(rel)
            continue
        if size > MAX_FILE_BYTES:
            oversized.append(rel)
            continue
        known[rel] = path

    edges = []
    unresolved = []
    for rel, path in known.items():
        content = _read(path)
        if content is None:
            unreadable.append(rel)
            continue
        refs: list[tuple[str, str]] = []
        if rel.startswith(".github/workflows/") or path.suffix.lower() in {".yml", ".yaml"}:
            refs.extend(("github_local_workflow", m.group(1)) for m in GH_USES.finditer(content))
            if rel == ".gitlab-ci.yml" or rel.startswith(".gitlab/"):
                refs.extend(("gitlab_local_include", m.group(1)) for m in GITLAB_LOCAL.finditer(content))
        if path.suffix.lower() in {".sh", ".bash"}:
            for match in SHELL_SOURCE.finditer(content):
                expression = match.group(1).strip()
                try:
                    token = shlex.split(expression)[0]
                except (ValueError, IndexError):
                    token = ""
                refs.append(("shell_source_dynamic" if not token or DYNAMIC.search(token) else "shell_source", token or expression[:200]))
        if path.suffix.lower() in PYTHON_SUFFIXES:
            refs.extend(_python_refs(path, content))
        for kind, raw in refs:
            if kind == "python_parse_error":
                unresolved.append({"source": rel, "kind": kind, "reference": raw, "status": "unresolved"})
                continue
            if kind.startswith("python_"):
                module = raw.lstrip(".")
                if not module or kind == "python_dynamic_import":
                    unresolved.append({"source": rel, "kind": kind, "reference": raw, "status": "dynamic_or_external"})
                    continue
                parts = module.split(".")
                candidates = ["/".join(parts) + ".py", "/".join(parts) + "/__init__.py"]
                if kind == "python_relative_import":
                    base = Path(rel).parent
                    candidates = [(base / c).as_posix() for c in candidates]
                target = next((c for c in candidates if c in known), None)
                if target:
                    edges.append({"source": rel, "kind": kind, "target": target, "status": "resolved"})
                else:
                    unresolved.append({"source": rel, "kind": kind, "reference": raw, "status": "external_or_unresolved"})
                continue
            if kind == "shell_source_dynamic":
                unresolved.append({"source": rel, "kind": kind, "reference": raw, "status": "dynamic_or_unresolved"})
                continue
            status, target = _resolve(root, path, raw)
            record = {"source": rel, "kind": kind, "target": target, "status": status}
            (edges if status == "resolved" else unresolved).append(record)

    return {
        "resolver_version": "1.2.0",
        "status": "static_reference_resolution_not_runtime_call_graph",
        "root": ".",
        "files_considered": len(known),
        "oversized_files_excluded": oversized,
        "symlink_paths_excluded": symlinks,
        "resolved_edges": edges,
        "unresolved_references": unresolved,
        "unreadable_files": sorted(set(unreadable)),
        "limitations": [
            "Remote GitHub reusable workflows and remote, project, component or artifact includes are not fetched.",
            "GitLab include:project/ref semantics and YAML anchors/aliases are not fully interpreted.",
            "Shell variables, command substitution, eval, sourced files selected at runtime and control flow remain unresolved.",
            "Python package-relative semantics, namespace packages, import hooks and computed imports are only partially modeled.",
            "Symlink targets are not followed; symlinked files and directories may contain additional references.",
            "This graph records static references, not execution reachability, job conditions, authorization or side effects.",
            "Excluded, oversized, binary, unreadable, generated, submodule and provider-side files may contain additional references.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    result = resolve(Path(args.root))
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output == "-":
        print(rendered, end="")
    else:
        Path(args.output).write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
