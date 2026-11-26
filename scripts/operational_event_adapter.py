#!/usr/bin/env python3
"""Convert pipeline-telemetry trace artifacts into provider-neutral FSA events."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any


def parse_time(value: str | None) -> dt.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def event_status(conclusion: str | None) -> str:
    return {
        "success": "success", "failure": "failure", "cancelled": "cancelled",
        "timed_out": "failure", "action_required": "unknown",
        "neutral": "success", "skipped": "skipped",
        "in_progress": "in_progress", "queued": "queued",
    }.get(conclusion or "", "unknown")


def stable_id(*parts: Any) -> str:
    raw = ":".join(str(part or "") for part in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def convert_runner_snapshot(snapshot: dict[str, Any], now: dt.datetime | None = None,
                            max_age_seconds: int = 1800) -> list[dict[str, Any]]:
    """Normalize a sanitized runner-status snapshot into capacity and queue events."""
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1:
        raise ValueError("runner snapshot must use schema_version 1")
    counts = snapshot.get("counts")
    if not isinstance(counts, dict):
        raise ValueError("runner snapshot is missing counts")
    observed = parse_time(snapshot.get("observed_at"))
    current = now or dt.datetime.now(dt.timezone.utc)
    age = max(0.0, (current - observed).total_seconds()) if observed else None
    freshness = ("fresh" if age is not None and age <= max_age_seconds
                 else "stale" if age is not None else "unknown")
    completeness = snapshot.get("completeness", "unknown")
    completeness = completeness if completeness in {"complete", "partial", "unavailable", "unknown"} else "unknown"
    health = snapshot.get("health_state", "unknown")
    status = ({"healthy": "success", "unhealthy": "failure"}.get(health, "unknown")
             if completeness == "complete" else "unknown")
    captured = (observed or current).isoformat().replace("+00:00", "Z")
    evidence_item = {"kind": "local_record", "reference": "runner-status.json"}
    if observed:
        evidence_item["captured_at"] = captured
    evidence = [evidence_item]
    base = {
        "schema_version": 1,
        "source": {"engine": "monitoring-observability", "provider": "generic",
                   "collector": "runner-status.sh"},
        "observed_at": captured,
        "freshness": {"state": freshness, **({"age_seconds": age} if age is not None else {})},
        "completeness": {"state": completeness},
        "evidence": evidence,
        "collection_errors": [str(x)[:240] for x in snapshot.get("collection_errors", [])],
        "attributes": {"source_timestamp_state": "known" if observed else "unknown",
                       "converted_at": current.isoformat().replace("+00:00", "Z")},
    }
    organization = snapshot.get("organization")
    if organization:
        base["attributes"]["organization"] = str(organization)
    in_progress = int(counts.get("in_progress", 0))
    queued = int(counts.get("queued", 0))
    runner = {
        "in_progress_count": in_progress,
        "queued_count": queued,
        "oldest_queued_age_seconds": max(0, float(snapshot.get("oldest_queue_age_min", 0)) * 60),
    }
    events = []
    for event_type, event_status_value, attrs in (
        ("runner.capacity", status, {"quota_remaining": snapshot.get("quota_remaining")}),
        ("runner.queue", "unknown" if completeness != "complete" else ("queued" if queued else "success"),
         {"workflow_group_count": len(snapshot.get("workflows", []))}),
    ):
        event = dict(base)
        event.update({
            "event_id": stable_id(organization, snapshot.get("observed_at"), event_type),
            "event_type": event_type,
            "status": event_status_value,
            "runner": runner,
            "attributes": {**base.get("attributes", {}), **{k: v for k, v in attrs.items() if v is not None}},
        })
        events.append(event)
    return events


def convert(trace_doc: dict[str, Any], repository: str, now: dt.datetime | None = None,
            max_age_seconds: int = 3600) -> list[dict[str, Any]]:
    if isinstance(trace_doc, dict) and "counts" in trace_doc:
        return convert_runner_snapshot(trace_doc, now=now, max_age_seconds=max_age_seconds)
    if not isinstance(trace_doc, dict) or not isinstance(trace_doc.get("trace"), dict):
        raise ValueError("input must contain a trace object or runner snapshot")
    if "/" not in repository or any(not part for part in repository.split("/", 1)):
        raise ValueError("repository must be owner/name")

    trace = trace_doc["trace"]
    if not trace.get("run_id"):
        raise ValueError("trace is missing a workflow run_id")
    jobs = trace.get("jobs")
    if not isinstance(jobs, list):
        raise ValueError("trace jobs must be an array")
    generated = parse_time(trace_doc.get("generated_at"))
    current = now or dt.datetime.now(dt.timezone.utc)
    observed = generated or current
    age = max(0.0, (current - observed).total_seconds()) if generated else None
    freshness_state = ("fresh" if age is not None and age <= max_age_seconds
                       else "stale" if age is not None else "unknown")
    repo_owner, repo_name = repository.split("/", 1)
    source = {"engine": "monitoring-observability", "provider": "github",
              "collector": "pipeline-telemetry.sh"}
    evidence_ref = trace.get("url") or (
        f"https://github.com/{repository}/actions/runs/{trace.get('run_id', '')}"
    )
    evidence_item = {"kind": "workflow_run", "reference": evidence_ref}
    if generated:
        evidence_item["captured_at"] = generated.isoformat().replace("+00:00", "Z")
    evidence = [evidence_item]
    base = {
        "schema_version": 1,
        "source": source,
        "repository": {"provider": "github", "owner": repo_owner, "name": repo_name},
        "observed_at": observed.isoformat().replace("+00:00", "Z"),
        "freshness": {"state": freshness_state, **({"age_seconds": age} if age is not None else {})},
        "completeness": {
            "state": "unknown" if not jobs else "partial" if len(jobs) >= 100 else "complete",
            "collected_items": len(jobs),
        },
        "evidence": evidence,
        "attributes": {"source_timestamp_state": "known" if generated else "unknown",
                       "converted_at": current.isoformat().replace("+00:00", "Z")},
    }
    events: list[dict[str, Any]] = []

    def emit(event_type: str, identity: Any, status: str, workflow: dict[str, Any],
             attributes: dict[str, Any], started: str | None = None,
             completed: str | None = None) -> None:
        event = dict(base)
        event.update({
            "event_id": stable_id(repository, trace.get("run_id"), trace.get("run_attempt"),
                                  event_type, identity),
            "event_type": event_type,
            "status": status,
            "workflow": {k: v for k, v in workflow.items() if v not in (None, "")},
            "attributes": {**base.get("attributes", {}), **{k: v for k, v in attributes.items()
                           if isinstance(v, (str, int, float, bool)) or v is None}},
        })
        if started:
            event["started_at"] = started
        if completed:
            event["completed_at"] = completed
        events.append(event)

    workflow = {
        "run_id": trace.get("run_id"), "run_attempt": trace.get("run_attempt"),
        "workflow_id": trace.get("workflow_id"), "workflow_name": trace.get("name"),
        "commit_sha": trace.get("sha"), "ref": trace.get("ref"), "url": trace.get("url"),
    }
    emit("workflow.run", trace.get("run_id"), event_status(trace.get("conclusion")),
         workflow, {"run_number": trace.get("run_number"), "actor": trace.get("actor"),
                    "event": trace.get("event"), "duration_seconds": trace.get("duration_s")},
         trace.get("started_at"), trace.get("completed_at"))

    for job_index, job in enumerate(jobs):
        if not isinstance(job, dict):
            raise ValueError(f"trace job at index {job_index} must be an object")
        steps = job.get("steps", [])
        if not isinstance(steps, list):
            raise ValueError(f"trace job at index {job_index} steps must be an array")
        if not all(isinstance(step, dict) for step in steps):
            raise ValueError(f"trace job at index {job_index} contains a non-object step")
        job_workflow = {**workflow, "job_id": job.get("id"), "job_name": job.get("name")}
        emit("workflow.job", job.get("id"), event_status(job.get("conclusion")), job_workflow,
             {"runner_name": job.get("runner_name"), "runner_os": job.get("runner_os"),
              "duration_seconds": job.get("duration_s")},
             job.get("started_at"), job.get("completed_at"))
        for step in steps:
            step_workflow = {**job_workflow, "step_number": step.get("number"),
                             "step_name": step.get("name")}
            emit("workflow.step", f"{job.get('id')}:{step.get('number')}",
                 event_status(step.get("conclusion")), step_workflow,
                 {"action_phase": step.get("action_phase"), "action_name": step.get("action_name"),
                  "action_ref": step.get("action_ref"), "duration_seconds": step.get("duration_s"),
                  "log_total": (step.get("log_summary") or {}).get("total"),
                  "log_errors": (step.get("log_summary") or {}).get("errors"),
                  "log_warnings": (step.get("log_summary") or {}).get("warnings")},
                 step.get("started_at"), step.get("completed_at"))
    return events


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="pipeline trace JSON")
    parser.add_argument("--repository", default="", help="GitHub owner/name (required for workflow traces)")
    parser.add_argument("--output", type=Path, help="write JSONL here; stdout if omitted")
    args = parser.parse_args()
    document = json.loads(args.input.read_text(encoding="utf-8"))
    events = convert(document, args.repository)
    rendered = "".join(json.dumps(event, sort_keys=True) + "\n" for event in events)
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
