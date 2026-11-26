#!/usr/bin/env python3
"""Read-only discovery, analysis, and reporting for tracked shell scripts."""
from __future__ import annotations
import argparse, json, os, shlex, subprocess, sys, tempfile
from collections import Counter
from pathlib import Path
from typing import Any

SHELL_SUFFIXES = {".sh", ".bash"}
SHELL_INTERPRETERS = {"sh", "bash", "dash", "ksh"}

def has_shell_shebang(first_line: str) -> bool:
    """Recognize shell interpreters without substring false positives."""
    if not first_line.startswith("#!"):
        return False
    try:
        tokens = shlex.split(first_line[2:].strip())
    except ValueError:
        return False
    if not tokens:
        return False
    interpreter = os.path.basename(tokens[0])
    if interpreter == "env":
        # Support the common portable forms: env bash and env -S bash -e.
        tokens = tokens[1:]
        while tokens and (tokens[0] == "-S" or tokens[0] == "--split-string"):
            tokens = tokens[1:]
        if not tokens:
            return False
        interpreter = os.path.basename(tokens[0])
    return interpreter in SHELL_INTERPRETERS

def discover_shell_files(root: Path) -> list[str]:
    result = subprocess.run(["git", "-C", str(root), "ls-files", "-z"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    paths = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        relative = os.fsdecode(raw)
        path = root / relative
        try:
            if path.is_symlink() or not path.is_file():
                continue
            matched = path.suffix.lower() in SHELL_SUFFIXES
            if not matched:
                with path.open("rb") as stream:
                    first = stream.readline(512).decode("utf-8", "replace").lower()
                matched = has_shell_shebang(first)
            if matched:
                paths.append(relative.replace(os.sep, "/"))
        except OSError:
            continue
    return sorted(paths, key=str.casefold)

def run_shellcheck(root: Path, files: list[str], executable: str,
                   severity: str, excludes: str | None):
    if not files:
        return [], 0, ""
    command = [executable, "-x", "-f", "json", "-S", severity]
    if excludes:
        command.extend(["-e", excludes])
    command.extend(files)
    result = subprocess.run(command, cwd=root, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    try:
        findings = json.loads(result.stdout or "[]")
        if not isinstance(findings, list):
            raise ValueError("ShellCheck JSON output was not an array")
    except (json.JSONDecodeError, ValueError) as error:
        detail = result.stderr.strip() or str(error)
        raise RuntimeError(f"could not parse ShellCheck output: {detail}") from error
    if result.returncode not in (0, 1):
        raise RuntimeError(f"ShellCheck exited {result.returncode}: {result.stderr.strip()}")
    return findings, result.returncode, result.stderr.strip()

def markdown_report(findings: list[dict[str, Any]], scanned: int) -> str:
    counts = Counter(str(item.get("level", "unknown")) for item in findings)
    lines = ["# ShellCheck Engine report", "",
        f"- Shell scripts scanned: **{scanned}**",
        f"- Findings: **{len(findings)}**",
        f"- Errors: **{counts.get('error', 0)}**",
        f"- Warnings: **{counts.get('warning', 0)}**",
        f"- Info: **{counts.get('info', 0)}**",
        f"- Style: **{counts.get('style', 0)}**", ""]
    if findings:
        lines += ["| File | Line | Rule | Severity | Finding |",
                  "|---|---:|---|---|---|"]
        for item in findings:
            file_name = str(item.get("file", "")).replace("|", "\\|")
            message = str(item.get("message", "")).replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {file_name} | {item.get('line', '')} | "
                f"SC{item.get('code', '')} | {item.get('level', 'unknown')} | {message} |")
    else:
        lines.append("No ShellCheck findings at the configured severity.")
    lines += ["", "This report is read-only. Findings are not auto-fixed; review each change for behavior and portability."]
    return "\n".join(lines) + "\n"

def write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n",
                dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
            temporary = stream.name
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--shellcheck", default="shellcheck")
    parser.add_argument("--severity", choices=("error", "warning", "info", "style"), default="warning")
    parser.add_argument("--exclude", default="")
    parser.add_argument("--json-report", type=Path, required=True)
    parser.add_argument("--markdown-report", type=Path, required=True)
    parser.add_argument("--fail-on-findings", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if not (root / ".git").exists() and not (root / ".git").is_file():
        parser.error(f"{root} is not a Git working tree")
    try:
        files = discover_shell_files(root)
        findings, _, stderr = run_shellcheck(root, files, args.shellcheck,
                                               args.severity, args.exclude or None)
        write_atomic(args.json_report, json.dumps({
            "schema_version": 1, "engine": "shellcheck",
            "severity_threshold": args.severity, "scanned_files": len(files),
            "finding_count": len(findings), "findings": findings
        }, indent=2) + "\n")
        report = markdown_report(findings, len(files))
        write_atomic(args.markdown_report, report)
        print(report, end="")
        if stderr:
            print(stderr, file=sys.stderr)
        return 1 if args.fail_on_findings and findings else 0
    except (OSError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"shellcheck-engine: {error}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
