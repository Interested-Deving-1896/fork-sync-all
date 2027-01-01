#!/usr/bin/env python3
"""Normalize authenticated GitHub workflow_job events for future AIE planning.

This boundary is deliberately offline: it does not contact GitHub or Incus,
schedule a runner, trust labels as capabilities, or provision resources.
The caller must verify the GitHub webhook HMAC before setting
signature_verified=True.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+-]{0,127}$")


class IntentError(ValueError):
    """Raised when an event cannot safely be normalized."""


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise IntentError(f"{field} must be a positive integer")
    return value


def normalize_workflow_job_event(
    payload: Any, *, event_name: str, signature_verified: bool
) -> dict[str, Any]:
    """Return a side-effect-free, immutable-source job intent.

    Labels are preserved as untrusted hints only. No runner class, Incus
    profile, image, resource limit, project, or capability is inferred.
    """
    if signature_verified is not True:
        raise IntentError("webhook signature must be verified by the caller")
    if event_name != "workflow_job":
        raise IntentError("only workflow_job events are accepted")
    if not isinstance(payload, dict):
        raise IntentError("payload must be an object")

    action = payload.get("action")
    if action != "queued":
        return {
            "contract_version": "1.0.0",
            "decision": "ignored",
            "reason": "workflow_job_action_not_queued",
            "side_effects": False,
        }

    job = payload.get("workflow_job")
    repository = payload.get("repository")
    if not isinstance(job, dict) or not isinstance(repository, dict):
        raise IntentError("workflow_job and repository objects are required")

    repo_name = repository.get("full_name")
    if not isinstance(repo_name, str) or not re.fullmatch(
        r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo_name
    ):
        raise IntentError("repository.full_name is invalid")
    repo_id = _positive_int(repository.get("id"), "repository.id")
    job_id = _positive_int(job.get("id"), "workflow_job.id")
    run_id = _positive_int(job.get("run_id"), "workflow_job.run_id")
    run_attempt = _positive_int(job.get("run_attempt", 1), "workflow_job.run_attempt")

    head_sha = job.get("head_sha")
    if not isinstance(head_sha, str) or not _SHA.fullmatch(head_sha):
        raise IntentError("workflow_job.head_sha must be a full immutable Git object ID")

    name = job.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > 256:
        raise IntentError("workflow_job.name must be a non-empty bounded string")

    labels = job.get("labels")
    if not isinstance(labels, list) or len(labels) > 64:
        raise IntentError("workflow_job.labels must be an array of at most 64 labels")
    if any(not isinstance(label, str) or not _LABEL.fullmatch(label) for label in labels):
        raise IntentError("workflow_job.labels contains an invalid label")
    if len(labels) != len(set(labels)):
        raise IntentError("workflow_job.labels must be unique")

    return {
        "contract_version": "1.0.0",
        "decision": "accepted_for_target_planning",
        "side_effects": False,
        "source": {
            "repository": repo_name,
            "repository_id": repo_id,
            "commit": head_sha,
        },
        "job": {
            "job_key": f"github-{repo_id}-{job_id}-{run_attempt}",
            "workflow_job_id": job_id,
            "workflow_run_id": run_id,
            "run_attempt": run_attempt,
            "name": name,
            "labels_untrusted": labels,
        },
        "provisioning": "not_requested",
        "target_descriptor": None,
        "reason": "BDFS target resolution and AIE admission are separate required stages",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path, help="JSON webhook payload file")
    parser.add_argument("--event", required=True, help="verified GitHub event name")
    parser.add_argument(
        "--signature-verified",
        action="store_true",
        help="assert that the caller already verified X-Hub-Signature-256",
    )
    args = parser.parse_args()
    try:
        payload = json.loads(args.payload.read_text(encoding="utf-8"))
        result = normalize_workflow_job_event(
            payload, event_name=args.event, signature_verified=args.signature_verified
        )
    except (OSError, json.JSONDecodeError, IntentError) as exc:
        print(json.dumps({"decision": "rejected", "side_effects": False,
                          "reason": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["decision"] in {"ignored", "accepted_for_target_planning"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
