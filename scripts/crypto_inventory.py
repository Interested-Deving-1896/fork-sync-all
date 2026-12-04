#!/usr/bin/env python3
"""Read-only static cryptographic-reference inventory for tracked Git text files.

The report contains identifiers and locations only. It never emits source-line
contents or key material, accesses the network, loads credentials, or infers runtime use.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Iterable

SCHEMA_VERSION = "1.0"
MAX_FILE_BYTES = 1_048_576
TEXT_SUFFIXES = {
    ".c", ".cc", ".cfg", ".cmake", ".conf", ".cpp", ".cs", ".go", ".gradle",
    ".h", ".hpp", ".ini", ".java", ".js", ".json", ".kt", ".kts", ".md",
    ".mk", ".nix", ".php", ".plist", ".policy", ".properties", ".py", ".rb",
    ".rs", ".sh", ".service", ".swift", ".toml", ".txt", ".xml", ".yaml", ".yml",
}
SENSITIVE_PARTS = {
    ".git", ".secrets", "secrets", "private", "private-keys", "private_keys",
    "certs-private", "certs", "certificates", "keys", "key-material", "key_material",
    "credential", "credentials", "node_modules", ".venv", "vendor",
}
SENSITIVE_SUFFIXES = {
    ".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".der", ".crt",
    ".cer", ".asc", ".gpg", ".age", ".kdbx", ".jceks",
}
PATTERNS = (
    ("ML-KEM", r"(?i)\b(?:ML[-_ ]?KEM(?:[-_ ]?(?:512|768|1024))?|Kyber(?:512|768|1024)?)\b"),
    ("ML-DSA", r"(?i)\b(?:ML[-_ ]?DSA(?:[-_ ]?(?:44|65|87))?|Dilithium(?:2|3|5)?)\b"),
    ("SLH-DSA", r"(?i)\b(?:SLH[-_ ]?DSA|SPHINCS\+?)\b"),
    ("RSA", r"(?i)\bRSA(?:[-_ ]?(?:2048|3072|4096|8192))?\b"),
    ("ECDSA", r"(?i)\bECDSA\b"),
    ("Ed25519", r"(?i)\bEd25519\b"),
    ("Ed448", r"(?i)\bEd448\b"),
    ("X25519", r"(?i)\bX25519\b"),
    ("X448", r"(?i)\bX448\b"),
    ("AES-GCM", r"(?i)\bAES[-_ ]?(?:128|192|256)?[-_ ]?GCM\b"),
    ("AES-XTS", r"(?i)\bAES[-_ ]?(?:128|256)?[-_ ]?XTS\b"),
    ("ChaCha20-Poly1305", r"(?i)\bChaCha20[-_ ]?Poly1305\b"),
    ("SHA-1", r"(?i)\bSHA[-_ ]?1\b"),
    ("SHA-2", r"(?i)\bSHA[-_ ]?(?:224|256|384|512)\b"),
    ("SHA-3", r"(?i)\bSHA3[-_ ]?(?:224|256|384|512)\b"),
    ("BLAKE2", r"(?i)\bBLAKE2[bs]?\b"),
    ("TLS-1.2", r"(?i)\bTLS(?:v|[-_ ])?1[.]2\b"),
    ("TLS-1.3", r"(?i)\bTLS(?:v|[-_ ])?1[.]3\b"),
    ("SSH", r"(?i)\bOpenSSH\b|\bssh[-_]?(?:rsa|ed25519|ecdsa)\b"),
)
COMPILED = tuple((name, re.compile(pattern)) for name, pattern in PATTERNS)


def _is_sensitive(path: PurePosixPath) -> bool:
    parts = {part.lower() for part in path.parts}
    name = path.name.lower()
    sensitive_name = name.startswith((
        "secret.", "secret_", "secret-", "credential.", "credentials.",
        "private.", "private_", "private-", "id_rsa", "id_ed25519", "id_ecdsa",
    ))
    return (
        bool(parts & SENSITIVE_PARTS)
        or path.suffix.lower() in SENSITIVE_SUFFIXES
        or sensitive_name
    )


def _has_symlink_component(root: Path, relative: PurePosixPath) -> bool:
    current = root
    for part in relative.parts:
        current = current / part
        try:
            if current.is_symlink():
                return True
        except OSError:
            return True
    return False


def _tracked_paths(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"],
        check=True, capture_output=True, timeout=30,
    )
    return [item.decode("utf-8", "surrogateescape") for item in result.stdout.split(b"\0") if item]


def _revision(root: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True, timeout=10,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def build_inventory(root: Path, tracked_paths: Iterable[str], revision: str = "unknown") -> dict:
    root = root.resolve()
    findings: list[dict] = []
    skipped: list[dict] = []
    scanned = 0
    path_count = 0
    for raw_path in sorted(set(tracked_paths)):
        path_count += 1
        rel = PurePosixPath(raw_path)
        if rel.is_absolute() or ".." in rel.parts:
            skipped.append({"path": raw_path, "reason": "unsafe-path"})
            continue
        if _is_sensitive(rel):
            skipped.append({"path": raw_path, "reason": "sensitive-path-excluded"})
            continue
        if rel.suffix.lower() not in TEXT_SUFFIXES:
            skipped.append({"path": raw_path, "reason": "non-text-extension"})
            continue
        if _has_symlink_component(root, rel):
            skipped.append({"path": raw_path, "reason": "symlink-component"})
            continue
        target = root.joinpath(*rel.parts)
        try:
            if target.is_symlink() or not target.is_file():
                skipped.append({"path": raw_path, "reason": "not-regular-file"})
                continue
            if target.stat().st_size > MAX_FILE_BYTES:
                skipped.append({"path": raw_path, "reason": "file-size-limit"})
                continue
            decoded = target.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            skipped.append({"path": raw_path, "reason": "unreadable-or-non-utf8"})
            continue
        scanned += 1
        for line_number, line in enumerate(decoded.splitlines(), start=1):
            for algorithm, regex in COMPILED:
                if regex.search(line):
                    findings.append({
                        "algorithm_or_protocol": algorithm,
                        "path": raw_path,
                        "line": line_number,
                        "evidence_type": "static-text-reference",
                    })
    findings.sort(key=lambda item: (item["path"], item["line"], item["algorithm_or_protocol"]))
    skipped.sort(key=lambda item: (item["path"], item["reason"]))
    return {
        "schema_version": SCHEMA_VERSION,
        "repository_revision": revision,
        "inventory_scope": "tracked-text-files-static-reference-scan",
        "coverage": {
            "status": "complete" if not skipped else "partial",
            "tracked_paths_seen": path_count,
            "text_files_scanned": scanned,
            "paths_skipped": len(skipped),
            "limitations": [
                "Static references do not prove runtime use, effective configuration, or deployment.",
                "Absence of a finding does not prove absence of cryptographic use.",
                "Sensitive paths are excluded; no key material or source-line contents are emitted.",
                "This inventory does not assess algorithm safety or perform cryptographic verification.",
            ],
        },
        "findings": findings,
        "skipped_paths": skipped,
        "execution": {
            "network_accessed": False,
            "repository_content_mutated": False,
            "report_file_written": False,
            "key_material_emitted": False,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Git repository root")
    parser.add_argument("--output", type=Path, help="Write JSON report to this path; stdout otherwise")
    args = parser.parse_args(argv)
    try:
        report = build_inventory(args.root, _tracked_paths(args.root), _revision(args.root))
        report["execution"]["report_file_written"] = bool(args.output)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"crypto-inventory: unable to enumerate tracked files: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
