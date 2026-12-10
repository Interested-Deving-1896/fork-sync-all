#!/usr/bin/env python3
"""Validate provider-neutral Branch Updater intents without executing writes.

The intent is domain input to #1240. It is not a mutation plan, authorization
decision, provider command, or permission to update a ref.
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from datetime import datetime

class IntentError(ValueError):
    """Raised when an update intent is malformed or unsafe."""

_OID = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")

def _nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())

def validate_intent(intent: object) -> dict:
    if not isinstance(intent, dict):
        raise IntentError("intent must be a JSON object")
    required = {
        "schema_version", "intent_id", "provider", "provider_instance",
        "repository", "source_ref", "source_sha", "target_ref",
        "target_observed_sha", "target_expected_sha", "operation",
        "strategy", "snapshot_id", "observed_at", "evidence",
    }
    if set(intent) != required:
        raise IntentError(f"intent fields mismatch; missing={sorted(required-set(intent))}, extra={sorted(set(intent)-required)}")
    if type(intent["schema_version"]) is not int or intent["schema_version"] != 1:
        raise IntentError("schema_version must be integer 1")
    for key in ("intent_id", "provider_instance", "repository", "source_ref", "target_ref", "snapshot_id", "observed_at"):
        if not _nonempty(intent[key]):
            raise IntentError(f"{key} must be a non-empty string")
    if intent["provider"] not in {"github", "gitlab", "gitea", "forgejo", "local_git"}:
        raise IntentError("provider is unsupported")
    if not re.fullmatch(r"[^/\\s]+/[^/\\s]+", intent["repository"]):
        raise IntentError("repository must be owner/name")
    if intent["source_ref"] == intent["target_ref"]:
        raise IntentError("source and target refs must be distinct")
    for key in ("source_ref", "target_ref"):
        if not intent[key].startswith("refs/heads/") or intent[key] == "refs/heads/":
            raise IntentError(f"{key} must be a fully qualified branch ref")
    for key in ("source_sha", "target_observed_sha", "target_expected_sha"):
        if not isinstance(intent[key], str) or not _OID.fullmatch(intent[key]):
            raise IntentError(f"{key} must be a full lowercase Git object ID")
    if intent["target_observed_sha"] != intent["target_expected_sha"]:
        raise IntentError("target observation drifted from expected target SHA")
    try:
        parsed = datetime.fromisoformat(intent["observed_at"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise IntentError("observed_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise IntentError("observed_at must include a timezone")
    evidence = intent["evidence"]
    evidence_keys = {"inventory_complete","comparison_consistent","source_ref_exists","target_ref_exists","target_protected","source_ahead_by","target_ahead_by","ancestry"}
    if not isinstance(evidence, dict) or set(evidence) != evidence_keys:
        raise IntentError("evidence fields are incomplete or contain unknown fields")
    for key in ("inventory_complete","comparison_consistent","source_ref_exists","target_ref_exists"):
        if evidence[key] is not True:
            raise IntentError(f"{key} must be positively verified")
    if evidence["target_protected"] is not False:
        raise IntentError("protected or unknown target refs are not eligible")
    for key in ("source_ahead_by","target_ahead_by"):
        if type(evidence[key]) is not int or evidence[key] < 0:
            raise IntentError(f"{key} must be a non-negative integer")
    ancestry = evidence["ancestry"]
    if ancestry == "identical":
        expected = ("no_op","none")
        if evidence["source_ahead_by"] != 0 or evidence["target_ahead_by"] != 0:
            raise IntentError("identical ancestry requires zero ahead counts")
    elif ancestry == "target_behind_source":
        if evidence["source_ahead_by"] <= 0 or evidence["target_ahead_by"] != 0:
            raise IntentError("target-behind ancestry requires source-only ahead commits")
        expected = ("provider_merge_update","provider_merge_only")
    elif ancestry in {"source_behind_target","diverged","unrelated","unknown"}:
        expected = ("manual_review","manual")
    else:
        raise IntentError("ancestry classification is unsupported")
    if (intent["operation"],intent["strategy"]) != expected:
        raise IntentError("operation/strategy does not match evidence classification")
    return {"valid":True,"intent_id":intent["intent_id"],"disposition":"plan_input_only","mutation_plan_created":False,"authorization_checked":False,"execution_permitted":False,"provider_io_performed":False}

def main(argv: list[str] | None = None) -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",required=True)
    args=parser.parse_args(argv)
    try:
        with open(args.input,encoding="utf-8") as stream:
            result=validate_intent(json.load(stream))
    except (OSError,json.JSONDecodeError,IntentError) as exc:
        print(json.dumps({"valid":False,"error":str(exc)},sort_keys=True))
        return 2
    print(json.dumps(result,sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
