#!/usr/bin/env python3
"""Build a deterministic, read-only FSA handoff plan; never dispatch or mutate providers."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
import uuid
from pathlib import Path

class PlanError(ValueError): pass

def build_plan(envelope: dict, allowed_recipient: str) -> dict:
    if not isinstance(envelope, dict) or envelope.get("schema_id") != "org.openos.agnostic-handoff" or envelope.get("schema_version") != "1.0.0":
        raise PlanError("unsupported or malformed AHE envelope")
    try: uuid.UUID(envelope.get("handoff_id", ""))
    except (ValueError, TypeError, AttributeError) as exc: raise PlanError("handoff_id must be a UUID") from exc
    artifact = envelope.get("artifact")
    recipient = envelope.get("recipient")
    auth = envelope.get("authorization")
    provenance = envelope.get("provenance")
    if not isinstance(artifact, dict) or not isinstance(recipient, dict) or not isinstance(auth, dict) or not isinstance(provenance, dict):
        raise PlanError("artifact, recipient, authorization, and provenance objects are required")
    digest = artifact.get("sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise PlanError("artifact SHA-256 is invalid")
    if type(artifact.get("size_bytes")) is not int or artifact["size_bytes"] < 0:
        raise PlanError("artifact size is invalid")
    if not isinstance(recipient.get("system"), str) or not isinstance(recipient.get("engine"), str):
        raise PlanError("recipient system and engine are required")
    recipient_key = recipient["system"] + "/" + recipient["engine"]
    if recipient_key != allowed_recipient:
        raise PlanError("recipient is not in the explicit destination allowlist")
    if auth.get("decision") == "denied":
        raise PlanError("envelope authorization decision is denied")
    if not provenance.get("created_by") or "source_revision" not in provenance:
        raise PlanError("provenance is incomplete")
    return {
        "plan_version": "1.0.0",
        "handoff_id": envelope["handoff_id"],
        "idempotency_key": hashlib.sha256((envelope["handoff_id"] + ":" + digest).encode()).hexdigest(),
        "direction": envelope.get("direction"),
        "source": envelope.get("sender"),
        "destination": recipient_key,
        "artifact": {"name": artifact.get("name"), "size_bytes": artifact["size_bytes"], "sha256": digest},
        "evidence": {"schema_version": envelope["schema_version"], "source_revision": provenance.get("source_revision"),
                     "created_by": provenance.get("created_by")},
        "authorization": {"envelope_decision": auth.get("decision"), "policy_ref": auth.get("policy_ref"),
                          "approval_ref": auth.get("approval_ref"), "global_gate_1011": "not_resolved"},
        "execution": {"mode": "dry-run-only", "requires_independent_gate_1011": True,
                      "writes_performed": False, "workflow_dispatched": False,
                      "merge_publish_deploy_delete_or_install": False}
    }

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--envelope", required=True, type=Path)
    p.add_argument("--allowed-recipient", required=True, help="exact SYSTEM/ENGINE destination allowlist entry")
    a=p.parse_args(argv)
    try:
        envelope=json.loads(a.envelope.read_text(encoding="utf-8"))
        print(json.dumps(build_plan(envelope,a.allowed_recipient),sort_keys=True))
        return 0
    except (OSError,json.JSONDecodeError,PlanError) as exc:
        print(json.dumps({"planned":False,"error":str(exc)},sort_keys=True),file=sys.stderr)
        return 2
if __name__=="__main__": raise SystemExit(main())
