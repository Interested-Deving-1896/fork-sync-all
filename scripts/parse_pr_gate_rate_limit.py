#!/usr/bin/env python3
"""Classify the PR Gate rate-limit response without treating unknown as quota exhaustion."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _integer(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def classify(http_status: str, curl_exit: int, payload: str, min_quota: int) -> dict[str, str]:
    unknown = {
        "healthy": "false",
        "reason": "api_unavailable",
        "quota_remaining": "unknown",
        "quota_reset": "unknown",
    }
    if curl_exit != 0 or http_status != "200":
        return unknown
    try:
        data = json.loads(payload)
        core = data["resources"]["core"]
        remaining = core["remaining"]
        reset = core["reset"]
        if not _integer(remaining) or not _integer(reset) or remaining < 0 or reset < 0:
            return unknown
        reset_at = datetime.fromtimestamp(reset, tz=timezone.utc).strftime("%H:%M UTC")
    except (KeyError, TypeError, ValueError, OverflowError, json.JSONDecodeError):
        return unknown

    result = {
        "healthy": "false" if remaining < min_quota else "true",
        "reason": "quota" if remaining < min_quota else "ok",
        "quota_remaining": str(remaining),
        "quota_reset": reset_at,
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--http-status", default="")
    parser.add_argument("--curl-exit", type=int, required=True)
    parser.add_argument("--body", required=True)
    parser.add_argument("--min-quota", type=int, default=400)
    args = parser.parse_args()
    payload = Path(args.body).read_text(encoding="utf-8", errors="replace")
    result = classify(args.http_status, args.curl_exit, payload, args.min_quota)
    for key, value in result.items():
        print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
