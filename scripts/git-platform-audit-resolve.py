#!/usr/bin/env python3
"""Evaluate a revision-pinned, read-only Git-platform audit snapshot.

This tool never contacts a provider and never performs a mutation. Provider
collectors must supply normalized evidence; incomplete coverage is inconclusive.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config" / "live-chain-manifest.json"
SENSITIVE = re.compile(r"(token|secret|password|authorization|cookie|private.?key)", re.I)
USERINFO = re.compile(r"(https?://)[^/@\s]+@", re.I)
HOST = re.compile(r"^https://[^/]+$")
CREDENTIAL_REF = re.compile(r"^(?:ref:[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}|secret://[A-Za-z0-9][A-Za-z0-9._/-]{0,127})$")
SECRET_MATERIAL = re.compile(r"(?i)(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,}|bearer\\s+\\S+|eyJ[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")


class AuditError(ValueError):
    pass


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AuditError(f"cannot read valid JSON from {path}: {exc}") from exc


def identity(item: dict[str, Any]) -> tuple[str, str, str, str]:
    required = ("platform", "host", "namespace", "name")
    if any(not isinstance(item.get(k), str) or not item[k].strip() for k in required):
        raise AuditError("repository identity requires platform, host, namespace and name")
    host = item["host"].rstrip("/").lower()
    if not HOST.fullmatch(host) or "@" in host or "?" in host or "#" in host:
        raise AuditError("repository host must be an HTTPS origin without userinfo, query, fragment or path")
    return item["platform"].lower(), host, item["namespace"], item["name"]


def timestamp(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def safe_text(value: Any) -> Any:
    """Redact sensitive-key values and URL userinfo without echoing raw secrets."""
    if isinstance(value, dict):
        return {
            str(k): ("[REDACTED]" if SENSITIVE.search(str(k)) else safe_text(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [safe_text(v) for v in value]
    if isinstance(value, str):
        return USERINFO.sub(r"\1[REDACTED]@", value)
    return value


def expected_identities(manifest: dict[str, Any]) -> set[tuple[str, str, str, str]]:
    if manifest.get("schema_version") != 1:
        raise AuditError("only live-chain-manifest schema_version 1 is supported")
    source = manifest.get("source")
    mirrors = manifest.get("mirrors")
    projects = manifest.get("projects")
    if not isinstance(source, dict) or not isinstance(mirrors, list) or not isinstance(projects, list):
        raise AuditError("manifest source, mirrors and projects are required")
    namespaces = [source, *mirrors]
    result = set()
    for ns in namespaces:
        platform = ns.get("platform")
        namespace = ns.get("namespace")
        if not isinstance(platform, str) or not isinstance(namespace, str):
            raise AuditError("manifest namespace requires platform and namespace")
        host = ns.get("host") or ("https://github.com" if platform == "github" else "")
        for project in projects:
            if not isinstance(project, dict) or not isinstance(project.get("name"), str):
                raise AuditError("manifest project entries require a name")
            result.add(identity({"platform": platform, "host": host, "namespace": namespace, "name": project["name"]}))
    return result


def evaluate(snapshot: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    if snapshot.get("schema_version") != "1.0":
        raise AuditError("snapshot schema_version must be '1.0'")
    revision = snapshot.get("source_revision")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40,64}", revision):
        raise AuditError("source_revision must be a full lowercase Git object ID")
    if not timestamp(snapshot.get("observed_at")):
        raise AuditError("observed_at must be an ISO-8601 timestamp")
    pagination = snapshot.get("pagination")
    if not isinstance(pagination, dict):
        raise AuditError("pagination evidence is required")
    fetched, expected_pages = pagination.get("pages_fetched"), pagination.get("pages_expected")
    complete = pagination.get("complete")
    if (not isinstance(fetched, int) or isinstance(fetched, bool) or fetched < 0
        or not isinstance(expected_pages, int) or isinstance(expected_pages, bool)
        or expected_pages < 0 or not isinstance(complete, bool)):
        raise AuditError("pagination requires non-negative page counts and boolean complete")
    if complete and fetched != expected_pages:
        raise AuditError("pagination cannot be complete when fetched and expected page counts differ")
    observed = snapshot.get("repositories")
    if not isinstance(observed, list):
        raise AuditError("repositories must be an array")

    expected_set = expected_identities(manifest)
    seen: dict[tuple[str, str, str, str], int] = {}
    invalid = []
    for row in observed:
        if not isinstance(row, dict):
            raise AuditError("repository observations must be objects")
        key = identity(row)
        seen[key] = seen.get(key, 0) + 1
    duplicates = sorted(k for k, count in seen.items() if count > 1)
    observed_set = set(seen)
    findings: list[dict[str, Any]] = []
    plans: list[dict[str, Any]] = []

    if not complete or fetched != expected_pages:
        findings.append({
            "code": "inventory_incomplete", "classification": "inconclusive",
            "severity": "high", "message": "Repository inventory coverage is incomplete; absence and admission conclusions are withheld."
        })
    for key in duplicates:
        findings.append({
            "code": "duplicate_repository_identity", "classification": "ambiguous",
            "severity": "high", "target": dict(zip(("platform", "host", "namespace", "name"), key)),
            "message": "Multiple observations resolve to the same provider-qualified repository identity."
        })

    if complete and fetched == expected_pages:
        for key in sorted(expected_set - observed_set):
            target = dict(zip(("platform", "host", "namespace", "name"), key))
            findings.append({"code":"repository_missing","classification":"drift","severity":"high","target":target})
            plans.append({"operation":"repository.create_or_restore_review","target":target,
                          "authorization_required":True,"execution_enabled":False})
        for key in sorted(observed_set - expected_set):
            target = dict(zip(("platform", "host", "namespace", "name"), key))
            findings.append({"code":"repository_not_admitted","classification":"candidate","severity":"medium","target":target})
            plans.append({"operation":"admission.review","target":target,
                          "authorization_required":True,"execution_enabled":False})

    credential_rows = snapshot.get("credential_health", [])
    if not isinstance(credential_rows, list):
        raise AuditError("credential_health must be an array")
    for row in credential_rows:
        if (not isinstance(row, dict) or not isinstance(row.get("credential_ref"), str)
            or not CREDENTIAL_REF.fullmatch(row["credential_ref"])
            or SECRET_MATERIAL.search(row["credential_ref"])):
            raise AuditError("credential health requires a reference in the approved non-secret reference format")
        status = row.get("status")
        if status not in ("healthy", "unhealthy", "unknown"):
            raise AuditError("credential health status must be healthy, unhealthy or unknown")
        if not timestamp(row.get("checked_at")):
            raise AuditError("credential health checked_at must be an ISO-8601 timestamp")
        if status != "healthy":
            classification = "drift" if status == "unhealthy" else "inconclusive"
            findings.append({"code":"credential_health_"+status,"classification":classification,
                             "severity":"high" if status == "unhealthy" else "medium",
                             "credential_ref":row["credential_ref"]})
            plans.append({"operation":"credential.health_review","credential_ref":row["credential_ref"],
                          "authorization_required":True,"execution_enabled":False})

    findings.sort(key=lambda x: (x["code"], json.dumps(x.get("target", {}), sort_keys=True), x.get("credential_ref", "")))
    plans.sort(key=lambda x: (x["operation"], json.dumps(x.get("target", {}), sort_keys=True), x.get("credential_ref", "")))
    return {
        "schema_version":"1.0", "source_revision":revision, "observed_at":snapshot["observed_at"],
        "coverage":{"complete":bool(complete and fetched == expected_pages),"pages_fetched":fetched,"pages_expected":expected_pages,
                    "expected_repository_count":len(expected_set),"observed_repository_count":len(observed_set)},
        "findings":findings, "remediation_plan":plans,
        "policy":{"read_only":True,"authorization_authority":"#1011","registry_authority":"#1168",
                  "automatic_execution":False,"secret_values_consumed":False}
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, type=Path, help="normalized provider evidence JSON")
    parser.add_argument("--manifest", type=Path, default=MANIFEST, help="canonical live-chain manifest")
    parser.add_argument("--output", type=Path, help="write report to this file instead of stdout")
    args = parser.parse_args()
    try:
        report = evaluate(load_json(args.snapshot), load_json(args.manifest))
    except AuditError as exc:
        print(f"git-platform-audit-resolve: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(safe_text(report), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
