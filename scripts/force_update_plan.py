#!/usr/bin/env python3
"""Deterministic, offline planner for guarded Git ref updates.

This module never contacts a provider and never writes refs. Execution remains
owned by the existing provider/ref writers and requires independent #1011
authorization. Input is a captured, exact-revision comparison snapshot.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Mapping


SCHEMA_VERSION = "1.0"
MODES = {"fast_forward_only", "history_rewrite"}
STATES = {
    "already_current", "fast_forward", "source_behind", "diverged",
    "stale", "blocked", "unsupported", "incomplete", "invalid",
}


def plan_update(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Classify one exact source→target update; fail closed on missing evidence."""
    errors: list[str] = []
    for key in ("provider", "repository", "source_ref", "target_ref",
                "source_sha", "target_sha", "expected_target_sha", "mode"):
        if not isinstance(snapshot.get(key), str) or not snapshot[key].strip():
            errors.append(f"{key} must be a non-empty string")
    if errors:
        state = "invalid"
        relationship = "unknown"
    else:
        state = "planned"
        relationship = "unknown"

    mode = snapshot.get("mode")
    if mode not in MODES:
        errors.append("mode must be fast_forward_only or history_rewrite")
    if snapshot.get("inventory_complete") is not True:
        state = "incomplete"
    elif snapshot.get("provider_supported") is not True:
        state = "unsupported"
    elif snapshot.get("expected_target_sha") != snapshot.get("target_sha"):
        state = "stale"
    elif not errors:
        source = snapshot["source_sha"]
        target = snapshot["target_sha"]
        merge_base = snapshot.get("merge_base_sha")
        if source == target:
            relationship, state = "identical", "already_current"
        elif not isinstance(merge_base, str) or not merge_base:
            relationship, state = "unknown", "blocked"
        elif merge_base == target:
            relationship, state = "source_descends_from_target", "fast_forward"
        elif merge_base == source:
            relationship, state = "target_descends_from_source", "source_behind"
        else:
            relationship, state = "diverged", "diverged"

    protected = snapshot.get("target_protected") is True
    checkpoint = snapshot.get("checkpoint_ref")
    authorization = snapshot.get("authorization_ref")
    required = []
    if protected:
        required.append("target branch protection must be respected; use the protected review path")
    if state == "diverged":
        if mode != "history_rewrite":
            required.append("divergence cannot be resolved by a fast-forward-only update")
        if not checkpoint:
            required.append("history rewrite requires a verified checkpoint/recovery reference")
        if not authorization:
            required.append("history rewrite requires a separately scoped #1011 authorization reference")
    if state in {"stale", "incomplete", "unsupported", "blocked", "invalid"}:
        required.append("refresh or resolve the missing/unsafe evidence before proceeding")

    if protected and state in {"fast_forward", "diverged", "source_behind"}:
        state = "blocked"
    if state == "diverged" and mode == "history_rewrite" and checkpoint and authorization and not protected:
        state = "rewrite_review_required"

    return {
        "schema_version": SCHEMA_VERSION,
        "provider": snapshot.get("provider"),
        "repository": snapshot.get("repository"),
        "source_ref": snapshot.get("source_ref"),
        "target_ref": snapshot.get("target_ref"),
        "source_sha": snapshot.get("source_sha"),
        "target_sha": snapshot.get("target_sha"),
        "expected_target_sha": snapshot.get("expected_target_sha"),
        "merge_base_sha": snapshot.get("merge_base_sha"),
        "mode": mode,
        "relationship": relationship,
        "state": state,
        "read_only": True,
        "execution_performed": False,
        "writer": "existing provider/ref writer only",
        "authorization_authority": "#1011",
        "required_conditions": required,
        "reason": {
            "already_current": "Source and target identify the same commit.",
            "fast_forward": "Target is an ancestor of source; a non-forced fast-forward may be possible.",
            "source_behind": "Source is an ancestor of target; updating target to source would move it backwards.",
            "diverged": "Neither commit is an ancestor of the other; a fast-forward is impossible.",
            "stale": "The captured target head differs from the caller's expected target head.",
            "blocked": "The operation is protected or lacks sufficient ancestry evidence.",
            "unsupported": "Provider capability was not affirmatively established.",
            "incomplete": "The source/ref inventory is incomplete.",
            "invalid": "The request is missing required fields or uses an unsupported mode.",
            "rewrite_review_required": "History rewrite is only a review candidate; this planner never executes it.",
        }.get(state, "No safe update classification is available."),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="-", help="JSON snapshot path, or - for stdin")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
        result = plan_update(json.loads(raw))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"state": "invalid", "read_only": True, "error": str(exc)}))
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["state"] in {"already_current", "fast_forward", "source_behind", "diverged", "rewrite_review_required"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
