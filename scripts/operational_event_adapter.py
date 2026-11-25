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
    if not value:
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


def convert(trace_doc: dict[str, Any], repository: str, now: dt.datetime | None = None,
            max_age_seconds: int = 3600) -> list[dict[str, Any]]:
    if not isinstance(trace_doc, dict) or not isinstance(trace_doc.get("trace"), dict):
        raise ValueError("input must contain a trace object")
    if "/" not in repository or any(not part for part in repository.split("/", 1)):
        raise ValueError("repository must be owner/name")

    trace = trace_doc["trace"]
    if not trace.get("run_id"):
        raise ValueError("trace is missing a workflow run_id")
    jobs = trace.get("jobs")
    if not isinstance(jobs, list):
        raise ValueError("trace jobs must be an array")
    generated = parse_time(trace_doc.get("generated_at"))
    observed = generated or (now or dt.datetime.now(dt.timezone.utc))
    current = now or dt.datetime.now(dt.timezone.utc)
    age = max(0.0, (current - observed).total_seconds()) if generated else None
    freshness_state = ("fresh" if age is not None and age <= max_age_seconds
                       else "stale" if age is not None else "unknown")
    repo_owner, repo_name = repository.split("/", 1)
    source = {"engine": "monitoring-observability", "provider": "github",
              "collector": "pipeline-telemetry.sh"}
    evidence_ref = trace.get("url") or (
        f"https://github.com/{repository}/actions/runs/{trace.get('run_id', '')}"
    )
    evidence = [{"kind": "workflow_run", "reference": evidence_ref,
                 "captured_at": observed.isoformat().replace("+00:00", "Z")}]
    base = {
        "schema_version": 1,
        "source": source,
        "repository": {"provider": "github", "owner": repo_owner, "name": repo_name},
        "observed_at": observed.isoformat().replace("+00:00", "Z"),
        "freshness": {"state": freshness_state, **({"age_seconds": age} if age is not None else {})},
        "completeness": {\n            "state": "unknown" if not jobs else "partial" if len(jobs) >= 100 else "complete",\n            "collected_items": len(jobs),\n        },
        "evidence": evidence,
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
            "attributes": {k: v for k, v in attributes.items()
                           if isinstance(v, (str, int, float, bool)) or v is None},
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

    for job in jobs:
        job_workflow = {**workflow, "job_id": job.get("id"), "job_name": job.get("name")}
        emit("workflow.job", job.get("id"), event_status(job.get("conclusion")), job_workflow,
             {"runner_name": job.get("runner_name"), "runner_os": job.get("runner_os"),
              "duration_seconds": job.get("duration_s")},
             job.get("started_at"), job.get("completed_at"))
        for step in job.get("steps", []):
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
    parser.add_argument("--repository", required=True, help="GitHub owner/name")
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
