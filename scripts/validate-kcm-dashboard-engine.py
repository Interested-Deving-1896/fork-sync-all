#!/usr/bin/env python3
"""Validate the staged Agnostic KCM Dashboard Engine manifest."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config/kcm-dashboard-engine.json"


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read manifest: {exc}")

    if data.get("schema_version") != 1:
        fail("schema_version must be 1")
    engine = data.get("engine", {})
    if engine.get("id") != "agnostic-kcm-dashboard":
        fail("unexpected engine id")
    if engine.get("status") != "staged":
        fail("engine must remain staged until rollout gates pass")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", engine.get("version", "")):
        fail("engine version must be SemVer")

    capabilities = data.get("capabilities", {})
    if capabilities.get("observe", {}).get("enabled") is not True:
        fail("read-only observe capability must be enabled")
    for capability in ("configure", "dispatch"):
        if capabilities.get(capability, {}).get("enabled") is not False:
            fail(f"{capability} must remain disabled")

    authorization = data.get("authorization", {})
    required_true = (
        "read_only_default",
        "require_existing_fsa_global_authorization_gate",
        "require_allowlisted_workflow",
        "require_quota_preflight",
        "require_explicit_confirmation_for_writes",
        "never_bypass_branch_protection",
        "never_merge_or_deploy_from_dashboard",
        "never_expose_tokens_or_secrets_to_presentation_adapters",
    )
    if authorization.get("default") != "deny":
        fail("authorization default must be deny")
    for key in required_true:
        if authorization.get(key) is not True:
            fail(f"authorization.{key} must be true")

    workflows = data.get("workflows", [])
    if not workflows:
        fail("at least one dashboard workflow must be registered")
    ids = set()
    for item in workflows:
        workflow_id = item.get("id")
        if not workflow_id or workflow_id in ids:
            fail(f"missing or duplicate workflow id: {workflow_id!r}")
        ids.add(workflow_id)
        if item.get("default_action") != "view":
            fail(f"{workflow_id}: default action must be view")
        if item.get("dispatch_enabled") is not False:
            fail(f"{workflow_id}: dispatch must remain disabled")
        path = item.get("file", "")
        if not path.startswith(".github/workflows/") or not path.endswith((".yml", ".yaml")):
            fail(f"{workflow_id}: invalid workflow path {path!r}")
        if not (ROOT / path).is_file():
            fail(f"{workflow_id}: workflow file does not exist: {path}")

    surfaces = {item.get("id"): item for item in data.get("surfaces", [])}
    kde = surfaces.get("kde-union")
    if not kde or kde.get("status") != "contract-only":
        fail("KDE Union must remain explicitly contract-only until its API is registered")
    if not kde.get("integration_note"):
        fail("KDE Union contract-only status requires an integration note")

    print(
        "Agnostic KCM Dashboard Engine manifest valid: "
        f"{len(workflows)} workflows, {len(surfaces)} surfaces; "
        "observe-only, configure/dispatch disabled."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
