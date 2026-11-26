#!/usr/bin/env python3
"""Validate FSA presentation-target profiles and fixture references.

Structural contract check only: this is not a renderer or device test.
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ROOT / "config/rendering/presentation-targets.json"
FIXTURES = ROOT / "config/rendering/fixtures.json"
STATUSES = {"verified", "partially-verified", "unsupported", "unknown", "stale"}
FEATURE_STATES = {"supported", "partial", "unsupported", "unknown"}
PROVIDERS = {"github", "gitlab", "gitea", "forgejo", "codeberg", "other"}
SURFACES = {"repository-readme", "issue", "pull-request", "wiki", "pages", "release-notes"}
CLIENTS = {"web", "mobile-web", "android", "ios"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")

def main() -> int:
    errors = []
    try:
        targets_doc = json.loads(TARGETS.read_text(encoding="utf-8"))
        fixtures_doc = json.loads(FIXTURES.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"rendering-profile validation: cannot load registry: {exc}", file=sys.stderr)
        return 2
    for label, doc in (("targets", targets_doc), ("fixtures", fixtures_doc)):
        if not VERSION_RE.fullmatch(str(doc.get("schema_version", ""))):
            errors.append(f"{label}: schema_version must be semantic x.y.z")
    fixtures = fixtures_doc.get("fixtures")
    if not isinstance(fixtures, list):
        errors.append("fixtures: fixtures must be an array")
        fixtures = []
    fixture_ids = set()
    for index, fixture in enumerate(fixtures):
        if not isinstance(fixture, dict):
            errors.append(f"fixtures[{index}] must be an object")
            continue
        fid = fixture.get("id")
        if not isinstance(fid, str) or not ID_RE.fullmatch(fid):
            errors.append(f"fixtures[{index}]: invalid id")
        elif fid in fixture_ids:
            errors.append(f"fixtures[{index}]: duplicate id {fid}")
        else:
            fixture_ids.add(fid)
        if fixture.get("evidence_class") not in {"static-fixture", "browser-observation", "device-observation"}:
            errors.append(f"fixtures[{index}]: invalid evidence_class")
    targets = targets_doc.get("targets")
    if not isinstance(targets, list) or not targets:
        errors.append("targets: targets must be a non-empty array")
        targets = []
    target_ids = set()
    for index, target in enumerate(targets):
        if not isinstance(target, dict):
            errors.append(f"targets[{index}] must be an object")
            continue
        tid = target.get("id")
        if not isinstance(tid, str) or not ID_RE.fullmatch(tid):
            errors.append(f"targets[{index}]: invalid id")
        elif tid in target_ids:
            errors.append(f"targets[{index}]: duplicate id {tid}")
        else:
            target_ids.add(tid)
        for key, allowed in (("provider", PROVIDERS), ("surface", SURFACES), ("client", CLIENTS), ("status", STATUSES)):
            if target.get(key) not in allowed:
                errors.append(f"targets[{index}]: invalid {key}")
        status = target.get("status")
        if status in {"verified", "partially-verified", "unsupported"}:
            if not target.get("tested_version"):
                errors.append(f"targets[{index}]: {status} requires tested_version")
            if not target.get("evidence"):
                errors.append(f"targets[{index}]: {status} requires evidence")
        evidence = target.get("evidence", [])
        if not isinstance(evidence, list):
            errors.append(f"targets[{index}]: evidence must be an array")
            evidence = []
        for fid in evidence:
            if fid not in fixture_ids:
                errors.append(f"targets[{index}]: unknown fixture reference {fid}")
        features = target.get("features", {})
        if not isinstance(features, dict):
            errors.append(f"targets[{index}]: features must be an object")
            continue
        for feature, state in features.items():
            if state not in FEATURE_STATES:
                errors.append(f"targets[{index}]: invalid state for feature {feature}")
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"rendering-profile validation: {len(errors)} error(s)", file=sys.stderr)
        return 1
    print(f"rendering-profile validation: OK ({len(targets)} targets, {len(fixtures)} fixtures; compatibility claims remain evidence-gated)")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
