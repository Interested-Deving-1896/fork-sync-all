#!/usr/bin/env python3
"""Offline, provider-neutral catalog validation and discovery for Get Involved."""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SCHEMA_VERSION = 1
PROVIDERS = {"github", "gitlab", "gitea", "forgejo", "codeberg", "other"}
MODES = {"code", "testing", "bug-triage", "review", "documentation", "translation", "design", "accessibility", "packaging", "build", "infrastructure", "operations", "support", "community", "outreach", "mentorship", "research"}
STATUSES = {"open", "closed", "not_listed", "unknown"}
FRESHNESS = {"current", "stale", "unknown", "unavailable"}
COMPLETENESS = {"complete", "partial", "unavailable"}

class CatalogError(ValueError):
    """Raised when an input catalog cannot be safely consumed."""

def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())

def _https_url(value: Any) -> bool:
    if not _nonempty(value):
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc) and not parsed.username and not parsed.password

def validate_catalog(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["catalog root must be an object"]
    if data.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION}")
    projects = data.get("projects")
    if not isinstance(projects, list):
        return errors + ["projects must be an array"]
    project_ids: set[str] = set()
    opportunity_ids: set[str] = set()
    for i, project in enumerate(projects):
        label = f"projects[{i}]"
        if not isinstance(project, dict):
            errors.append(f"{label} must be an object")
            continue
        pid = project.get("id")
        if not _nonempty(pid):
            errors.append(f"{label}.id must be a non-empty string")
        elif pid in project_ids:
            errors.append(f"duplicate project id: {pid}")
        else:
            project_ids.add(pid)
        if not _nonempty(project.get("name")):
            errors.append(f"{label}.name must be a non-empty string")
        if project.get("provider") not in PROVIDERS:
            errors.append(f"{label}.provider is unsupported")
        if not _https_url(project.get("url")):
            errors.append(f"{label}.url must be an absolute HTTPS URL")
        opportunities = project.get("opportunities")
        if not isinstance(opportunities, list):
            errors.append(f"{label}.opportunities must be an array")
            continue
        for j, opportunity in enumerate(opportunities):
            ol = f"{label}.opportunities[{j}]"
            if not isinstance(opportunity, dict):
                errors.append(f"{ol} must be an object")
                continue
            oid = opportunity.get("id")
            if not _nonempty(oid):
                errors.append(f"{ol}.id must be a non-empty string")
            elif oid in opportunity_ids:
                errors.append(f"duplicate opportunity id: {oid}")
            else:
                opportunity_ids.add(oid)
            if opportunity.get("mode") not in MODES:
                errors.append(f"{ol}.mode is unsupported")
            if not _nonempty(opportunity.get("title")):
                errors.append(f"{ol}.title must be a non-empty string")
            if not _https_url(opportunity.get("url")):
                errors.append(f"{ol}.url must be an absolute HTTPS URL")
            if opportunity.get("status") not in STATUSES:
                errors.append(f"{ol}.status is unsupported")
            if opportunity.get("freshness") not in FRESHNESS:
                errors.append(f"{ol}.freshness is unsupported")
            if opportunity.get("completeness") not in COMPLETENESS:
                errors.append(f"{ol}.completeness is unsupported")
            observed = opportunity.get("observed_at")
            if not _nonempty(observed):
                errors.append(f"{ol}.observed_at must be an ISO-8601 timestamp")
            else:
                try:
                    datetime.fromisoformat(observed.replace("Z", "+00:00"))
                except ValueError:
                    errors.append(f"{ol}.observed_at must be an ISO-8601 timestamp")
            if opportunity.get("freshness") == "current" and not _nonempty(opportunity.get("source_revision")):
                errors.append(f"{ol}.source_revision is required when freshness is current")
            for field in ("skills", "prerequisites"):
                value = opportunity.get(field, [])
                if not isinstance(value, list) or any(not _nonempty(item) for item in value):
                    errors.append(f"{ol}.{field} must be an array of non-empty strings")
    return errors

def load_catalog(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"cannot read catalog {path}: {exc}") from exc
    errors = validate_catalog(data)
    if errors:
        raise CatalogError("; ".join(errors))
    return data

def discover(catalog: dict[str, Any], *, mode: str | None = None, project_id: str | None = None, include_unavailable: bool = False) -> list[dict[str, Any]]:
    """Return deterministic evidence-backed rows; never promotes unknown to open."""
    rows: list[dict[str, Any]] = []
    for project in catalog["projects"]:
        if project_id and project["id"] != project_id:
            continue
        for opportunity in project["opportunities"]:
            if mode and opportunity["mode"] != mode:
                continue
            if not include_unavailable and (opportunity["status"] != "open" or opportunity["freshness"] != "current" or opportunity["completeness"] != "complete"):
                continue
            rows.append({"project_id": project["id"], "project_name": project["name"], "provider": project["provider"], **opportunity})
    return sorted(rows, key=lambda row: (row["project_name"].casefold(), row["id"]))

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate_parser = sub.add_parser("validate", help="validate an offline catalog")
    validate_parser.add_argument("--input", type=Path, required=True)
    discover_parser = sub.add_parser("discover", help="filter an offline catalog")
    discover_parser.add_argument("--input", type=Path, required=True)
    discover_parser.add_argument("--mode", choices=sorted(MODES))
    discover_parser.add_argument("--project")
    discover_parser.add_argument("--include-unavailable", action="store_true")
    args = parser.parse_args(argv)
    try:
        catalog = load_catalog(args.input)
    except CatalogError as exc:
        print(f"get-involved: {exc}", file=sys.stderr)
        return 1
    if args.command == "validate":
        print(f"valid Get Involved catalog: {len(catalog['projects'])} project(s)")
        return 0
    rows = discover(catalog, mode=args.mode, project_id=args.project, include_unavailable=args.include_unavailable)
    print(json.dumps(rows, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
