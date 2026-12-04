#!/usr/bin/env python3
"""Check exact-scope binding between a #1240 plan and a #1011 decision.

This is a structural/offline consistency check only. It does not authenticate
the decision issuer, consult replay storage, call a provider, or authorize writes.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_DIGEST = re.compile(r"^sha256:[a-fA-F0-9]{64}$")
_BIND_FIELDS = (
    "operation_id", "plan_digest", "requester", "provider", "instance",
    "targets", "operation", "inputs_digest", "source_revision",
    "credential_class", "allowed_side_effects",
)


def _timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def validate_binding(document: Any, *, now: datetime | None = None) -> list[str]:
    errors: list[str] = []
    if not isinstance(document, dict):
        return ["document root must be an object"]
    if document.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    plan = document.get("plan")
    decision = document.get("decision")
    if not isinstance(plan, dict):
        return ["plan must be an object"]
    if not isinstance(decision, dict):
        return ["decision must be an object"]

    for field in _BIND_FIELDS:
        if field not in plan:
            errors.append(f"plan missing {field}")
        if field not in decision:
            errors.append(f"decision missing {field}")
        elif field in plan and decision.get(field) != plan.get(field):
            errors.append(f"scope_mismatch:{field}")

    for field in ("plan_digest", "inputs_digest"):
        if field in plan and (not isinstance(plan[field], str) or not _DIGEST.fullmatch(plan[field])):
            errors.append(f"invalid_plan_{field}")
        if field in decision and (not isinstance(decision[field], str) or not _DIGEST.fullmatch(decision[field])):
            errors.append(f"invalid_decision_{field}")

    if decision.get("authority") != "global-authorization-gate-1011":
        errors.append("wrong_authority")
    if decision.get("outcome") != "approved":
        errors.append("decision_not_approved")
    if decision.get("redacted") is not True:
        errors.append("decision_not_redacted")

    nonce = decision.get("nonce")
    if not isinstance(nonce, str) or not 16 <= len(nonce) <= 256:
        errors.append("invalid_nonce")

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    current = current.astimezone(timezone.utc)
    issued = _timestamp(decision.get("issued_at"))
    decision_expiry = _timestamp(decision.get("expires_at"))
    plan_expiry = _timestamp(plan.get("expires_at"))
    if issued is None:
        errors.append("invalid_issued_at")
    elif issued > current:
        errors.append("decision_not_yet_valid")
    if decision_expiry is None:
        errors.append("invalid_decision_expiry")
    elif decision_expiry <= current:
        errors.append("decision_expired")
    if plan_expiry is None:
        errors.append("invalid_plan_expiry")
    elif plan_expiry <= current:
        errors.append("plan_expired")
    if issued is not None and decision_expiry is not None and decision_expiry <= issued:
        errors.append("invalid_decision_time_window")
    if decision_expiry is not None and plan_expiry is not None and decision_expiry > plan_expiry:
        errors.append("decision_outlives_plan")

    for label, value in (("plan", plan.get("allowed_side_effects")),
                         ("decision", decision.get("allowed_side_effects"))):
        if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
            errors.append(f"invalid_{label}_allowed_side_effects")
        elif len(set(value)) != len(value):
            errors.append(f"duplicate_{label}_allowed_side_effects")

    return sorted(set(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", help="JSON containing plan and decision")
    args = parser.parse_args()
    try:
        document = json.loads(Path(args.document).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"exact-scope-authorization: cannot read document: {exc}", file=sys.stderr)
        return 2
    errors = validate_binding(document)
    result = {
        "binding_state": "mismatch" if errors else "matched_unverified_authority",
        "errors": errors,
        "authority_authentication": "not_performed",
        "replay_check": "not_performed",
        "execution_permitted": False,
        "protected_action_permitted": False,
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
