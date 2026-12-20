#!/usr/bin/env python3
"""Offline CLI for the Agnostic Pinned Interaction Engine."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fsa.agnostic_pinned_interaction_engine import InteractionError, plan_interactions  # noqa: E402


def read_json(path: str) -> object:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InteractionError(f"cannot read JSON input {path!r}: {exc}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", required=True, help="path to one versioned pin-interaction event JSON")
    parser.add_argument("--consumers", required=True, help="path to a version-1 consumer catalog JSON")
    parser.add_argument("--seen-event-id", action="append", default=[], help="previously observed event ID; repeatable")
    parser.add_argument("--seen-idempotency-key", action="append", default=[], help="previously observed idempotency key; repeatable")
    parser.add_argument("--max-fanout", type=int, default=64)
    args = parser.parse_args()
    try:
        event = read_json(args.event)
        catalog = read_json(args.consumers)
        if (not isinstance(catalog, dict) or type(catalog.get("schema_version")) is not int
                or catalog.get("schema_version") != 1 or not isinstance(catalog.get("consumers"), list)):
            raise InteractionError("consumer catalog must contain schema_version=1 and a consumers array")
        plan = plan_interactions(event, catalog["consumers"], seen_event_ids=args.seen_event_id,
                                 seen_idempotency_keys=args.seen_idempotency_key, max_fanout=args.max_fanout)
        print(json.dumps(plan, sort_keys=True, indent=2))
        return 0
    except InteractionError as exc:
        print(f"agnostic-pinned-interaction: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
