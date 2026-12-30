#!/usr/bin/env python3
"""Validate an offline FSA-MPEF handoff bundle without executing provider operations.

The bridge validates correlation and safety invariants only. It does not invoke
MPEF, read credentials, access providers, dispatch workflows, or apply plans.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

AUTHORIZATION = {
    "provider_access": False,
    "provider_writes": False,
    "mirror_propagation": False,
    "conflict_resolution": False,
}
RESPONSE_SAFETY = {
    "provider_accessed": False,
    "mutations_performed": False,
    "execution_enabled": False,
    "automatic_conflict_resolution": False,
}
PLAN_SAFETY = {
    "automatic_conflict_resolution": False,
    "provider_accessed": False,
    "mutations_performed": False,
    "execution_enabled": False,
    "apply_capable": False,
    "canonical_source_selected": False,
}


class BridgeError(ValueError):
    """Raised when an MPEF handoff is malformed or violates the offline contract."""


def _canonical_digest(value: dict[str, Any]) -> str:
    payload = {key: item for key, item in value.items() if key != "plan_sha256"}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def validate_bundle(bundle: Any) -> dict[str, Any]:
    if not isinstance(bundle, dict) or set(bundle) != {"request", "response", "plan"}:
        raise BridgeError("bundle must contain exactly request, response, and plan objects")

    request, response, plan = bundle["request"], bundle["response"], bundle["plan"]
    if not all(isinstance(item, dict) for item in (request, response, plan)):
        raise BridgeError("request, response, and plan must be objects")

    if request.get("contract_version") != "1.0":
        raise BridgeError("unsupported invocation contract version")
    request_id = request.get("request_id")
    if not isinstance(request_id, str) or not request_id or len(request_id) > 128:
        raise BridgeError("request_id must be a non-empty string of at most 128 characters")
    caller = request.get("caller")
    if not isinstance(caller, dict) or caller.get("system") != "fork-sync-all":
        raise BridgeError("caller must identify fork-sync-all")
    if not isinstance(caller.get("version"), str) or not caller["version"]:
        raise BridgeError("caller.version is required")
    if request.get("operation") != "analyze_snapshot":
        raise BridgeError("unsupported invocation operation")
    if request.get("execution_mode") != "offline_snapshot_analysis":
        raise BridgeError("invocation must use offline_snapshot_analysis")
    if request.get("authorization") != AUTHORIZATION:
        raise BridgeError("all invocation authorization flags must be explicitly false")
    if not isinstance(request.get("snapshot"), dict) or not isinstance(request.get("policy"), dict):
        raise BridgeError("inline snapshot and policy objects are required")
    policy = request["policy"]
    if (policy.get("provider_writes_enabled") is not False
            or policy.get("approval_required") is not True
            or policy.get("automatic_conflict_resolution") is not False):
        raise BridgeError("policy must be report-only, approval-required, and non-automatic")

    if response.get("contract_version") != "1.0":
        raise BridgeError("unsupported response contract version")
    if response.get("request_id") != request_id:
        raise BridgeError("response request_id does not match request")
    if response.get("producer") != "fsa-mpef":
        raise BridgeError("response producer must be fsa-mpef")
    if response.get("execution_mode") != "offline_snapshot_analysis":
        raise BridgeError("response execution mode is not offline")
    if response.get("safety") != RESPONSE_SAFETY:
        raise BridgeError("response safety flags must all be explicitly false")
    if not isinstance(response.get("report"), dict):
        raise BridgeError("response report must be an object")
    report = response["report"]
    for key in ("provider_accessed", "mutations_performed", "execution_enabled"):
        if report.get(key) is not False:
            raise BridgeError(f"response report must explicitly declare {key}=false")

    if plan.get("schema_version") != "1.0":
        raise BridgeError("unsupported reconciliation plan version")
    if plan.get("planner") != "fsa-mpef-offline-reconciliation":
        raise BridgeError("unexpected reconciliation planner")
    if plan.get("execution_mode") != "offline_report_planning":
        raise BridgeError("reconciliation plan must be offline")
    if any(plan.get(key) is not expected for key, expected in PLAN_SAFETY.items()):
        raise BridgeError("reconciliation plan violates a mandatory false safety flag")
    if plan.get("actions") != []:
        raise BridgeError("reconciliation plan must contain an empty actions array")
    if plan.get("approval_required") is not True:
        raise BridgeError("reconciliation plan must require approval")
    source_reports = plan.get("source_reports")
    if not isinstance(source_reports, list) or not source_reports:
        raise BridgeError("source_reports must be a non-empty array")
    sources: dict[int, dict[str, Any]] = {}
    for index, source in enumerate(source_reports):
        if not isinstance(source, dict):
            raise BridgeError(f"source_reports[{index}] must be an object")
        report_index = source.get("report_index")
        if (not isinstance(report_index, int) or isinstance(report_index, bool)
                or report_index < 0 or report_index in sources):
            raise BridgeError(f"source_reports[{index}].report_index must be a unique non-negative integer")
        if not isinstance(source.get("report_id"), str) or not source["report_id"]:
            raise BridgeError(f"source_reports[{index}].report_id is required")
        if not isinstance(source.get("report_type"), str) or not source["report_type"]:
            raise BridgeError(f"source_reports[{index}].report_type is required")
        source_digest = source.get("report_sha256")
        if source_digest is not None and (
            not isinstance(source_digest, str) or len(source_digest) != 64
            or any(ch not in "0123456789abcdefABCDEF" for ch in source_digest)
        ):
            raise BridgeError(f"source_reports[{index}].report_sha256 must be null or a SHA-256 digest")
        sources[report_index] = source

    recommendations = plan.get("recommendations")
    if not isinstance(recommendations, list):
        raise BridgeError("recommendations must be an array")
    if (not isinstance(plan.get("recommendation_count"), int)
            or isinstance(plan.get("recommendation_count"), bool)
            or plan.get("recommendation_count") != len(recommendations)):
        raise BridgeError("recommendation_count must be an integer matching recommendations")
    if not isinstance(plan.get("human_review_required"), bool):
        raise BridgeError("human_review_required must be boolean")
    if plan.get("human_review_required") != bool(recommendations):
        raise BridgeError("human_review_required must reflect whether recommendations exist")
    for index, item in enumerate(recommendations):
        if not isinstance(item, dict):
            raise BridgeError(f"recommendations[{index}] must be an object")
        source_index = item.get("source_report_index")
        if not isinstance(source_index, int) or isinstance(source_index, bool) or source_index not in sources:
            raise BridgeError(f"recommendations[{index}] must reference an existing source report")
        source = sources[source_index]
        if (item.get("source_report_id") != source["report_id"]
                or item.get("source_report_type") != source["report_type"]
                or item.get("source_report_sha256") != source.get("report_sha256")):
            raise BridgeError(f"recommendations[{index}] source provenance does not match source_reports")
        item_index = item.get("source_item_index")
        if not isinstance(item_index, int) or isinstance(item_index, bool) or item_index < 0:
            raise BridgeError(f"recommendations[{index}].source_item_index must be a non-negative integer")
        if (item.get("recommendation") != "human_review_required"
                or item.get("selected_provider") is not None
                or item.get("status") not in {"divergent", "needs_review", "incomplete", "echo_detected", "cycle_detected"}):
            raise BridgeError(f"recommendations[{index}] must remain review-only with no selected provider and a supported finding status")
    digest = plan.get("plan_sha256")
    if not isinstance(digest, str) or len(digest) != 64 or digest != _canonical_digest(plan):
        raise BridgeError("plan_sha256 is missing or does not match the canonical plan")

    return {
        "valid": True,
        "contract_version": "1.0",
        "request_id": request_id,
        "recommendation_count": len(recommendations),
        "disposition": "human_review_required" if recommendations else "no_discrepancies_observed",
        "provider_accessed": False,
        "mutations_performed": False,
        "execution_enabled": False,
        "plan_sha256": digest,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", help="JSON file containing request, response, and plan")
    parser.add_argument("--output", help="Optional output JSON path")
    args = parser.parse_args()
    try:
        bundle = json.loads(Path(args.bundle).read_text(encoding="utf-8"))
        result = validate_bundle(bundle)
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    except (OSError, json.JSONDecodeError, BridgeError) as exc:
        print(f"fsa-mpef-bridge: rejected: {exc}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
