#!/usr/bin/env python3
"""Offline, provider-neutral proposal validation and lifecycle planning for FSA.

This module never grants authorization, writes proposal state, dispatches
workflows, calls providers, or executes requested outcomes. It validates one
record and emits a deterministic review plan only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

STATUSES = {"submitted", "validated", "needs_review", "accepted", "rejected", "deferred", "superseded"}
TRANSITIONS = {
    "submitted": {"validated", "rejected", "deferred"},
    "validated": {"needs_review", "rejected", "deferred"},
    "needs_review": {"accepted", "rejected", "deferred"},
    "accepted": {"superseded"},
    "rejected": set(),
    "deferred": {"submitted", "rejected", "superseded"},
    "superseded": set(),
}
TOP_LEVEL = {
    "schema_version", "proposal_id", "created_at", "source", "category",
    "title", "summary", "status", "requested_outcomes", "constraints",
    "evidence", "authorization", "execution",
}


class ProposalError(ValueError):
    """Raised when a proposal violates the v1 contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ProposalError(message)


def validate_proposal(document: Any) -> dict[str, Any]:
    """Validate a proposal record without changing or persisting it."""
    _require(isinstance(document, dict), "proposal must be a JSON object")
    unknown = set(document) - TOP_LEVEL
    required = {
        "schema_version", "proposal_id", "created_at", "source", "category",
        "title", "summary", "status", "requested_outcomes", "authorization",
    }
    missing = required - set(document)
    _require(not unknown, f"unknown top-level fields: {sorted(unknown)}")
    _require(not missing, f"missing required fields: {sorted(missing)}")
    _require(document["schema_version"] == 1, "schema_version must be 1")
    pid = document["proposal_id"]
    _require(isinstance(pid, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{2,127}", pid) is not None,
             "proposal_id has invalid format")
    try:
        created = datetime.fromisoformat(str(document["created_at"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ProposalError("created_at must be an ISO-8601 date-time") from exc
    _require(created.tzinfo is not None and created.utcoffset() is not None,
             "created_at must include a timezone")
    source = document["source"]
    _require(isinstance(source, dict) and set(source).issubset({"kind", "id", "uri", "revision"}),
             "source must be an object with only supported fields")
    _require({"kind", "id"}.issubset(source), "source.kind and source.id are required")
    for key in ("kind", "id"):
        _require(isinstance(source[key], str) and bool(source[key].strip()), f"source.{key} must be non-empty")
    for key, limit in (("category", 96), ("title", 240), ("summary", 4000)):
        value = document[key]
        _require(isinstance(value, str) and 0 < len(value.strip()) <= limit,
                 f"{key} must be non-empty and at most {limit} characters")
    _require(document["status"] in STATUSES, "status is not a supported lifecycle state")
    outcomes = document["requested_outcomes"]
    _require(isinstance(outcomes, list) and 1 <= len(outcomes) <= 32,
             "requested_outcomes must contain 1..32 items")
    _require(all(isinstance(x, str) and 0 < len(x.strip()) <= 500 for x in outcomes),
             "each requested outcome must be a non-empty string of at most 500 characters")
    _require(len(set(outcomes)) == len(outcomes), "requested_outcomes must be unique")
    constraints = document.get("constraints", [])
    _require(isinstance(constraints, list) and len(constraints) <= 64 and
             all(isinstance(x, str) and 0 < len(x.strip()) <= 1000 for x in constraints),
             "constraints must be an array of at most 64 non-empty strings")
    evidence = document.get("evidence", [])
    _require(isinstance(evidence, list) and len(evidence) <= 64,
             "evidence must be an array of at most 64 items")
    for item in evidence:
        _require(isinstance(item, dict) and set(item).issubset(
            {"kind", "reference", "digest_sha256", "trust"}) and
            {"kind", "reference", "trust"}.issubset(item),
            "evidence item has an invalid shape")
        _require(item["trust"] in {"untrusted", "unverified", "reviewed"},
                 "evidence trust is invalid")
        _require(isinstance(item["kind"], str) and bool(item["kind"]) and
                 isinstance(item["reference"], str) and bool(item["reference"]),
                 "evidence kind/reference must be non-empty")
        digest = item.get("digest_sha256")
        _require(digest is None or (isinstance(digest, str) and
                 re.fullmatch(r"[A-Fa-f0-9]{64}", digest) is not None),
                 "evidence digest_sha256 must contain 64 hexadecimal characters")
    auth = document["authorization"]
    _require(auth == {"evaluated": False, "granted": False, "grant_reference": None},
             "proposal authorization must remain unevaluated, denied, and unreferenced")
    execution = document.get("execution", {"enabled": False, "dispatch_requested": False})
    _require(execution == {"enabled": False, "dispatch_requested": False},
             "proposal execution and dispatch must remain disabled")
    return document


def plan_transition(current: str, target: str) -> dict[str, Any]:
    """Return a review-only transition plan; never persist or enact it."""
    _require(current in STATUSES, "current status is invalid")
    _require(target in STATUSES, "target status is invalid")
    allowed = target in TRANSITIONS[current]
    return {
        "plan_version": 1,
        "current_status": current,
        "requested_status": target,
        "transition_allowed_by_contract": allowed,
        "requires_human_review": target in {"accepted", "rejected", "deferred", "superseded"},
        "state_changed": False,
        "authorization_granted": False,
        "execution_enabled": False,
        "dispatch_requested": False,
        "next_step": "human_review" if allowed else "revise_proposal_or_follow_lifecycle",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate_cmd = sub.add_parser("validate", help="validate a proposal JSON file")
    validate_cmd.add_argument("path", type=Path)
    plan_cmd = sub.add_parser("plan-transition", help="print a non-mutating lifecycle transition plan")
    plan_cmd.add_argument("current")
    plan_cmd.add_argument("target")
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            document = json.loads(args.path.read_text(encoding="utf-8"))
            validate_proposal(document)
            result = {"valid": True, "proposal_id": document["proposal_id"],
                      "status": document["status"], "authorization_granted": False,
                      "execution_enabled": False}
        else:
            result = plan_transition(args.current, args.target)
    except (OSError, json.JSONDecodeError, ProposalError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
