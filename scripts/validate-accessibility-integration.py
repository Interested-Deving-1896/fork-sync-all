#!/usr/bin/env python3
"""Validate FSA's read-only accessibility/rendering/visual-evidence contract."""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "config/accessibility/integration-contract.json"
TARGETS = ROOT / "config/rendering/presentation-targets.json"
FIXTURES = ROOT / "config/rendering/fixtures.json"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
METHODS = {"static", "rendered-dom", "derived-output", "target-render", "capture", "live-session", "metadata-validation"}
LIVE_GATES = {"explicit_consent", "authenticated_viewer", "visible_indicator", "expiry", "revocation", "audit_event"}

def load(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)

def validate(contract, targets_doc, fixtures_doc):
    errors = []
    if contract.get("schema_version") != "1.0.0": errors.append("schema_version must be 1.0.0")
    if contract.get("mode") != "read-only": errors.append("mode must remain read-only")
    orchestrator = contract.get("orchestrator", {})
    if orchestrator.get("workflow_group") != "accessibility": errors.append("must reuse accessibility workflow group")
    if orchestrator.get("workflow") != ".github/workflows/check-accessibility.yml": errors.append("must reference existing accessibility workflow")
    consumers = contract.get("consumers", {})
    if consumers.get("rendering", {}).get("issue") != 1160: errors.append("rendering consumer must bind to #1160")
    capture = consumers.get("capture", {})
    if capture.get("issue") != 1174: errors.append("capture consumer must bind to #1174")
    defaults = capture.get("defaults", {})
    for key in ("screenshot", "recording", "live_view", "audio"):
        if defaults.get(key) is not False: errors.append(f"capture default {key} must be false")
    if not LIVE_GATES <= set(capture.get("live_view_requires", [])): errors.append("live viewing is missing security gates")
    actions = contract.get("actions", [])
    if not isinstance(actions, list) or not actions: errors.append("actions must be a non-empty array"); actions = []
    seen = set()
    for i, action in enumerate(actions):
        if not isinstance(action, dict): errors.append(f"actions[{i}] must be an object"); continue
        aid = action.get("id")
        if not isinstance(aid, str) or not ID_RE.fullmatch(aid): errors.append(f"actions[{i}] has invalid id")
        elif aid in seen: errors.append(f"duplicate action id: {aid}")
        seen.add(aid)
        if action.get("method") not in METHODS: errors.append(f"actions[{i}] has unsupported method")
        if action.get("writes_repository") is not False: errors.append(f"actions[{i}] must not write to repository")
    required = {"codeowners-audit","readme-structure","html-wcag-pa11y","axe-core","audio-overview","braille-output","rendering-compatibility","visual-screenshot","visual-recording","live-visual-session","sogi123-resource-catalog","dripa-policy-catalog"}
    for missing in sorted(required - seen): errors.append(f"missing action declaration: {missing}")
    sogi = next((a for a in actions if isinstance(a, dict) and a.get("id") == "sogi123-resource-catalog"), None)
    if sogi and (sogi.get("owner") != "agnostic-sogi123-engine" or sogi.get("method") != "metadata-validation" or sogi.get("enabled") is not True): errors.append("Sogi123 action must be enabled as metadata-only validation")
    if not (ROOT / "scripts/sogi123_resource_catalog.py").is_file(): errors.append("Sogi123 offline validator is missing")
    if not (ROOT / "fixtures/sogi123/bc-resource-catalog.json").is_file(): errors.append("Sogi123 offline fixture is missing")
    dripa = next((a for a in actions if isinstance(a, dict) and a.get("id") == "dripa-policy-catalog"), None)
    if dripa and (dripa.get("owner") != "agnostic-dripa-engine" or dripa.get("method") != "metadata-validation" or dripa.get("enabled") is not True):
        errors.append("DRIPA action must be enabled as offline metadata-only validation")
    if not (ROOT / "scripts/dripa_policy_catalog.py").is_file(): errors.append("DRIPA offline validator is missing")
    if not (ROOT / "fixtures/dripa/bc-policy-catalog.json").is_file(): errors.append("DRIPA offline fixture is missing")
    for aid in ("visual-screenshot","visual-recording","live-visual-session"):
        item = next((a for a in actions if isinstance(a, dict) and a.get("id") == aid), None)
        if item and item.get("enabled") is not False: errors.append(f"{aid} must remain disabled until verified")
    media = contract.get("evidence", {}).get("media_policy", {})
    for key, expected in {"private_by_default":True,"redaction_required_before_sharing":True,"public_upload":False,"unbounded_recording":False,"baseline_auto_update":False}.items():
        if media.get(key) is not expected: errors.append(f"media_policy.{key} must be {str(expected).lower()}")
    identity = {"commit_sha","workflow_run_id","target_profile_id","fixture_id","test_step_id"}
    if not identity <= set(contract.get("evidence", {}).get("required_identity", [])): errors.append("evidence identity must correlate commit/run/target/fixture/test step")
    policy = contract.get("status_policy", {})
    if policy.get("unknown_target_is_not_pass") is not True: errors.append("unknown target must never pass")
    if policy.get("automated_scan_does_not_claim_full_wcag_conformance") is not True: errors.append("automated scans cannot claim full WCAG conformance")
    return errors

def main():
    try: contract, targets, fixtures = load(CONTRACT), load(TARGETS), load(FIXTURES)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"accessibility integration validation: cannot load config: {exc}", file=sys.stderr); return 2
    errors = validate(contract, targets, fixtures)
    if errors:
        for error in errors: print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"accessibility integration validation: OK ({len(contract['actions'])} actions; capture disabled by default)")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
