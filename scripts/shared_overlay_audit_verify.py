#!/usr/bin/env python3
"""Verify the SHA-256 integrity digest on a shared-overlay audit JSON record.

This checks accidental/tampering integrity only. It does not authenticate who
created the record or prove that its GitHub observations were truthful.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import sys
from pathlib import Path
from typing import Any


class VerificationError(ValueError):
    pass


def verify_record(record: Any) -> str:
    if not isinstance(record, dict):
        raise VerificationError("audit record must be a JSON object")
    if record.get("schema_version") != 1:
        raise VerificationError("unsupported or missing audit schema_version")
    supplied = record.get("record_sha256")
    if not isinstance(supplied, str) or not re.fullmatch(r"[0-9a-f]{64}", supplied):
        raise VerificationError("record_sha256 must be 64 lowercase hexadecimal characters")
    unsigned = dict(record)
    del unsigned["record_sha256"]
    canonical = json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("utf-8")
    actual = hashlib.sha256(canonical).hexdigest()
    if not hmac.compare_digest(actual, supplied):
        raise VerificationError("audit record SHA-256 digest mismatch")
    return actual


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, help="path to a shared-overlay audit JSON record")
    args = parser.parse_args()
    try:
        with args.record.open("r", encoding="utf-8") as stream:
            record = json.load(stream)
        digest = verify_record(record)
    except (OSError, json.JSONDecodeError, VerificationError) as exc:
        print(json.dumps({"verified": False, "error": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps({"verified": True, "record_sha256": digest}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
