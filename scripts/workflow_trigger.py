#!/usr/bin/env python3
"""Deterministic offline evaluation of supplied workflow-trigger snapshots.

Consumes normalized records; does not parse YAML, query providers, dispatch,
activate triggers, or modify configuration.
"""
from __future__ import annotations
import fnmatch, hashlib, json
from collections.abc import Mapping
from typing import Any

SCHEMA_VERSION = "1.0.0"
SUPPORTED_PROVIDERS = {"github", "gitlab", "gitea", "forgejo"}
SUPPORTED_FIELDS = {"event_type", "action", "branch", "tag", "paths", "inputs"}

class TriggerSnapshotError(ValueError):
    """Raised when the supplied snapshot is structurally unsafe to evaluate."""

def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise TriggerSnapshotError(f"{field} must be a non-empty trimmed string")
    return value

def _digest(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def _evaluate_rule(rule: Mapping[str, Any], event: Mapping[str, Any]) -> dict[str, Any]:
    unknown = set(rule) - SUPPORTED_FIELDS - {"trigger_id", "workflow_id", "source_revision", "dynamic"}
    if unknown:
        return {"state": "unsupported", "reasons": [f"unsupported rule fields: {sorted(unknown)}"]}
    if rule.get("dynamic") is True:
        return {"state": "incomplete", "reasons": ["dynamic expression cannot be evaluated offline"]}
    checks = []
    for field in ("event_type", "action", "branch", "tag"):
        if field in rule:
            actual = event.get(field)
            if not isinstance(actual, str):
                return {"state": "incomplete", "reasons": [f"event.{field} is missing or invalid"]}
            expected = rule[field]
            patterns = expected if isinstance(expected, list) else [expected]
            if any(not isinstance(p, str) or not p for p in patterns):
                return {"state": "unsupported", "reasons": [f"rule.{field} must be a string or string list"]}
            checks.append(any(fnmatch.fnmatchcase(actual, p) for p in patterns))
    if "paths" in rule:
        actual_paths = event.get("paths")
        if not isinstance(actual_paths, list) or any(not isinstance(p, str) for p in actual_paths):
            return {"state": "incomplete", "reasons": ["event.paths must be a string list when path filters are declared"]}
        patterns = rule["paths"]
        if not isinstance(patterns, list) or not patterns or any(not isinstance(p, str) or not p for p in patterns):
            return {"state": "unsupported", "reasons": ["rule.paths must be a non-empty string list"]}
        if any(p.startswith("!") for p in patterns):
            return {"state": "unsupported", "reasons": ["negative path patterns require provider-specific ordered semantics"]}
        checks.append(any(fnmatch.fnmatchcase(path, pattern) for path in actual_paths for pattern in patterns))
    if "inputs" in rule:
        actual_inputs = event.get("inputs")
        if not isinstance(actual_inputs, Mapping):
            return {"state": "incomplete", "reasons": ["event.inputs must be an object when input filters are declared"]}
        expected = rule["inputs"]
        if not isinstance(expected, Mapping):
            return {"state": "unsupported", "reasons": ["rule.inputs must be an object"]}
        checks.append(all(actual_inputs.get(k) == v for k, v in expected.items()))
    return {"state": "matched" if all(checks) else "unmatched", "reasons": []}

def evaluate_snapshot(snapshot: Mapping[str, Any], event: Mapping[str, Any]) -> dict[str, Any]:
    """Evaluate one event against revision-pinned normalized trigger definitions."""
    if not isinstance(snapshot, Mapping) or not isinstance(event, Mapping):
        raise TriggerSnapshotError("snapshot and event must be objects")
    provider = _text(snapshot.get("provider"), "snapshot.provider").lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise TriggerSnapshotError(f"unsupported provider: {provider}")
    repository = _text(snapshot.get("repository"), "snapshot.repository")
    revision = _text(snapshot.get("source_revision"), "snapshot.source_revision")
    collected_at = _text(snapshot.get("collected_at"), "snapshot.collected_at")
    if event.get("provider") != provider or event.get("repository") != repository:
        raise TriggerSnapshotError("event provider/repository must exactly match snapshot scope")
    event_id = _text(event.get("event_id"), "event.event_id")
    workflows = snapshot.get("workflows")
    if not isinstance(workflows, list):
        raise TriggerSnapshotError("snapshot.workflows must be a list")
    results = []
    for workflow in workflows:
        if not isinstance(workflow, Mapping):
            raise TriggerSnapshotError("each workflow must be an object")
        workflow_id = _text(workflow.get("workflow_id"), "workflow.workflow_id")
        workflow_revision = _text(workflow.get("source_revision"), "workflow.source_revision")
        if workflow_revision != revision:
            results.append({"workflow_id": workflow_id, "state": "stale", "trigger_results": [], "reasons": ["workflow revision differs from snapshot revision"]})
            continue
        triggers = workflow.get("triggers")
        if not isinstance(triggers, list):
            results.append({"workflow_id": workflow_id, "state": "incomplete", "trigger_results": [], "reasons": ["trigger inventory is missing or incomplete"]})
            continue
        evaluated = []
        for rule in triggers:
            if not isinstance(rule, Mapping):
                raise TriggerSnapshotError("each trigger must be an object")
            trigger_id = _text(rule.get("trigger_id"), "trigger.trigger_id")
            evaluated.append({"trigger_id": trigger_id, **_evaluate_rule(rule, event)})
        matched = sum(x["state"] == "matched" for x in evaluated)
        states = {x["state"] for x in evaluated}
        state = ("ambiguous" if matched > 1 else "matched" if matched == 1 else
                 "incomplete" if "incomplete" in states else
                 "unsupported" if "unsupported" in states else "unmatched")
        results.append({"workflow_id": workflow_id, "state": state, "trigger_results": evaluated, "reasons": []})
    canonical = {"provider": provider, "repository": repository, "source_revision": revision,
                 "collected_at": collected_at, "event_id": event_id, "results": results}
    return {"schema_version": SCHEMA_VERSION, "snapshot_digest": _digest(canonical),
            "provider": provider, "repository": repository, "source_revision": revision,
            "collected_at": collected_at, "event_id": event_id, "results": results,
            "coverage": snapshot.get("coverage", "unknown"), "mode": "offline_read_only",
            "dispatch_authorized": False, "dispatch_performed": False,
            "trigger_activation_performed": False, "provider_write_performed": False}
