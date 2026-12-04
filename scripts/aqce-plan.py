#!/usr/bin/env python3
"""Deterministic, offline-only AQCE request planner.

No provider SDK, network, credential, or execution integration is present.
A plan is descriptive evidence, never an authorization or quantum job.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from typing import Any

SUPPORTED_FORMATS = {
    "openqasm2", "openqasm3", "qiskit", "cirq", "pennylane", "qibo", "qubo"
}
REQUIRED_CAPABILITIES = {
    "openqasm2": {"openqasm2"},
    "openqasm3": {"openqasm3"},
    "qiskit": {"qiskit"},
    "cirq": {"cirq"},
    "pennylane": {"pennylane"},
    "qibo": {"qibo"},
    "qubo": {"qubo"},
}


def plan(request: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    allowed_request = {"schema_version", "circuit", "backend", "shots", "seed",
                       "cost_limit", "credential_ref"}
    if set(request) - allowed_request:
        errors.append("unknown_request_fields")
    if request.get("schema_version") != "1.0":
        errors.append("unsupported_schema_version")

    circuit = request.get("circuit")
    backend = request.get("backend")
    if not isinstance(circuit, dict) or not isinstance(backend, dict):
        errors.append("circuit_and_backend_objects_required")
        circuit = circuit if isinstance(circuit, dict) else {}
        backend = backend if isinstance(backend, dict) else {}
    if set(circuit) - {"format", "source", "features"}:
        errors.append("unknown_circuit_fields")
    if set(backend) - {"id", "kind", "capabilities"}:
        errors.append("unknown_backend_fields")

    fmt = circuit.get("format")
    source = circuit.get("source")
    if not isinstance(fmt, str) or fmt not in SUPPORTED_FORMATS:
        errors.append("unsupported_or_missing_circuit_format")
        fmt = None
    if not isinstance(source, str) or not source.strip() or len(source) > 1_000_000:
        errors.append("circuit_source_required_or_too_large")
        source = ""

    backend_id = backend.get("id")
    kind = backend.get("kind")
    capabilities = backend.get("capabilities", [])
    if not isinstance(backend_id, str) or not backend_id or len(backend_id) > 128:
        errors.append("backend_id_required_or_invalid")
        backend_id = None
    if not isinstance(kind, str) or kind not in {"mock", "simulator", "provider", "annealer"}:
        errors.append("unsupported_backend_kind")
        kind = None
    if not isinstance(capabilities, list) or any(not isinstance(x, str) for x in capabilities):
        errors.append("backend_capabilities_must_be_string_array")
        capabilities = []

    features = circuit.get("features", [])
    if not isinstance(features, list) or any(not isinstance(x, str) for x in features):
        errors.append("circuit_features_must_be_string_array")
        features = []
    required = set(REQUIRED_CAPABILITIES.get(fmt, set())) | set(features)
    missing = sorted(required - set(capabilities))

    shots = request.get("shots")
    if shots is not None and (not isinstance(shots, int) or isinstance(shots, bool) or
                              shots < 1 or shots > 1_000_000_000):
        errors.append("shots_must_be_integer_between_1_and_1000000000")
    seed = request.get("seed")
    if seed is not None and (not isinstance(seed, int) or isinstance(seed, bool) or seed < 0):
        errors.append("seed_must_be_nonnegative_integer")
    cost_limit = request.get("cost_limit")
    if cost_limit is not None and (
        not isinstance(cost_limit, (int, float)) or isinstance(cost_limit, bool) or
        not math.isfinite(cost_limit) or cost_limit < 0
    ):
        errors.append("cost_limit_must_be_finite_nonnegative_number")

    if missing:
        errors.append("backend_missing_required_capabilities:" + ",".join(missing))
    if kind in {"provider", "annealer"}:
        errors.append("remote_execution_disabled_by_policy")
    if "credential_ref" in request:
        errors.append("credential_references_not_consumed_by_offline_planner")

    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    return {
        "schema_version": "1.0",
        "engine": "aqce",
        "status": "blocked" if errors else "planned",
        "execution": "none",
        "source_mutation": "none",
        "backend": {"id": backend_id, "kind": kind},
        "circuit": {"format": fmt, "sha256": digest},
        "shots": shots if isinstance(shots, int) and not isinstance(shots, bool) else None,
        "seed": seed if isinstance(seed, int) and not isinstance(seed, bool) else None,
        "required_capabilities": sorted(required),
        "missing_capabilities": missing,
        "errors": errors,
        "authorization": "not_requested",
        "result": None
    }


def main() -> int:
    try:
        request = json.load(sys.stdin)
        if not isinstance(request, dict):
            raise ValueError("request_must_be_object")
        result = plan(request)
        json.dump(result, sys.stdout, sort_keys=True, separators=(",", ":"))
        sys.stdout.write("\n")
        return 0 if result["status"] == "planned" else 2
    except (json.JSONDecodeError, ValueError) as exc:
        json.dump({"schema_version": "1.0", "engine": "aqce",
                   "status": "invalid", "execution": "none",
                   "errors": [str(exc)]}, sys.stdout, sort_keys=True)
        sys.stdout.write("\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
