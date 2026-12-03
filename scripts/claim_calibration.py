#!/usr/bin/env python3
"""Read-only, deterministic calibration of lifecycle claims against evidence."""
from __future__ import annotations

import json
import sys
from typing import Any, Mapping

VERSION = "1.0.0"
CLAIM_SUPPORT = {
    "requested": {"requested"},
    "planned": {"planned"},
    "authorized": {"authorized"},
    "dispatched": {"dispatched", "accepted", "queued", "started", "running", "completed", "verified"},
    "accepted": {"accepted", "queued", "started", "running", "completed", "verified"},
    "queued": {"queued", "started", "running", "completed", "verified"},
    "started": {"started", "running", "completed", "verified"},
    "running": {"running", "completed", "verified"},
    "completed": {"completed", "verified"},
    "verified": {"verified"},
    "integrated": {"integrated"},
    "merged": {"merged"},
    "released": {"released"},
    "deployed": {"deployed"},
    "activated": {"activated"},
}
PRECEDES = {
    "requested": set(),
    "planned": {"requested"},
    "authorized": {"requested", "planned"},
    "dispatched": {"requested", "planned", "authorized"},
    "accepted": {"requested", "planned", "authorized", "dispatched"},
    "queued": {"requested", "planned", "authorized", "dispatched", "accepted"},
    "started": {"requested", "planned", "authorized", "dispatched", "accepted", "queued"},
    "running": {"requested", "planned", "authorized", "dispatched", "accepted", "queued", "started"},
    "completed": {"requested", "planned", "authorized", "dispatched", "accepted", "queued", "started", "running"},
    "verified": {"requested", "planned", "authorized", "dispatched", "accepted", "queued", "started", "running", "completed"},
    "integrated": {"requested", "planned", "authorized", "dispatched", "accepted", "queued", "started", "running", "completed", "verified"},
    "merged": {"requested", "planned", "authorized", "dispatched", "accepted", "queued", "started", "running", "completed", "verified", "integrated", "mergeable"},
    "released": {"requested", "planned", "authorized", "dispatched", "accepted", "queued", "started", "running", "completed", "verified", "integrated", "merged"},
    "deployed": {"requested", "planned", "authorized", "dispatched", "accepted", "queued", "started", "running", "completed", "verified", "integrated", "merged", "released"},
    "activated": {"requested", "planned", "authorized", "dispatched", "accepted", "queued", "started", "running", "completed", "verified", "integrated", "merged", "released", "deployed"},
}
STATUS_STATES = {"blocked", "failed", "stale", "inaccessible", "unsupported", "unknown", "mergeable"}
KNOWN_STATES = set(CLAIM_SUPPORT) | STATUS_STATES
NEGATIVE_KINDS = {"no_work", "not_started", "not_completed", "not_verified", "not_integrated", "not_merged", "not_deployed"}

