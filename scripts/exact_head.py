#!/usr/bin/env python3
"""Evaluate whether required CI evidence applies to one exact commit head.

This is an offline, read-only evaluator. Provider adapters must supply captured
observations; this module never contacts a forge or starts/cancels workflows.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

FULL_SHA = re.compile(r"^[0-9a-fA-F]{40,64}$")
SUCCESS = {"success"}
FAILURE = {"failure", "cancelled", "timed_out", "action_required", "startup_failure"}
NONTERMINAL = {"queued", "requested", "waiting", "pending", "in_progress"}


def _sha(value: Any, field: str, required: bool = True) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str) or not FULL_SHA.fullmatch(value):
        raise ValueError(f"{field} must be a full 40-64 character hexadecimal commit SHA")
    return value.lower()


def _time_key(value: Any) -> str:
    return value if isinstance(value, str) else ""


def evaluate(snapshot: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be an object")
    expected_head = _sha(snapshot.get("expected_head_sha"), "expected_head_sha")
    expected_base = _sha(snapshot.get("expected_base_sha"), "expected_base_sha", required=False)
    expected_pr = snapshot.get("pull_request_number")
    if expected_pr is not None and (isinstance(expected_pr, bool) or not isinstance(expected_pr, int) or expected_pr < 1):
        raise ValueError("pull_request_number must be a positive integer")
    required = snapshot.get("required_checks")
    observations = snapshot.get("observations")
    if not isinstance(required, list) or not required or any(not isinstance(x, str) or not x.strip() for x in required):
        raise ValueError("required_checks must be a non-empty list of names")
    if len(set(required)) != len(required):
        raise ValueError("required_checks must not contain duplicates")
    if not isinstance(observations, list) or any(not isinstance(x, dict) for x in observations):
        raise ValueError("observations must be a list of objects")
    pagination_complete = snapshot.get("pagination_complete", True)
    if not isinstance(pagination_complete, bool):
        raise ValueError("pagination_complete must be boolean")

    results = []
    for name in required:
        candidates = [o for o in observations if o.get("name") == name]
        if expected_pr is not None:
            candidates = [o for o in candidates if o.get("pull_request_number") in (None, expected_pr)]
        if not candidates:
            results.append({"name": name, "state": "missing", "evidence": []})
            continue

        parsed = []
        for item in candidates:
            head = _sha(item.get("head_sha"), f"observation[{name}].head_sha")
            base = _sha(item.get("base_sha"), f"observation[{name}].base_sha", required=False)
            if head != expected_head:
                continue
            if expected_base and base and base != expected_base:
                continue
            if expected_base and not base:
                continue
            status = item.get("status")
            conclusion = item.get("conclusion")
            if status not in {"queued", "requested", "waiting", "pending", "in_progress", "completed"}:
                raise ValueError(f"observation for {name} has unsupported status")
            if conclusion is not None and not isinstance(conclusion, str):
                raise ValueError(f"observation for {name} has invalid conclusion")
            parsed.append((item, status, conclusion))

        if not parsed:
            heads = [_sha(o.get("head_sha"), f"observation[{name}].head_sha") for o in candidates]
            bases = [_sha(o.get("base_sha"), f"observation[{name}].base_sha", required=False) for o in candidates]
            if all(h != expected_head for h in heads):
                state = "wrong_head"
            elif expected_base and all(b not in (None, expected_base) for b in bases):
                state = "wrong_base"
            else:
                state = "inconclusive"
            results.append({"name": name, "state": state, "evidence": [o.get("source_ref") for o in candidates if o.get("source_ref")]})
            continue

        # Select the newest observation deterministically. If the newest
        # timestamp/attempt has contradictory terminal conclusions, fail closed.
        parsed.sort(key=lambda x: (_time_key(x[0].get("observed_at")), int(x[0].get("run_attempt") or 0), str(x[0].get("run_id") or "")))
        newest = parsed[-1]
        newest_key = (_time_key(newest[0].get("observed_at")), int(newest[0].get("run_attempt") or 0))
        peers = [x for x in parsed if (_time_key(x[0].get("observed_at")), int(x[0].get("run_attempt") or 0)) == newest_key]
        peer_outcomes = {(x[1], x[2]) for x in peers}
        if len(peer_outcomes) > 1:
            state = "conflicting"
        else:
            _, status, conclusion = newest
            if status != "completed" or conclusion in NONTERMINAL:
                state = "in_progress"
            elif conclusion == "skipped":
                state = "skipped"
            elif conclusion in SUCCESS:
                state = "passed"
            elif conclusion in FAILURE:
                state = "failed"
            else:
                state = "inconclusive"
        results.append({
            "name": name,
            "state": state,
            "selected": {
                "head_sha": newest[0].get("head_sha"),
                "base_sha": newest[0].get("base_sha"),
                "run_id": newest[0].get("run_id"),
                "run_attempt": newest[0].get("run_attempt"),
                "observed_at": newest[0].get("observed_at"),
                "source_ref": newest[0].get("source_ref"),
                "status": newest[1],
                "conclusion": newest[2],
            },
        })

    states = [item["state"] for item in results]
    if any(s in {"failed", "wrong_head", "wrong_base", "skipped", "conflicting"} for s in states):
        overall = "failed"
    elif not pagination_complete or any(s != "passed" for s in states):
        overall = "inconclusive"
    else:
        overall = "verified_exact_head"
    return {
        "contract_version": "1.0",
        "engine": "verification.exact-head",
        "expected_head_sha": expected_head,
        "expected_base_sha": expected_base,
        "pull_request_number": expected_pr,
        "pagination_complete": pagination_complete,
        "state": overall,
        "checks": results,
        "limitations": [
            "Evaluation is limited to supplied observations and their source provenance.",
            "The evaluator does not collect provider data, verify provider pagination, or dispatch workflows.",
            "A passed result is only as trustworthy as the adapter's captured observations and declared required-check set.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Captured exact-head evidence JSON")
    parser.add_argument("--output", type=Path, help="Write result JSON to this path")
    args = parser.parse_args()
    try:
        result = evaluate(json.loads(args.input.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"exact-head: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if result["state"] == "verified_exact_head" else 1


if __name__ == "__main__":
    raise SystemExit(main())
