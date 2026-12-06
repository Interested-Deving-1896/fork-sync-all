#!/usr/bin/env python3
"""Offline operation identity, warning, proof, distinction and adapter engines.

This module consumes captured data only. It never opens a network connection,
loads credentials, mutates a provider, or treats a warning as proof.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{7,199}$")
_SECRET_KEY = re.compile(r"(token|secret|password|authorization|private[_-]?key|cookie)", re.I)
_INLINE_SECRET_PATTERNS = (
    re.compile(r"(?i)\\b(Bearer\\s+)[A-Za-z0-9._~+/=-]+"),
    re.compile(r"(?i)\\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\\b"),
    re.compile(r"(?i)([?&](?:access_token|refresh_token|token|api_key|apikey|client_secret|password|signature)=)[^&#\\s]+"),
    re.compile(r"(?i)(\\b(?:password|passwd|secret|token|api[_-]?key|authorization)\\s*[:=]\\s*)['\\\"]?[^'\\\"\\s,;]+"),
    re.compile(r"(?i)(https?://[^:/@\\s]+:)[^@/\\s]+(@)"),
    re.compile(r"(?s)-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
)
_STATES = {"planned", "attempted", "accepted", "running", "completed",
           "failed", "cancelled", "unknown"}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def create_operation_id(namespace: str, kind: str, idempotency_key: str | None = None) -> str:
    """Return a stable UUIDv5 for an idempotency key, otherwise a fresh UUIDv4."""
    if not namespace.strip() or not kind.strip():
        raise ValueError("namespace and kind must be non-empty")
    if idempotency_key is not None:
        if not idempotency_key.strip():
            raise ValueError("idempotency_key must be non-empty when supplied")
        seed = f"fsa-operation:v1:{namespace.strip()}:{kind.strip()}:{idempotency_key.strip()}"
        return "fsa-op-" + str(uuid.uuid5(uuid.NAMESPACE_URL, seed))
    return "fsa-op-" + str(uuid.uuid4())


def validate_operation(operation: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for field in ("operation_id", "namespace", "kind", "state"):
        if not isinstance(operation.get(field), str) or not operation[field].strip():
            errors.append(f"operation.{field} must be a non-empty string")
    if isinstance(operation.get("operation_id"), str) and not _ID_RE.fullmatch(operation["operation_id"]):
        errors.append("operation.operation_id must be 8-200 safe identifier characters")
    if operation.get("state") not in _STATES:
        errors.append("operation.state is not a supported lifecycle state")
    for field in ("parent_operation_id", "retry_of", "idempotency_key"):
        value = operation.get(field)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            errors.append(f"operation.{field} must be non-empty when supplied")
    return errors


def _redact_string(value: str) -> str:
    """Redact common inline credential forms before a string enters evidence."""
    rendered = value
    for pattern in _INLINE_SECRET_PATTERNS:
        if pattern.groups:
            if pattern.groups == 2 and "https?://" in pattern.pattern:
                rendered = pattern.sub(r"\\1[REDACTED]\\2", rendered)
            else:
                rendered = pattern.sub(r"\\1[REDACTED]", rendered)
        else:
            rendered = pattern.sub("[REDACTED]", rendered)
    return rendered


def _redact(value: Any) -> Any:
    """Remove secret-like fields and common inline credentials before hashing."""
    if isinstance(value, dict):
        return {str(k): _redact(v) for k, v in value.items()
                if not _SECRET_KEY.search(str(k))}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    if isinstance(value, str):
        return _redact_string(value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return _redact_string(str(value))


def normalize_observation(provider: str, adapter_id: str, captured: Mapping[str, Any],
                          observed_at: str, completeness: str = "complete",
                          pagination_complete: bool = True) -> dict[str, Any]:
    """Normalize a captured provider record; this is not a live provider adapter."""
    if not provider.strip() or not adapter_id.strip():
        raise ValueError("provider and adapter_id are required")
    if completeness not in {"complete", "partial", "unknown"}:
        raise ValueError("unsupported completeness value")
    safe = _redact(dict(captured))
    digest = hashlib.sha256(_canonical(safe).encode("utf-8")).hexdigest()
    provider_object_id = safe.get("id") or safe.get("node_id") or safe.get("object_id")
    result = {
        "provider": provider,
        "adapter_id": adapter_id,
        "observed_at": observed_at,
        "completeness": completeness,
        "pagination_complete": bool(pagination_complete),
        "raw_evidence_digest": digest,
        "redactions": ["secret-like fields omitted; common inline credentials redacted before hashing"],
    }
    if provider_object_id is not None:
        result["provider_object_id"] = str(provider_object_id)
    if isinstance(safe.get("updated_at"), str):
        result["source_updated_at"] = safe["updated_at"]
    return result


def adapter_capabilities(capabilities: Mapping[str, Any]) -> dict[str, bool]:
    """Fail-closed capability contract: only explicitly false network/mutation is safe."""
    return {
        "read_only": capabilities.get("read_only") is True,
        "network_accessed": capabilities.get("network_accessed") is False,
        "mutation_enabled": capabilities.get("mutation_enabled") is False,
    }


def classify_warnings(record: Mapping[str, Any], now: datetime | None = None) -> list[dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    operation = record.get("operation", {})
    observation = record.get("observation", {})
    evidence = record.get("evidence", [])
    signals: list[dict[str, Any]] = []

    def add(code: str, severity: str, message: str, confidence: float = 1.0) -> None:
        signals.append({
            "signal_id": f"signal:{code.lower()}",
            "code": code,
            "severity": severity,
            "confidence": confidence,
            "message": message,
            "evidence_refs": [],
        })

    state = operation.get("state")
    if state in {"attempted", "accepted", "running", "unknown", "planned"}:
        add("OPERATION_NOT_PROVEN_COMPLETE", "medium",
            f"Operation state is {state}; this is not evidence of completion.")
    if observation.get("completeness") != "complete" or observation.get("pagination_complete") is not True:
        add("OBSERVATION_INCOMPLETE", "high",
            "Observation or pagination is incomplete; conclusions may be incomplete.")
    if any(item.get("verification") != "verified" for item in evidence if isinstance(item, dict)):
        add("EVIDENCE_NOT_VERIFIED", "high",
            "At least one evidence item is not verified.")
    observed_at = observation.get("observed_at")
    if isinstance(observed_at, str):
        try:
            stamp = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
            if (now - stamp).total_seconds() > 86400:
                add("OBSERVATION_STALE", "medium", "Observation is older than 24 hours.")
        except ValueError:
            add("OBSERVATION_TIMESTAMP_INVALID", "high", "Observation timestamp cannot be parsed.")
    return signals


def evaluate_claim(record: Mapping[str, Any], claim: str) -> dict[str, Any]:
    """Evaluate only explicitly supported claims; default to inconclusive."""
    operation = record.get("operation", {})
    observation = record.get("observation", {})
    evidence = record.get("evidence", [])
    execution = record.get("execution", {})
    limitations: list[str] = []
    refs = [x.get("evidence_id") for x in evidence if isinstance(x, dict) and x.get("evidence_id")]

    if claim == "operation_completed":
        if operation.get("state") in {"failed", "cancelled"}:
            result = "disproven"
            limitations.append("The captured operation state is failed or cancelled.")
        elif operation.get("state") != "completed":
            result = "inconclusive"
            limitations.append("The captured operation state is not completed.")
        elif observation.get("completeness") != "complete" or observation.get("pagination_complete") is not True:
            result = "inconclusive"
            limitations.append("Complete observation and pagination are required.")
        elif not evidence or any(x.get("verification") != "verified" for x in evidence if isinstance(x, dict)):
            result = "inconclusive"
            limitations.append("At least one verified evidence item is required.")
        else:
            result = "proven"
    elif claim == "no_provider_mutation":
        if execution.get("mutation_enabled") is True:
            result = "disproven"
            limitations.append("Execution metadata explicitly enables mutation.")
        elif execution.get("mutation_enabled") is False and execution.get("network_accessed") is False:
            result = "proven"
        else:
            result = "inconclusive"
            limitations.append("Explicit non-mutation and non-network execution metadata are required.")
    else:
        result = "inconclusive"
        limitations.append("Unsupported claim type; no generic inference is permitted.")

    return {"claim": claim, "result": result, "evidence_refs": refs,
            "limitations": limitations, "evaluator": "fsa-conclusive-proof/v1"}


def apply_distinctions(record: Mapping[str, Any]) -> list[dict[str, str]]:
    operation = record.get("operation", {})
    observation = record.get("observation", {})
    state = operation.get("state", "unknown")
    complete = (observation.get("completeness") == "complete"
                and observation.get("pagination_complete") is True)
    pairs = [
        ("attempted", "completed", "distinct",
         "An attempt records intent or execution start; completion requires terminal evidence."),
        ("warning", "proof", "distinct",
         "A warning is a signal for review and cannot establish a claim."),
        ("provider_identity", "authority", "distinct",
         "A provider-native identifier does not designate the authoritative source."),
        ("observation", "verification", "distinct",
         "Receiving an observation does not verify its contents."),
    ]
    result = [{"concept_a": a, "concept_b": b, "rule_id": f"distinction:{a}:{b}",
               "outcome": outcome, "rationale": rationale} for a, b, outcome, rationale in pairs]
    result.append({
        "concept_a": "operation_state", "concept_b": "completion_claim",
        "rule_id": "distinction:state-to-completion",
        "outcome": "equivalent_for_claim" if state == "completed" and complete else "undetermined",
        "rationale": "Only a completed state with complete observation can support further proof evaluation."
                    if state == "completed" and complete else
                    "Current state and observation do not establish completion.",
    })
    return result


def process(record: Mapping[str, Any], claim: str = "operation_completed") -> dict[str, Any]:
    errors = validate_operation(record.get("operation", {}))
    if errors:
        raise ValueError("; ".join(errors))
    if record.get("execution") != {"network_accessed": False, "mutation_enabled": False}:
        raise ValueError("execution must explicitly declare network_accessed=false and mutation_enabled=false")
    output = dict(record)
    output["schema_version"] = "1.0"
    output["signals"] = classify_warnings(output)
    output["evaluation"] = evaluate_claim(output, claim)
    output["distinctions"] = apply_distinctions(output)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Captured evidence envelope JSON")
    parser.add_argument("--claim", default="operation_completed")
    parser.add_argument("--output")
    args = parser.parse_args()
    try:
        record = json.loads(Path(args.input).read_text(encoding="utf-8"))
        rendered = json.dumps(process(record, args.claim), indent=2, sort_keys=True) + "\n"
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"vendor-evidence: rejected: {exc}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