def evaluate_claim(claim: Mapping[str, Any], evidence: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Evaluate a structured claim; unsupported language remains inconclusive."""
    claim_id = claim.get("claim_id")
    text = claim.get("text")
    kind = claim.get("kind")
    scope = claim.get("scope")
    if not all(isinstance(x, str) and x.strip() for x in (claim_id, text, kind, scope)):
        raise ValueError("claim_id, text, kind, and scope must be non-empty strings")
    relevant = [item for item in evidence if item.get("scope") == scope]
    verified = [item for item in relevant if item.get("verification") == "verified"
                and item.get("fresh") is True
                and isinstance(item.get("evidence_id"), str)
                and isinstance(item.get("source_id"), str) and item.get("source_id")
                and isinstance(item.get("source_revision"), str) and item.get("source_revision")
                and isinstance(item.get("observed_at"), str) and item.get("observed_at")
                and isinstance(item.get("verifier"), str) and item.get("verifier")
                and isinstance(item.get("policy_version"), str) and item.get("policy_version")]
    refs = sorted({item["evidence_id"] for item in verified})
    provenance = [{
        "evidence_id": item["evidence_id"],
        "source_id": item["source_id"],
        "source_revision": item["source_revision"],
        "observed_at": item["observed_at"],
        "verifier": item["verifier"],
        "policy_version": item["policy_version"],
        "coverage": item.get("coverage", "unknown"),
    } for item in sorted(verified, key=lambda x: x["evidence_id"])]
    limitations: list[str] = []
    outcome = "inconclusive"
    rationale = "Evidence is missing, stale, inaccessible, unverified, or outside the claim scope."

    if kind in CLAIM_SUPPORT:
        asserted = claim.get("asserted_state")
        if asserted not in CLAIM_SUPPORT:
            raise ValueError("asserted_state is not a supported lifecycle state")
        states = [item.get("state") for item in verified if item.get("state") in CLAIM_SUPPORT or item.get("state") in STATUS_STATES]
        if not verified:
            limitations.append("No fresh, verified evidence matches the claim scope.")
        else:
            supporting = [state for state in states if state in CLAIM_SUPPORT[asserted]]
            contradicting = [state for state in states if state not in CLAIM_SUPPORT[asserted]]
            if supporting and contradicting:
                outcome = "inconclusive"
                rationale = "Fresh verified evidence conflicts within the same claim scope."
                limitations.append("Conflicting lifecycle observations require reconciliation by the domain owner.")
            elif supporting:
                outcome = "supported"
                rationale = "Fresh, verified, same-scope evidence supports the asserted lifecycle state."
            elif states and all(state in PRECEDES[asserted] for state in states):
                outcome = "overstated"
                rationale = "The asserted lifecycle state is later or stronger than every verified state in scope."
                limitations.append("Later lifecycle states require their own evidence; earlier states do not imply them.")
            else:
                limitations.append("No recognized lifecycle state is established by the evidence.")
    elif kind in STATUS_STATES - {"mergeable"}:
        matching = [item for item in verified if item.get("state") == kind]
        if matching and len(matching) == len(verified) and all(item.get("coverage") == "complete" for item in matching):
            outcome = "supported"
            rationale = "Fresh, verified evidence explicitly records the asserted non-success state."
        else:
            limitations.append("This state requires an exact, fresh, verified evidence match; no state transition is inferred.")
    elif kind in NEGATIVE_KINDS:
        if not verified:
            limitations.append("Absence claims require complete, fresh, verified evidence for the same scope.")
        else:
            progress_states = {
                "no_work": {"started", "running", "completed", "verified", "integrated", "merged", "released", "deployed", "activated"},
                "not_started": {"started", "running", "completed", "verified", "integrated", "merged", "released", "deployed", "activated"},
                "not_completed": {"completed", "verified", "integrated", "merged", "released", "deployed", "activated"},
                "not_verified": {"verified", "integrated", "merged", "released", "deployed", "activated"},
                "not_integrated": {"integrated", "merged", "released", "deployed", "activated"},
                "not_merged": {"merged", "released", "deployed", "activated"},
                "not_deployed": {"deployed", "activated"},
            }[kind]
            observed_states = [item.get("state") for item in verified]
            if any(state not in KNOWN_STATES for state in observed_states):
                limitations.append("Unknown evidence states cannot establish a negative or absence claim.")
            elif any(state in progress_states for state in observed_states):
                outcome = "understated"
                rationale = "The negative claim omits verified positive progress in the same scope."
            elif all(item.get("coverage") == "complete" for item in verified):
                outcome = "supported"
                rationale = "Complete, fresh, verified evidence supports the negative claim for this scope."
            else:
                limitations.append("Partial evidence cannot establish absence.")
    else:
        limitations.append("Unsupported claim kind; no generic language inference is permitted.")

    if any(item.get("coverage") != "complete" for item in verified):
        if outcome in {"supported", "overstated"}:
            outcome = "inconclusive"
            rationale = "Evidence coverage is partial; a complete-scope conclusion is not justified."
        limitations.append("One or more evidence items report partial or unknown coverage.")

    return {
        "claim_id": claim_id,
        "claim_text": text,
        "scope": scope,
        "kind": kind,
        "finding": outcome,
        "evidence_refs": refs,
        "evidence_provenance": provenance,
        "limitations": limitations,
        "rationale": rationale,
        "evaluator_version": VERSION,
        "read_only": True,
    }

def evaluate(payload: Mapping[str, Any]) -> dict[str, Any]:
    claims, evidence = payload.get("claims"), payload.get("evidence")
    if not isinstance(claims, list) or not isinstance(evidence, list):
        raise ValueError("claims and evidence must be arrays")
    if any(not isinstance(x, dict) for x in claims + evidence):
        raise ValueError("claims and evidence entries must be objects")
    findings = [evaluate_claim(claim, evidence) for claim in claims]
    return {
        "schema_version": "1.0",
        "evaluator_version": VERSION,
        "read_only": True,
        "summary": {name: sum(x["finding"] == name for x in findings)
                    for name in ("supported", "overstated", "understated", "inconclusive")},
        "findings": findings,
    }

def main() -> int:
    try:
        payload = json.load(sys.stdin)
        print(json.dumps(evaluate(payload), indent=2, sort_keys=True))
    except (json.JSONDecodeError, ValueError, TypeError):
        print('{"error":"claim calibration input rejected","read_only":true}', file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
