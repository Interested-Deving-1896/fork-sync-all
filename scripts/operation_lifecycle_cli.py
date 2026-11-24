"""JSON CLI for the offline operation lifecycle evaluators.

Input is supplied as a JSON file or stdin. Results are written to stdout.
This interface is intentionally offline and cannot execute or authorize work.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Mapping

try:
    from . import operation_lifecycle, operation_evidence_adapters, operation_budget_adapter
except ImportError:  # direct script execution
    import operation_lifecycle
    import operation_evidence_adapters
    import operation_budget_adapter


def _collect_evidence(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    evidence = payload.get("evidence", [])
    if not isinstance(evidence, list):
        raise operation_lifecycle.ContractError("evidence must be an array")
    # Direct CLI evidence is an untrusted caller assertion, not an authenticated
    # provider observation. Only a future trusted collector/attestation path may
    # preserve observed or human_approved states.
    combined = []
    for index, item in enumerate(evidence):
        if not isinstance(item, Mapping):
            combined.append(item)
            continue
        record = dict(item)
        if record.get("status") in {"observed", "human_approved"}:
            record["status"] = "declared"
            record.setdefault(
                "summary",
                "Caller-supplied evidence claim; independent verification required",
            )
        combined.append(record)
    snapshots = payload.get("evidence_snapshots", {})
    if not isinstance(snapshots, Mapping):
        raise operation_lifecycle.ContractError("evidence_snapshots must be an object")
    operation = payload.get("operation")
    if not isinstance(operation, Mapping):
        raise operation_lifecycle.ContractError("operation must be an object")
    revision = operation.get("revision")
    for adapter_id, snapshot in sorted(snapshots.items()):
        try:
            combined.extend(
                operation_evidence_adapters.adapt_snapshot(adapter_id, snapshot, revision)
            )
        except operation_evidence_adapters.AdapterError as exc:
            raise operation_lifecycle.ContractError(str(exc)) from exc
    return combined


def evaluate(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise operation_lifecycle.ContractError("request must be a JSON object")
    mode = payload.get("mode")
    if mode == "preflight":
        result = operation_lifecycle.evaluate_preflight(
            payload.get("operation"), _collect_evidence(payload),
            payload.get("blockers"), payload.get("warnings"),
        )
        if "budget_check" in payload:
            try:
                decision = operation_budget_adapter.evaluate_budget_check(payload["budget_check"])
            except (operation_budget_adapter.BudgetAdapterError, ValueError) as exc:
                raise operation_lifecycle.ContractError(f"budget check invalid: {exc}") from exc
            result["budget_decision"] = decision
            if not decision["allowed"]:
                result["blockers"] = sorted(set(result["blockers"] + [
                    f"agent budget admission denied: {decision['reason']}"
                ]))
                result["status"] = "blocked"
            else:
                result["warnings"] = sorted(set(result["warnings"] + [
                    "budget state was caller-supplied; source authenticity is not independently attested"
                ]))
                if result["status"] == "ready":
                    result["status"] = "ready_with_warnings"
            result["result_digest"] = operation_lifecycle._digest(result)
        return result
    if mode == "postflight":
        if "budget_check" in payload:
            raise operation_lifecycle.ContractError("budget_check is only valid for preflight")
        return operation_lifecycle.evaluate_postflight(
            payload.get("operation"), payload.get("preflight"),
            _collect_evidence(payload), payload.get("criteria_results"),
            payload.get("deviations"), payload.get("criteria_evidence"),
        )
    raise operation_lifecycle.ContractError("mode must be 'preflight' or 'postflight'")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="JSON request file; defaults to stdin")
    args = parser.parse_args(argv)
    try:
        raw = args.input.read_text(encoding="utf-8") if args.input else sys.stdin.read()
        request = json.loads(raw)
        result = evaluate(request)
    except (OSError, json.JSONDecodeError, operation_lifecycle.ContractError) as exc:
        print(json.dumps({"error": str(exc), "status": "invalid_request"}), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
