#!/usr/bin/env python3
"""Offline validator for AMVACH assessment manifests; never accesses the network."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DOMAINS = {
    "architecture", "workflow_security", "ci_completeness", "tests_schemas",
    "supply_chain", "reproducibility", "governance", "operational_evidence",
}
STATUSES = {"verified", "partial", "failed", "not_assessed"}
HEX = re.compile(r"^[0-9a-fA-F]{7,64}$")


class ValidationError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def validate(data: object) -> dict:
    require(isinstance(data, dict), "assessment must be a JSON object")
    allowed = {"schema_version", "assessment_id", "repository", "source", "policy", "controls", "authorization"}
    require(set(data) == allowed, "assessment has missing or unexpected top-level fields")
    require(data["schema_version"] == "1.0.0", "unsupported schema_version")
    require(isinstance(data["assessment_id"], str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,127}", data["assessment_id"]) is not None, "invalid assessment_id")

    repo = data["repository"]
    require(isinstance(repo, dict) and set(repo) <= {"provider", "name", "default_branch"}, "repository must be an object with known fields")
    require(isinstance(repo.get("provider"), str) and repo["provider"].strip(), "repository.provider is required")
    require(isinstance(repo.get("name"), str) and repo["name"].strip(), "repository.name is required")
    if "default_branch" in repo:
        require(isinstance(repo["default_branch"], str) and repo["default_branch"].strip(), "repository.default_branch must be non-empty")

    source = data["source"]
    require(isinstance(source, dict) and set(source) <= {"commit", "event", "assessed_at"}, "source must be an object with known fields")
    require(isinstance(source.get("commit"), str) and HEX.fullmatch(source["commit"]) is not None, "source.commit must be a 7-64 character hexadecimal SHA")
    policy = data["policy"]
    require(isinstance(policy, dict) and set(policy) <= {"version", "reference"}, "policy must be an object with known fields")
    require(isinstance(policy.get("version"), str) and policy["version"].strip(), "policy.version is required")

    controls = data["controls"]
    require(isinstance(controls, list) and controls, "controls must be a non-empty array")
    seen = set()
    for index, control in enumerate(controls):
        prefix = f"controls[{index}]"
        require(isinstance(control, dict), f"{prefix} must be an object")
        allowed_control = {"control_id", "domain", "status", "requirement", "evidence", "finding", "remediation"}
        require(set(control) <= allowed_control, f"{prefix} has unexpected fields")
        for field in ("control_id", "domain", "status", "requirement", "evidence"):
            require(field in control, f"{prefix}.{field} is required")
        cid = control["control_id"]
        require(isinstance(cid, str) and re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,127}", cid) is not None, f"{prefix}.control_id is invalid")
        require(cid not in seen, f"duplicate control_id: {cid}")
        seen.add(cid)
        require(isinstance(control["domain"], str) and control["domain"] in DOMAINS, f"{prefix}.domain is invalid")
        require(isinstance(control["status"], str) and control["status"] in STATUSES, f"{prefix}.status is invalid")
        require(isinstance(control["requirement"], str) and control["requirement"].strip(), f"{prefix}.requirement must be non-empty")
        evidence = control["evidence"]
        require(isinstance(evidence, list), f"{prefix}.evidence must be an array")
        if control["status"] == "verified":
            require(bool(evidence), f"{prefix}: verified controls require evidence")
        for eindex, item in enumerate(evidence):
            ep = f"{prefix}.evidence[{eindex}]"
            require(isinstance(item, dict), f"{ep} must be an object")
            allowed_evidence = {"kind", "reference", "commit", "observed_at", "result"}
            require(set(item) <= allowed_evidence, f"{ep} has unexpected fields")
            require(all(k in item for k in ("kind", "reference", "commit")), f"{ep} requires kind, reference, and commit")
            require(isinstance(item["kind"], str) and item["kind"].strip(), f"{ep}.kind must be non-empty")
            require(isinstance(item["reference"], str) and item["reference"].strip(), f"{ep}.reference must be non-empty")
            require(isinstance(item["commit"], str) and HEX.fullmatch(item["commit"]) is not None, f"{ep}.commit must be a 7-64 character hexadecimal SHA")

    auth = data["authorization"]
    require(isinstance(auth, dict) and set(auth) == {"mode", "writes_performed", "independent_review_required"}, "authorization has missing or unexpected fields")
    require(isinstance(auth["mode"], str) and auth["mode"] in {"read_only", "proposal_only"}, "authorization.mode must be read_only or proposal_only")
    require(auth["writes_performed"] is False, "assessment validator accepts no claim of writes performed")
    require(auth["independent_review_required"] is True, "independent review must remain required")

    return {
        "assessment_id": data["assessment_id"],
        "controls_total": len(controls),
        "verified": sum(c["status"] == "verified" for c in controls),
        "partial": sum(c["status"] == "partial" for c in controls),
        "failed": sum(c["status"] == "failed" for c in controls),
        "not_assessed": sum(c["status"] == "not_assessed" for c in controls),
        "overall": "not_certified" if any(c["status"] != "verified" for c in controls) else "evidence_complete_pending_independent_review",
        "writes_performed": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
        print(json.dumps(validate(data), indent=2, sort_keys=True))
        return 0
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        print(f"AMVACH validation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
