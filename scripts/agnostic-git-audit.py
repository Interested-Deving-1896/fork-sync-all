#!/usr/bin/env python3
"""Offline, read-only Agnostic Git Platform Audit & Resolve planner.

Consumes a revision-pinned evidence bundle. It never contacts providers, invokes
Git, dispatches workflows, or performs repository mutations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
FORBIDDEN_KEY_RE = re.compile(r"(?:^|_)(?:token|password|secret|private_key|authorization|access_token)(?:$|_)", re.I)


class EvidenceError(ValueError):
    """Evidence is malformed, unsafe to report, or insufficiently pinned."""


def _reject_secret_fields(value, path="$"):
    if isinstance(value, dict):
        for key, child in value.items():
            if FORBIDDEN_KEY_RE.search(str(key)) and key != "credential_ref":
                raise EvidenceError(f"secret-bearing field is not accepted: {path}.{key}")
            _reject_secret_fields(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_fields(child, f"{path}[{index}]")


def _required(obj, key, kind, path):
    value = obj.get(key)
    if not isinstance(value, kind):
        raise EvidenceError(f"{path}.{key} must be {kind.__name__}")
    return value


def _valid_host(host, path):
    if not isinstance(host, str) or not host or len(host) > 253:
        raise EvidenceError(f"{path}.host must be a non-empty host or HTTPS origin")
    parsed = urlsplit(host if "://" in host else "https://" + host)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise EvidenceError(f"{path}.host must be HTTPS/host-only and contain no userinfo")
    if parsed.query or parsed.fragment:
        raise EvidenceError(f"{path}.host must not contain query or fragment data")


def validate_evidence(data):
    if not isinstance(data, dict):
        raise EvidenceError("evidence root must be an object")
    _reject_secret_fields(data)
    if data.get("schema_version") != "1.0":
        raise EvidenceError("schema_version must be '1.0'")
    for key in ("scan_id", "collected_at"):
        _required(data, key, str, "$")
    try:
        datetime.fromisoformat(data["collected_at"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise EvidenceError("$.collected_at must be ISO-8601") from exc
    if not SHA_RE.fullmatch(str(data.get("source_revision", ""))):
        raise EvidenceError("$.source_revision must be a full 40- or 64-character commit SHA")

    providers = _required(data, "providers", list, "$")
    repositories = _required(data, "repositories", list, "$")
    edges = _required(data, "edges", list, "$")
    provider_ids = set()
    for i, provider in enumerate(providers):
        p = f"$.providers[{i}]"
        if not isinstance(provider, dict):
            raise EvidenceError(f"{p} must be an object")
        pid = _required(provider, "provider_id", str, p)
        if pid in provider_ids:
            raise EvidenceError(f"duplicate provider_id: {pid}")
        provider_ids.add(pid)
        _required(provider, "provider_type", str, p)
        _valid_host(provider.get("host"), p)
        coverage = _required(provider, "coverage", dict, p)
        fetched = coverage.get("pages_fetched")
        expected = coverage.get("pages_expected")
        if not isinstance(fetched, int) or isinstance(fetched, bool) or fetched < 0:
            raise EvidenceError(f"{p}.coverage.pages_fetched must be a non-negative integer")
        if expected is not None and (not isinstance(expected, int) or isinstance(expected, bool) or expected < 0):
            raise EvidenceError(f"{p}.coverage.pages_expected must be null or a non-negative integer")
        if not isinstance(coverage.get("errors", []), list):
            raise EvidenceError(f"{p}.coverage.errors must be an array")
        if not isinstance(coverage.get("complete"), bool):
            raise EvidenceError(f"{p}.coverage.complete must be boolean")
        if coverage["complete"] and (expected is None or fetched < expected or coverage.get("errors")):
            raise EvidenceError(f"{p}.coverage claims complete without exhaustive, error-free page evidence")

    repo_ids = set()
    for i, repo in enumerate(repositories):
        p = f"$.repositories[{i}]"
        if not isinstance(repo, dict):
            raise EvidenceError(f"{p} must be an object")
        rid = _required(repo, "repository_id", str, p)
        if rid in repo_ids:
            raise EvidenceError(f"duplicate repository_id: {rid}")
        repo_ids.add(rid)
        if repo.get("provider_id") not in provider_ids:
            raise EvidenceError(f"{p}.provider_id is not declared")
        if repo.get("role") not in ("canonical", "mirror"):
            raise EvidenceError(f"{p}.role must be canonical or mirror")
        if not isinstance(repo.get("accessible"), bool):
            raise EvidenceError(f"{p}.accessible must be boolean")
        if not isinstance(repo.get("snapshot_revision"), str) or not SHA_RE.fullmatch(repo["snapshot_revision"]):
            raise EvidenceError(f"{p}.snapshot_revision must be a full commit SHA")
        if repo.get("accessible") and not SHA_RE.fullmatch(str(repo.get("head_sha", ""))):
            raise EvidenceError(f"{p}.head_sha must be a full commit SHA when accessible")
        if repo.get("role") == "mirror" and not isinstance(repo.get("canonical_id"), str):
            raise EvidenceError(f"{p}.canonical_id is required for mirrors")

    for i, edge in enumerate(edges):
        p = f"$.edges[{i}]"
        if not isinstance(edge, dict):
            raise EvidenceError(f"{p} must be an object")
        if edge.get("source_id") not in repo_ids or edge.get("target_id") not in repo_ids:
            raise EvidenceError(f"{p} must reference known source_id and target_id")
        if edge["source_id"] == edge["target_id"]:
            raise EvidenceError(f"{p} cannot point a repository to itself")
        if not isinstance(edge.get("policy_id"), str) or not edge["policy_id"]:
            raise EvidenceError(f"{p}.policy_id is required")
    return data


def _finding_id(kind, edge_id, evidence):
    material = json.dumps([kind, edge_id, evidence], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(material.encode()).hexdigest()[:16]


def audit(data):
    """Return deterministic findings and blocked, exact-target plans."""
    data = validate_evidence(data)
    providers = {p["provider_id"]: p for p in data["providers"]}
    repos = {r["repository_id"]: r for r in data["repositories"]}
    findings, plans = [], []

    for index, edge in enumerate(data["edges"]):
        source = repos[edge["source_id"]]
        target = repos[edge["target_id"]]
        edge_id = edge.get("edge_id") or f"edge-{index + 1}"
        source_provider = providers[source["provider_id"]]
        target_provider = providers[target["provider_id"]]
        evidence = {
            "source_snapshot": source["snapshot_revision"],
            "target_snapshot": target["snapshot_revision"],
            "source_head": source.get("head_sha"),
            "target_head": target.get("head_sha"),
        }
        kind, severity, detail = None, "info", ""
        if not source_provider["coverage"]["complete"] or not target_provider["coverage"]["complete"]:
            kind, severity = "incomplete_evidence", "warning"
            detail = "Provider inventory coverage is incomplete; no parity conclusion is safe."
        elif not source["accessible"] or not target["accessible"]:
            kind, severity = "inaccessible_repository", "warning"
            detail = "One or both repositories could not be read; parity is unknown."
        elif source["head_sha"] == target["head_sha"]:
            kind = "same_revision"
            detail = "Source and target heads identify the same commit."
        else:
            kind, severity = "revision_divergence", "warning"
            detail = "Heads differ. Ancestry and permitted synchronization direction were not established."

        fid = _finding_id(kind, edge_id, evidence)
        findings.append({
            "finding_id": fid, "edge_id": edge_id, "kind": kind,
            "severity": severity, "detail": detail, "evidence": evidence,
            "policy_id": edge["policy_id"],
        })
        if kind in ("revision_divergence", "inaccessible_repository", "incomplete_evidence"):
            plans.append({
                "plan_id": _finding_id("review_only", edge_id, evidence),
                "finding_id": fid,
                "operation": "human_review_required",
                "source": {"repository_id": source["repository_id"], "head_sha": source.get("head_sha")},
                "target": {"repository_id": target["repository_id"], "head_sha": target.get("head_sha")},
                "policy_id": edge["policy_id"],
                "required_authorization": "global-authorization-gate:#1011",
                "status": "blocked",
                "executable": False,
                "reason": "No writer, dispatcher, merge, or mirror operation is exposed by this engine.",
            })

    return {
        "schema_version": "1.0",
        "scan_id": data["scan_id"],
        "source_revision": data["source_revision"],
        "coverage": {
            p["provider_id"]: {
                "pages_fetched": p["coverage"]["pages_fetched"],
                "pages_expected": p["coverage"]["pages_expected"],
                "complete": p["coverage"]["complete"],
                "errors": len(p["coverage"].get("errors", [])),
            } for p in sorted(data["providers"], key=lambda x: x["provider_id"])
        },
        "findings": findings,
        "remediation_plans": plans,
        "authorization": {"decision": "not_requested", "authority": "#1011", "default": "deny"},
        "side_effects": [],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", help="JSON evidence file, or - for stdin")
    parser.add_argument("--pretty", action="store_true", help="pretty-print JSON")
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.read() if args.evidence == "-" else Path(args.evidence).read_text(encoding="utf-8")
        result = audit(json.loads(raw))
    except (OSError, json.JSONDecodeError, EvidenceError) as exc:
        print(json.dumps({"error": str(exc), "status": "rejected"}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2 if args.pretty else None, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
