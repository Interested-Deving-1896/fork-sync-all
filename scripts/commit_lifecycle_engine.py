#!/usr/bin/env python3
"""Read-only, provider-neutral aggregation of commit lifecycle evidence."""
from __future__ import annotations
import argparse, json, re, sys
from datetime import datetime
from pathlib import Path

SCHEMA_VERSION = "1.0"
FAILURES = {"failure", "failed", "error"}
PENDING = {"created", "queued", "in_progress", "pending", "requested", "scheduled", "running", "waiting", "preparing", "waiting_for_resource"}
ATTENTION = {"action_required", "timed_out", "cancelled", "canceled", "neutral", "skipped", "manual", "startup_failure", "stale"}
SUCCESS = {"success", "passed"}

def aggregate(observation: dict) -> dict:
    if not isinstance(observation, dict):
        observation = {}
        root_error = ["observation must be a JSON object"]
    else:
        root_error = []
    required = {"schema_version", "provider", "repository", "commit_sha", "observed_at",
                "collection_complete", "check_runs", "commit_statuses", "errors"}
    raw_errors = observation.get("errors", [])
    errors = root_error + (list(raw_errors) if isinstance(raw_errors, list) and all(isinstance(x, str) for x in raw_errors) else ["errors must be an array of strings"])
    missing = sorted(required - observation.keys())
    if missing: errors.append("missing required fields: " + ", ".join(missing))
    sha = observation.get("commit_sha", "")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        errors.append("commit_sha must be a full 40-character hexadecimal SHA")
    if observation.get("schema_version") != SCHEMA_VERSION:
        errors.append("unsupported or missing schema_version")
    provider = observation.get("provider")
    if not isinstance(provider, str) or not provider.strip():
        errors.append("provider must be a non-empty string")
    repository = observation.get("repository")
    segments = repository.split("/") if isinstance(repository, str) else []
    if (len(segments) < 2 or any(not part or part in {".", ".."} or "\\" in part
                                 or any(char.isspace() for char in part) for part in segments)):
        errors.append("repository must be a safe provider-qualified namespace/project path")
    observed_at = observation.get("observed_at")
    if not isinstance(observed_at, str) or not observed_at.strip():
        errors.append("observed_at must be an ISO-8601 date-time string")
    else:
        try:
            parsed = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise ValueError("timezone required")
        except ValueError:
            errors.append("observed_at must be a timezone-qualified ISO-8601 date-time string")
    extra = sorted(observation.keys() - required)
    if extra:
        errors.append("unexpected fields: " + ", ".join(extra))
    if not isinstance(observation.get("check_runs", []), list) or not isinstance(observation.get("commit_statuses", []), list):
        errors.append("check_runs and commit_statuses must be arrays")
    if not isinstance(observation.get("collection_complete"), bool):
        errors.append("collection_complete must be a boolean")
    checks = observation.get("check_runs") if isinstance(observation.get("check_runs"), list) else []
    statuses = observation.get("commit_statuses") if isinstance(observation.get("commit_statuses"), list) else []
    evidence, seen = [], set()
    for item in checks:
        if (not isinstance(item, dict)
                or not isinstance(item.get("name"), str) or not item["name"].strip()
                or not isinstance(item.get("status"), str) or not item["status"].strip()
                or ("conclusion" in item and item["conclusion"] is not None and not isinstance(item["conclusion"], str))
                or ("details_url" in item and item["details_url"] is not None and not isinstance(item["details_url"], str))):
            errors.append("malformed check-run record"); continue
        state = (item.get("conclusion") or item.get("status")).lower()
        evidence.append({"source":"check_run","name":item["name"],"state":state,"url":item.get("details_url")})
    for item in statuses:
        if (not isinstance(item, dict)
                or not isinstance(item.get("context"), str) or not item["context"].strip()
                or not isinstance(item.get("state"), str) or not item["state"].strip()
                or ("target_url" in item and item["target_url"] is not None and not isinstance(item["target_url"], str))
                or ("updated_at" in item and item["updated_at"] is not None and not isinstance(item["updated_at"], str))):
            errors.append("malformed commit-status record"); continue
        context = item["context"]
        if context in seen:
            errors.append("duplicate commit-status context: " + context); continue
        seen.add(context)
        evidence.append({"source":"commit_status","name":context,"state":str(item["state"]).lower(),"url":item.get("target_url")})
    failures = [e for e in evidence if e["state"] in FAILURES]
    pending = [e for e in evidence if e["state"] in PENDING]
    attention = [e for e in evidence if e["state"] in ATTENTION]
    unknown = [e for e in evidence if e["state"] not in FAILURES | PENDING | ATTENTION | SUCCESS]
    complete = observation.get("collection_complete") is True and not errors
    if not complete: classification = "incomplete"
    elif failures: classification = "failure"
    elif pending: classification = "pending"
    elif attention: classification = "attention_required"
    elif unknown: classification = "unknown"
    elif not evidence: classification = "no_status"
    else: classification = "success"
    return {"schema_version":SCHEMA_VERSION,"provider":observation.get("provider"),
        "repository":observation.get("repository"),"commit_sha":sha,"classification":classification,
        "is_verified_success":classification=="success","collection_complete":complete,
        "evidence_count":len(evidence),"failure_count":len(failures),"pending_count":len(pending),
        "attention_count":len(attention),"unknown_count":len(unknown),"errors":errors,"evidence":evidence}

def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",required=True,help="JSON observation file; no network access is performed")
    parser.add_argument("--expected-sha",help="Require an exact full SHA match")
    args=parser.parse_args()
    try:
        observation=json.loads(Path(args.input).read_text(encoding="utf-8"))
        result=aggregate(observation)
        if args.expected_sha and result["commit_sha"].lower()!=args.expected_sha.lower():
            result["classification"]="incomplete"; result["is_verified_success"]=False
            result["collection_complete"]=False
            result["errors"].append("observed commit SHA does not match expected SHA")
        print(json.dumps(result,indent=2,sort_keys=True))
        return 0 if result["classification"]=="success" else 2
    except (OSError,json.JSONDecodeError,TypeError,AttributeError) as exc:
        print(json.dumps({"classification":"incomplete","is_verified_success":False,"errors":[str(exc)]},indent=2))
        return 2

if __name__=="__main__": raise SystemExit(main())
