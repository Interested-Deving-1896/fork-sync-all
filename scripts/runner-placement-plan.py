#!/usr/bin/env python3
"""Deterministic, plan-only runner placement simulator.

Inputs are explicit JSON snapshots. This tool never dispatches, reserves,
provisions, changes labels, or writes runner state. Missing/stale observations
fail closed. It deliberately keeps API quota outside compute scheduling.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


class PlanningError(ValueError):
    pass


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PlanningError(f"cannot read JSON input {path}: {exc}") from exc


def parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def resource_fits(required: dict[str, Any], available: dict[str, Any]) -> bool:
    for key in ("cpu_cores", "memory_gib", "disk_gib"):
        need = required.get(key)
        have = available.get(key)
        if need is None or have is None or not isinstance(need, (int, float)) or not isinstance(have, (int, float)):
            return False
        if need > have:
            return False
    accelerator = required.get("accelerator", "none")
    return accelerator == "none" or accelerator == available.get("accelerator")


def subtract_resources(available: dict[str, Any], required: dict[str, Any]) -> dict[str, Any]:
    result = dict(available)
    for key in ("cpu_cores", "memory_gib", "disk_gib"):
        result[key] = available[key] - required[key]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=Path("config/runner-profiles.yml"))
    parser.add_argument("--contracts", type=Path, required=True, help="JSON array of execution contracts")
    parser.add_argument("--runners", type=Path, required=True, help="JSON array of observed runner snapshots")
    parser.add_argument("--now", required=True, help="UTC ISO-8601 timestamp for deterministic freshness checks")
    parser.add_argument("--max-age-seconds", type=int, default=300)
    args = parser.parse_args()

    try:
        profiles_doc = yaml.safe_load(args.profiles.read_text(encoding="utf-8"))
        contracts = load_json(args.contracts)
        runners = load_json(args.runners)
        now = parse_time(args.now)
        if not isinstance(profiles_doc, dict) or not isinstance(profiles_doc.get("profiles"), dict):
            raise PlanningError("profile catalogue must contain a profiles mapping")
        if not isinstance(contracts, list) or not isinstance(runners, list):
            raise PlanningError("contracts and runners must be JSON arrays")
        if now is None or args.max_age_seconds < 0:
            raise PlanningError("--now must be timezone-aware ISO-8601 and max age non-negative")

        profiles = profiles_doc["profiles"]
        runner_state: list[dict[str, Any]] = []
        for raw in runners:
            if not isinstance(raw, dict):
                raise PlanningError("each runner observation must be an object")
            observed = parse_time(raw.get("observed_at"))
            age = int((now - observed).total_seconds()) if observed else None
            fresh = age is not None and 0 <= age <= args.max_age_seconds
            runner_state.append({
                **raw,
                "_fresh": fresh,
                "_available_resources": dict(raw.get("available_resources") or {}),
                "_slots_remaining": max(0, int(raw.get("concurrency_total", 0)) - int(raw.get("concurrency_used", 0))),
            })

        # FSA priority tiers follow config/workflow-priority-tiers.yml:
        # tier 1 is critical/highest priority; tier 4 is low. Older requests
        # win within a tier, with engine_id as the deterministic final tie-break.
        def request_key(item: Any) -> tuple[Any, ...]:
            if not isinstance(item, dict):
                return (5, float("inf"), "")
            submitted = parse_time(item.get("submitted_at"))
            stamp = submitted.timestamp() if submitted else float("inf")
            priority = item.get("priority", 3)
            if not isinstance(priority, int) or isinstance(priority, bool) or priority not in {1, 2, 3, 4}:
                priority = 3
            return (priority, stamp, str(item.get("engine_id", "")))

        decisions = []
        for contract in sorted(contracts, key=request_key):
            if not isinstance(contract, dict):
                decisions.append({"engine_id": None, "decision": "defer", "reason": "invalid-contract"})
                continue
            engine = contract.get("engine_id")
            profile_name = contract.get("profile")
            profile = profiles.get(profile_name) if isinstance(profile_name, str) else None
            if not isinstance(profile, dict):
                decisions.append({"engine_id": engine, "decision": "defer", "reason": "unknown-profile"})
                continue
            if contract.get("mode") == "mutating" and (
                contract.get("requires_approval") is not True
                or contract.get("credential_scope") not in {"environment-scoped", "explicitly-scoped-write"}
            ):
                decisions.append({"engine_id": engine, "decision": "defer", "reason": "mutation-not-authorized"})
                continue
            if contract.get("trust") == "untrusted-input" and (
                contract.get("credential_scope") != "none"
                or not set(contract.get("side_effects", [])) <= {"plan", "read", "analysis"}
            ):
                decisions.append({"engine_id": engine, "decision": "defer", "reason": "untrusted-input-boundary-violation"})
                continue
            if contract.get("trust") != profile.get("trust"):
                decisions.append({"engine_id": engine, "decision": "defer", "reason": "trust-profile-mismatch"})
                continue
            if contract.get("network") is not None and contract.get("network") != profile.get("network"):
                decisions.append({"engine_id": engine, "decision": "defer", "reason": "network-policy-mismatch"})
                continue
            if not set(contract.get("side_effects", [])) <= set(profile.get("side_effects", [])):
                decisions.append({"engine_id": engine, "decision": "defer", "reason": "side-effects-exceed-profile"})
                continue
            required = contract.get("resources")
            if not isinstance(required, dict):
                decisions.append({"engine_id": engine, "decision": "defer", "reason": "resource-envelope-missing"})
                continue

            candidates = []
            stale_seen = False
            for runner in runner_state:
                if runner.get("profile") != profile_name or runner.get("online") is not True:
                    continue
                if not runner["_fresh"]:
                    stale_seen = True
                    continue
                if runner.get("trust") != contract.get("trust"):
                    continue
                if runner.get("isolation") != profile.get("isolation"):
                    continue
                if runner.get("architecture") not in profile.get("architecture", []):
                    continue
                if runner["_slots_remaining"] < 1:
                    continue
                if not resource_fits(required, runner["_available_resources"]):
                    continue
                total = runner.get("total_resources") or runner["_available_resources"]
                used_cpu = max(0, total.get("cpu_cores", 0) - runner["_available_resources"].get("cpu_cores", 0))
                cpu_ratio = used_cpu / max(1, total.get("cpu_cores", 1))
                candidates.append((cpu_ratio, str(runner.get("runner_id", "")), runner))

            if not candidates:
                decisions.append({
                    "engine_id": engine,
                    "decision": "defer",
                    "reason": "stale-capacity" if stale_seen else "no-compatible-capacity",
                })
                continue
            _, _, selected = sorted(candidates, key=lambda item: (item[0], item[1]))[0]
            selected["_available_resources"] = subtract_resources(selected["_available_resources"], required)
            selected["_slots_remaining"] -= 1
            decisions.append({
                "engine_id": engine,
                "decision": "place",
                "runner_id": selected.get("runner_id"),
                "profile": profile_name,
                "reason": "compatible-fresh-capacity",
            })

        print(json.dumps({
            "schema_version": 1,
            "mode": "plan-only",
            "side_effects": [],
            "dispatch_performed": False,
            "runner_state_persisted": False,
            "decisions": decisions,
        }, indent=2, sort_keys=True))
        return 0
    except (PlanningError, OSError, yaml.YAMLError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
