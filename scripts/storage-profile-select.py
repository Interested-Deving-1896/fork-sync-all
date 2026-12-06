#!/usr/bin/env python3
"""Deterministic, offline storage-tier evaluator for Always-On orchestration.

Consumes already supplied, immutable policy/profile evidence. It performs no
probes, network requests, reservations, mounts, allocation, cleanup or data moves.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


class SelectionError(ValueError):
    pass


def _nonnegative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SelectionError(f"{field} must be a non-negative integer")
    return value


def evaluate(document: dict[str, Any]) -> dict[str, Any]:
    policy = document.get("policy")
    profiles = document.get("profiles")
    if not isinstance(policy, dict) or not isinstance(profiles, dict):
        raise SelectionError("input must contain policy object and profiles object")
    if policy.get("schema_version") != "1.0" or policy.get("selection_mode") != "lowest_eligible":
        raise SelectionError("unsupported policy schema or selection mode")
    requirements = policy.get("requirements")
    tiers = policy.get("tiers")
    transition = policy.get("transition_policy")
    if not isinstance(requirements, dict) or not isinstance(tiers, list) or not tiers:
        raise SelectionError("policy requirements and non-empty tiers are required")
    if not isinstance(transition, dict) or not isinstance(transition.get("chain_enabled"), bool):
        raise SelectionError("explicit transition_policy.chain_enabled is required")
    if transition.get("data_movement") != "never_implicit":
        raise SelectionError("implicit data movement is forbidden")
    minimum = _nonnegative_int(requirements.get("minimum_capacity_bytes"), "minimum_capacity_bytes")
    durability = requirements.get("durability", "unknown")
    accepts_volatile = requirements.get("accepts_volatile") is True
    if durability in {"persistent", "replicated"} and accepts_volatile:
        raise SelectionError("accepts_volatile cannot override persistent durability")
    ranks = [tier.get("rank") for tier in tiers if isinstance(tier, dict)]
    if len(ranks) != len(tiers) or any(isinstance(rank, bool) or not isinstance(rank, int) or rank < 0 for rank in ranks):
        raise SelectionError("each tier requires a non-negative integer rank")
    if len(set(ranks)) != len(ranks):
        raise SelectionError("tier ranks must be unique")

    candidates = []
    for tier in sorted(tiers, key=lambda item: item["rank"]):
        ref = tier.get("profile_ref")
        profile = profiles.get(ref) if isinstance(ref, str) else None
        reasons = []
        if not isinstance(profile, dict):
            reasons.append("profile-unavailable")
        else:
            freshness = profile.get("freshness", {})
            if freshness.get("state") != "fresh":
                reasons.append("profile-not-fresh")
            provenance = profile.get("provenance", {})
            evidence_state = provenance.get("source_kind", profile.get("evidence_state"))
            eligible_evidence = tier.get("eligible_evidence_states", [])
            if not isinstance(eligible_evidence, list) or evidence_state not in eligible_evidence:
                reasons.append("evidence-state-ineligible")
            capacity = profile.get("capacity", {})
            headroom = capacity.get("headroom_bytes")
            try:
                headroom = _nonnegative_int(headroom, "headroom_bytes")
            except SelectionError:
                headroom = -1
            required_headroom = max(minimum, _nonnegative_int(tier.get("minimum_headroom_bytes", 0), "minimum_headroom_bytes"))
            if headroom < required_headroom:
                reasons.append("insufficient-headroom")
            if not set(tier.get("required_capabilities", [])).issubset(set(profile.get("capabilities", []))):
                reasons.append("capability-mismatch")
            storage_class = tier.get("storage_class")
            if storage_class == "ram":
                if not accepts_volatile:
                    reasons.append("volatile-storage-not-permitted")
                if durability not in {"ephemeral", "none"}:
                    reasons.append("durability-requirement-not-met")
                if profile.get("volatility") != "volatile" or profile.get("persistence") != "none":
                    reasons.append("ram-volatility-contract-mismatch")
                if profile.get("memory_pressure", {}).get("state") in {"critical", "unknown", "unavailable"}:
                    reasons.append("memory-pressure-ineligible")
                if profile.get("visibility", {}).get("scope") in {None, "unknown"}:
                    reasons.append("visibility-unverified")
            elif durability in {"persistent", "replicated"}:
                if storage_class != "persistent" or profile.get("durability") not in {"persistent", "replicated"}:
                    reasons.append("durability-requirement-not-met")
        candidates.append({
            "rank": tier["rank"],
            "profile_ref": ref,
            "storage_class": tier.get("storage_class"),
            "eligible": not reasons,
            "reasons": reasons,
        })

    selected = next((item for item in candidates if item["eligible"]), None)
    eligible_chain = [item["profile_ref"] for item in candidates if item["eligible"]]
    if not transition["chain_enabled"] and eligible_chain:
        eligible_chain = eligible_chain[:1]
    return {
        "schema_version": "1.0",
        "policy_id": policy.get("policy_id"),
        "policy_revision": policy.get("revision"),
        "selection_mode": "lowest_eligible",
        "selected_profile_ref": selected["profile_ref"] if selected else None,
        "selected_rank": selected["rank"] if selected else None,
        "status": "selected" if selected else "unavailable",
        "eligible_chain": eligible_chain,
        "evaluated_tiers": candidates,
        "durability_downgrade": "forbidden",
        "execution": {
            "network_accessed": False,
            "mutation_enabled": False,
            "storage_allocated": False,
            "data_moved": False,
            "authorization_granted": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="JSON file with policy and profiles")
    args = parser.parse_args()
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            raise SelectionError("input must be a JSON object")
        result = evaluate(document)
    except (OSError, json.JSONDecodeError, SelectionError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["status"] == "selected" else 3


if __name__ == "__main__":
    raise SystemExit(main())
