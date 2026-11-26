#!/usr/bin/env python3
"""Create deterministic, reviewable, non-executable FSA prototype proposals."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
FIDELITIES = {"conceptual", "schema-contract", "pseudocode", "offline-integration-fixture"}
RISKS = {"low", "moderate", "high", "critical"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._:-]{1,127}$")

class PrototypeError(ValueError):
    """Raised when a prototype proposal is incomplete or unsafe."""

def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _need(ok: bool, message: str) -> None:
    if not ok: raise PrototypeError(message)

def build_prototype(spec: Any) -> dict[str, Any]:
    """Validate a design proposal and return a stable, inert handoff artifact."""
    _need(isinstance(spec, dict), "prototype spec must be an object")
    _need(spec.get("schema_version") == SCHEMA_VERSION, "unsupported schema_version")
    pid = spec.get("prototype_id")
    _need(isinstance(pid, str) and ID_RE.fullmatch(pid), "prototype_id is invalid")
    for field in ("problem", "scope", "fidelity", "risk"):
        _need(isinstance(spec.get(field), str) and spec[field].strip(), f"{field} is required")
    _need(spec["fidelity"] in FIDELITIES, "unsupported prototype fidelity")
    _need(spec["risk"] in RISKS, "unsupported risk classification")
    inputs = spec.get("inputs")
    _need(isinstance(inputs, list) and bool(inputs), "pinned inputs are required")
    for pos, item in enumerate(inputs):
        _need(isinstance(item, dict), f"inputs[{pos}] must be an object")
        for field in ("reference", "revision", "digest"):
            _need(isinstance(item.get(field), str) and item[field].strip(), f"inputs[{pos}].{field} is required")
        _need(re.fullmatch(r"sha256:[0-9a-f]{64}", item["digest"]) is not None, f"inputs[{pos}].digest must be a SHA-256 digest")
    assumptions = spec.get("assumptions")
    unknowns = spec.get("unknowns")
    decisions = spec.get("unresolved_decisions")
    _need(isinstance(assumptions, list) and all(isinstance(x, str) and x.strip() for x in assumptions),
          "assumptions must be explicit strings")
    _need(isinstance(unknowns, list) and all(isinstance(x, str) and x.strip() for x in unknowns),
          "unknowns must be explicit strings")
    _need(isinstance(decisions, list) and all(isinstance(x, str) and x.strip() for x in decisions),
          "unresolved_decisions must be explicit strings")
    sections = ("alternatives", "components", "contracts", "threats", "data_flows",
                "failure_modes", "acceptance_criteria", "fixture_needs", "migration_notes")
    for field in sections:
        _need(isinstance(spec.get(field), list), f"{field} must be an array")
        _need(all(isinstance(x, (dict, str)) for x in spec[field]), f"{field} entries must be objects or strings")
    _need(bool(spec["alternatives"]), "at least one alternative and rationale are required")
    for pos, alternative in enumerate(spec["alternatives"]):
        _need(isinstance(alternative, dict), f"alternatives[{pos}] must be an object")
        for field in ("name", "rationale"):
            _need(isinstance(alternative.get(field), str) and alternative[field].strip(),
                  f"alternatives[{pos}].{field} is required")
    _need(bool(spec["acceptance_criteria"]), "acceptance criteria are required")
    body = {"schema_version": SCHEMA_VERSION, "artifact_type": "fsa-prototype-proposal",
            "prototype_id": pid, "problem": spec["problem"], "scope": spec["scope"],
            "fidelity": spec["fidelity"], "risk": spec["risk"], "inputs": inputs,
            "assumptions": assumptions, "unknowns": unknowns,
            "unresolved_decisions": decisions,
            **{field: spec[field] for field in sections},
            "promotion": {"state": "proposal", "human_review_required": True,
                          "implementation_authorized": False, "sandbox_review_required":
                          spec["fidelity"] == "offline-integration-fixture"},
            "execution": {"mode": "inert-proposal", "generated_code_executable": False,
                          "repository_content_execution": False, "credentials_available": False,
                          "network_access": False, "provider_writes": False,
                          "workflow_dispatch": False, "publication": False,
                          "deployment": False, "mirror_propagation": False}}
    body["artifact_digest"] = "sha256:" + hashlib.sha256(canonical(body)).hexdigest()
    return body

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = build_prototype(json.loads(args.spec.read_text(encoding="utf-8")))
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output: args.output.write_text(rendered, encoding="utf-8")
        else: sys.stdout.write(rendered)
    except (OSError, json.JSONDecodeError, PrototypeError) as exc:
        print(f"prototype-engine: {exc}", file=sys.stderr); return 2
    return 0

if __name__ == "__main__": raise SystemExit(main())
