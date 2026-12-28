#!/usr/bin/env python3
"""Serialize vouch registry entries without evaluating supplied field values."""
from __future__ import annotations
import json, sys
from datetime import datetime, timezone
from typing import Sequence
import yaml

def build_entry(values: Sequence[str]) -> dict:
    if len(values) != 13:
        raise ValueError("expected exactly 13 entry fields")
    (handle, tier_raw, entry_type, role, added_by, profile_url, github_handle,
     gitlab_handles, codeberg_handle, verification_methods, dispatch_scope,
     dispatch_workflows_raw, notes) = values
    if tier_raw not in {"1", "2", "3"}:
        raise ValueError("tier must be 1, 2, or 3")
    if entry_type not in {"individual", "org", "project"}:
        raise ValueError("entry_type must be individual, org, or project")
    if dispatch_scope not in {"none", "scoped", "all"}:
        raise ValueError("dispatch_scope must be none, scoped, or all")
    entry = {
        "handle": handle, "tier": int(tier_raw), "type": entry_type,
        "role": role, "active": True, "added_by": added_by,
        "added_at": datetime.now(timezone.utc).date().isoformat(),
        "platforms": {}, "url": profile_url,
        "verification": [p.strip() for p in verification_methods.split(",") if p.strip()],
        "dispatch": {"scope": dispatch_scope},
    }
    if github_handle:
        entry["platforms"]["github"] = github_handle
    if gitlab_handles:
        handles = [p.strip() for p in gitlab_handles.split(",") if p.strip()]
        if len(handles) > 1:
            entry["platforms"]["gitlab"] = handles
        elif handles:
            entry["platforms"]["gitlab"] = handles[0]
    if codeberg_handle:
        entry["platforms"]["codeberg"] = codeberg_handle
    if dispatch_workflows_raw and dispatch_workflows_raw != "[]":
        try:
            workflows = json.loads(dispatch_workflows_raw)
        except json.JSONDecodeError as exc:
            raise ValueError("dispatch_workflows must be valid JSON (an array of strings)") from exc
        if not isinstance(workflows, list) or any(not isinstance(v, str) for v in workflows):
            raise ValueError("dispatch_workflows must be a JSON array of strings")
        if workflows:
            entry["dispatch"]["workflows"] = workflows
    if notes:
        entry["notes"] = notes
    return entry

def main() -> int:
    try:
        entry = build_entry(sys.argv[1:])
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"vouch-entry-builder: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(yaml.safe_dump(entry, default_flow_style=False, allow_unicode=True, sort_keys=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
