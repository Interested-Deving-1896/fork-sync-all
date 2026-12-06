#!/usr/bin/env python3
"""Offline, bounded API-key and credential redaction primitives for FSA."""
from __future__ import annotations

import json
import os
import re
from typing import Any, Mapping

VERSION = "1.0.0"
SECRET_NAME = re.compile(
    r"(?:token|secret|password|passwd|api[_-]?key|private[_-]?key|authorization|credential|cookie|client[_-]?secret)",
    re.I,
)
PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("authorization-header", re.compile(r"(?i)(authorization\\s*[:=]\\s*)(?:bearer|token|basic)\\s+[^\\s,;]+"), r"\\1[REDACTED]"),
    ("github-token", re.compile(r"(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})"), "[REDACTED]"),
    ("gitlab-token", re.compile(r"glpat-[A-Za-z0-9_-]{12,}"), "[REDACTED]"),
    ("slack-token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"), "[REDACTED]"),
    ("aws-access-key", re.compile(r"\\bAKIA[0-9A-Z]{16}\\b"), "[REDACTED]"),
    ("jwt", re.compile(r"\\beyJ[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}\\b"), "[REDACTED]"),
    ("private-key", re.compile(r"(?s)-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED]"),
    ("credential-url", re.compile(r"(https?://)[^/@\\s:]+:[^/@\\s]+@"), r"\\1[REDACTED]@"),
    ("secret-assignment", re.compile(r"(?i)((?:token|secret|password|passwd|api[_-]?key|private[_-]?key|client[_-]?secret)\\s*[:=]\\s*)['\\"]?[^\\s,;'\\"]+"), r"\\1[REDACTED]"),
    ("signed-url-parameter", re.compile(r"(?i)([?&](?:X-Amz-Signature|X-Amz-Credential|X-Amz-Security-Token|sig|signature|access_token|token|key)=)[^&#\\s]+"), r"\\1[REDACTED]"),
)

class RedactionError(ValueError):
    """Raised when the input cannot be safely processed."""

class Redactor:
    def __init__(self, environment: Mapping[str, str] | None = None,
                 max_input_bytes: int = 2 * 1024 * 1024,
                 safe_mode: bool = False,
                 custom_patterns: list[dict[str, str]] | None = None,
                 secret_name_regex: str | None = None) -> None:
        if max_input_bytes < 1:
            raise ValueError("max_input_bytes must be positive")
        self.max_input_bytes = max_input_bytes
        self.safe_mode = safe_mode
        self._replacement = "[OMITTED]" if safe_mode else "[REDACTED]"
        self.secret_name = re.compile(secret_name_regex) if secret_name_regex else SECRET_NAME
        self.patterns = list(PATTERNS)
        for item in custom_patterns or []:
            name = str(item["name"])
            pattern = re.compile(str(item["regex"]))
            replacement = str(item.get("replacement", "[REDACTED]"))
            self.patterns.append((name, pattern, replacement))
        self._counts = {name: 0 for name, _, _ in self.patterns}
        self._counts["environment-secret-values"] = 0
        env = environment or {}
        self._values = sorted(
            {value for name, value in env.items()
             if self.secret_name.search(name) and isinstance(value, str) and len(value) >= 6},
            key=len, reverse=True,
        )
        self.secret_environment_values_registered = len(self._values)
        self._input_bytes = 0
        self._truncated = False

    def _check_size(self, text: str) -> None:
        size = len(text.encode("utf-8", errors="replace"))
        self._input_bytes += size
        if self._input_bytes > self.max_input_bytes:
            self._truncated = True
            raise RedactionError("input exceeds configured redaction size limit; content omitted")

    def text(self, value: str) -> str:
        if not isinstance(value, str):
            raise TypeError("redactor.text expects a string")
        self._check_size(value)
        result = value
        for secret in self._values:
            count = result.count(secret)
            if count:
                result = result.replace(secret, self._replacement)
                self._counts["environment-secret-values"] += count
        for name, pattern, replacement in self.patterns:
            result, count = pattern.subn(replacement.replace("[REDACTED]", self._replacement), result)
            self._counts[name] += count
        return result

    def structured(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.structured(item) for item in value]
        if isinstance(value, tuple):
            return [self.structured(item) for item in value]
        if isinstance(value, dict):
            safe: dict[str, Any] = {}
            for key, item in value.items():
                name = str(key)
                safe_name = self.text(name)
                if self.secret_name.search(name):
                    safe[safe_name] = self._replacement
                    self._counts["secret-named-fields"] = self._counts.get("secret-named-fields", 0) + 1
                else:
                    safe[safe_name] = self.structured(item)
            return safe
        if value is None or isinstance(value, (bool, int, float)):
            return value
        return self.text(str(value))

    def report(self) -> dict[str, Any]:
        return {
            "scanner_version": VERSION,
            "coverage": "partial" if self._truncated else "bounded-pattern-and-field-scan",
            "complete_absence_claim": False,
            "redacted_count": sum(self._counts.values()),
            "redacted": sum(self._counts.values()),
            "counts": dict(sorted(self._counts.items())),
            "secret_environment_values_registered": self.secret_environment_values_registered,
            "rule_counts": dict(sorted(self._counts.items())),
            "input_bytes_scanned": self._input_bytes,
            "safe_mode": self.safe_mode,
            "limitations": [
                "Pattern and field-name detection cannot prove that arbitrary content contains no secrets.",
                "Encoded, encrypted, split, proprietary, or unknown credential formats may not be detected.",
            ],
        }

def redact(value: Any, environment: Mapping[str, str] | None = None,
           max_input_bytes: int = 2 * 1024 * 1024,
           safe_mode: bool = False) -> tuple[Any, dict[str, Any]]:
    """Return a sanitized derivative and a coverage-qualified report."""
    engine = Redactor(environment, max_input_bytes, safe_mode)
    try:
        safe = engine.structured(value)
    except RedactionError:
        # Fail closed: never return the original value after a bounded scan fails.
        safe = "[OMITTED: redaction coverage limit exceeded]"
    return safe, engine.report()

def main() -> int:
    import argparse
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--safe-mode", action="store_true")
    parser.add_argument("--max-input-bytes", type=int, default=2 * 1024 * 1024)
    args = parser.parse_args()
    try:
        if args.max_input_bytes < 1:
            raise RedactionError("max-input-bytes must be positive")

        # Bound acquisition and parsing, not just the later redaction traversal.
        raw = sys.stdin.buffer.read(args.max_input_bytes + 1)
        if len(raw) > args.max_input_bytes:
            raise RedactionError("input exceeds configured redaction size limit; content omitted")
        payload = json.loads(raw.decode("utf-8"))

        # Only retain environment entries whose names indicate credentials.
        # Values remain in memory for matching and are never included in reports.
        environment = {
            name: value for name, value in os.environ.items()
            if SECRET_NAME.search(name) and isinstance(value, str) and len(value) >= 6
        }
        safe, report = redact(
            payload,
            environment=environment,
            max_input_bytes=args.max_input_bytes,
            safe_mode=args.safe_mode,
        )
        print(json.dumps({"redacted": safe, "report": report}, indent=2, sort_keys=True))
    except (json.JSONDecodeError, RedactionError, UnicodeDecodeError, ValueError, TypeError):
        # Do not echo malformed input or exception text; either may contain secrets.
        print('{"error":"input rejected without echoing source content"}', file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
