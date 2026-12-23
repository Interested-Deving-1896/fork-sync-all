#!/usr/bin/env python3
"""Read-only, offline scanner for known package-compromise indicators.

The scanner reads text files as data. It never imports, installs, builds, or
executes inspected packages and never makes network requests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ENGINE_VERSION = "0.1.0"
RULES = {
    "PYPI-PYMILVUS-2026-001": {
        "package": "pymilvus",
        "versions": {"3.0.6", "3.1.0rc122"},
        "hashes": {
            "cb09b05151f251c0daa552122b8e9a61922ff305102dc9ffdd46d9973daaed8d",
            "c85afda291f2f942f4d6972b7085cfd04837abcb6c377c01f8c2f8b5096d98ab",
            "cb2b3a5202adb4697b5ec2b85310af81c3b7a9b9d92d815ec238005eefe99fc3",
            "cf5bc9b43dd522ab3daa7034a44003d08ca86b3e5ac217dbd1afbe562c30f607",
            "4a15afd2e627763b22d9ccba980d8a48a32ed7169dad4df7148dab0f1e5b8bef",
        },
        "markers": {"Supply chain injection: pymilvus"},
        "network_iocs": {"131.162.125.176"},
        "advisory": "SNYK-PYTHON-PYMILVUS-24652750",
    }
}
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".tox"}
TEXT_SUFFIXES = {
    ".txt", ".lock", ".toml", ".cfg", ".ini", ".json", ".yaml", ".yml",
    ".md", ".py", ".sh", ".env", ".requirements", ".whl", ".gz", ".zip", ".tar",
}
PACKAGE_VERSION = re.compile(
    r"(?i)(?:pymilvus\s*(?:==|=|@\s*[^\s]+\s*==?\s*)|"
    r"name\s*=\s*['\"]pymilvus['\"].{0,300}?version\s*=\s*['\"])(3\.0\.6|3\.1\.0rc122)",
    re.IGNORECASE | re.DOTALL,
)
HEX_SHA256 = re.compile(r"(?i)\b[a-f0-9]{64}\b")


def iter_files(paths: list[Path]):
    for path in paths:
        if path.is_file():
            yield path
        elif path.is_dir():
            for item in sorted(path.rglob("*")):
                if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                    if item.suffix.lower() in TEXT_SUFFIXES or item.name in {
                        "requirements.txt", "Pipfile", "poetry.lock", "uv.lock",
                        "package-lock.json", "Dockerfile",
                    }:
                        yield item


def scan_file(path: Path) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return [{"rule_id": "SCAN-ERROR", "severity": "unknown",
                 "path": str(path), "line": 0, "evidence": str(exc)}]
    digest = hashlib.sha256(raw).hexdigest()
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    rule = RULES["PYPI-PYMILVUS-2026-001"]

    if digest in rule["hashes"]:
        findings.append({
            "rule_id": "PYPI-PYMILVUS-2026-001", "severity": "critical",
            "path": str(path), "line": 0, "evidence": "file SHA-256 matches a reported compromised artifact",
            "sha256": digest, "advisory": rule["advisory"],
        })

    for match in PACKAGE_VERSION.finditer(text):
        number = text.count("\n", 0, match.start()) + 1
        findings.append({
                "rule_id": "PYPI-PYMILVUS-2026-001", "severity": "critical",
                "path": str(path), "line": number,
                "evidence": "pymilvus compromised version reference",
                "advisory": rule["advisory"],
            })

    for number, line in enumerate(lines, 1):
        if any(marker.casefold() in line.casefold() for marker in rule["markers"]):
            findings.append({
                "rule_id": "PYPI-PYMILVUS-2026-001", "severity": "critical",
                "path": str(path), "line": number,
                "evidence": "known malicious payload marker",
                "advisory": rule["advisory"],
            })
        if any(ioc in line for ioc in rule["network_iocs"]):
            findings.append({
                "rule_id": "PYPI-PYMILVUS-2026-001", "severity": "critical",
                "path": str(path), "line": number,
                "evidence": "known command-and-control IP indicator",
                "advisory": rule["advisory"],
            })
        for match in HEX_SHA256.findall(line):
            if match.lower() in rule["hashes"] and match.lower() != digest:
                findings.append({
                    "rule_id": "PYPI-PYMILVUS-2026-001", "severity": "high",
                    "path": str(path), "line": number,
                    "evidence": "reported compromised artifact hash reference",
                    "sha256": match.lower(), "advisory": rule["advisory"],
                })
    return findings


def audit(paths: list[Path]) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    scanned: list[str] = []
    seen: set[str] = set()
    for path in iter_files(paths):
        resolved = str(path)
        if resolved in seen:
            continue
        seen.add(resolved)
        scanned.append(resolved)
        findings.extend(scan_file(path))
    return {
        "schema_version": 1,
        "engine": "agnostic-supply-chain-threat-audit",
        "engine_version": ENGINE_VERSION,
        "mode": "offline-read-only",
        "execution_enabled": False,
        "network_access_enabled": False,
        "packages_installed_or_imported": False,
        "scanned_files": len(scanned),
        "findings_count": len(findings),
        "status": "attention_required" if findings else "no_known_ioc_detected",
        "scanned_paths": scanned,
        "findings": findings,
        "limitations": [
            "A clean scan does not prove a dependency or host is uncompromised.",
            "Only the included PyMilvus incident indicators are currently implemented.",
            "Dynamic package resolution, artifact provenance, provider settings, CI logs, mirrors, and runtime telemetry require separate collectors.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="files or directories to inspect")
    parser.add_argument("--output", type=Path, help="write JSON report to this path")
    args = parser.parse_args(argv)
    report = audit(args.paths)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if report["findings_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
