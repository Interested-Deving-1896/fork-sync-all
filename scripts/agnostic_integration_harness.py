#!/usr/bin/env python3
"""Compose pinned component harnesses in dependency order; never fetch or mutate providers."""
from __future__ import annotations
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from scripts.agnostic_harness import HarnessError, run_harness

SCHEMA_ID = "org.fsa.agnostic-integration-harness"

class IntegrationError(ValueError):
    pass

def validate_integration(document: object) -> dict:
    if not isinstance(document, dict) or document.get("schema_id") != SCHEMA_ID or document.get("schema_version") != "1.0.0":
        raise IntegrationError("unsupported integration manifest")
    components = document.get("components")
    harnesses = document.get("harnesses")
    if not isinstance(components, list) or not components or not isinstance(harnesses, list) or not harnesses:
        raise IntegrationError("components and harnesses must be non-empty arrays")
    component_ids = set()
    for component in components:
        if not isinstance(component, dict) or not isinstance(component.get("id"), str) or not component["id"] or component["id"] in component_ids:
            raise IntegrationError("component ids must be unique and non-empty")
        component_ids.add(component["id"])
        if not isinstance(component.get("repository"), str) or not component["repository"]:
            raise IntegrationError("component repository is required")
        if not isinstance(component.get("revision"), str) or not re.fullmatch(r"[0-9a-f]{40}", component["revision"]):
            raise IntegrationError("every component revision must be an immutable commit SHA")
        checkout = component.get("checkout")
        if not isinstance(checkout, str) or not checkout or Path(checkout).is_absolute():
            raise IntegrationError("every component requires a relative checkout path")
    seen = set()
    ordered = []
    for entry in harnesses:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"] or entry["id"] in seen:
            raise IntegrationError("harness ids must be unique and non-empty")
        if entry.get("component_id") not in component_ids:
            raise IntegrationError("harness references an unknown component")
        deps = entry.get("depends_on", [])
        if not isinstance(deps, list) or not all(isinstance(x, str) for x in deps):
            raise IntegrationError("depends_on must be a string array")
        if entry["id"] in deps or any(dep not in seen for dep in deps):
            raise IntegrationError("harnesses must be declared in dependency order without self-dependencies")
        if not isinstance(entry.get("manifest"), str) or not entry["manifest"] or Path(entry["manifest"]).is_absolute():
            raise IntegrationError("harness manifest path must be relative")
        seen.add(entry["id"])
        ordered.append(entry)
    return {"components": components, "harnesses": ordered}

def verify_component_checkouts(components: list, root: Path) -> dict:
    base = root.resolve()
    verified = {}
    for component in components:
        lexical = base / component["checkout"]
        if lexical.is_symlink():
            raise IntegrationError(f"component checkout must not be a symlink: {component['id']}")
        try:
            checkout = lexical.resolve(strict=True)
        except OSError as exc:
            raise IntegrationError(f"component checkout is missing: {component['id']}") from exc
        if base not in checkout.parents or not checkout.is_dir():
            raise IntegrationError(f"component checkout must be an existing directory under root: {component['id']}")
        try:
            result = subprocess.run(
                ["git", "-C", str(checkout), "rev-parse", "--verify", "HEAD^{commit}"],
                check=True, capture_output=True, text=True, timeout=10,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise IntegrationError(f"cannot verify Git checkout for component: {component['id']}") from exc
        head = result.stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{40}", head) or head != component["revision"]:
            raise IntegrationError(f"component checkout HEAD does not match declared revision: {component['id']}")
        verified[component["id"]] = head
    return verified

def run_integration(document: object, root: Path, execute: bool = False) -> dict:
    spec = validate_integration(document)
    verified = verify_component_checkouts(spec["components"], root)
    base = root.resolve()
    component_map = {x["id"]: x for x in spec["components"]}
    results = []
    failed = set()
    for entry in spec["harnesses"]:
        if any(dep in failed for dep in entry.get("depends_on", [])):
            results.append({"id": entry["id"], "status": "blocked", "reason": "dependency did not pass"})
            failed.add(entry["id"])
            continue
        lexical = base / entry["manifest"]
        if lexical.is_symlink():
            raise IntegrationError("harness manifest must not be a symlink")
        path = lexical.resolve()
        if base not in path.parents or not path.is_file():
            raise IntegrationError("harness manifest must be an existing non-symlink file under root")
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
            declared = component_map[entry["component_id"]]
            if manifest.get("component") != {"repository": declared["repository"], "revision": declared["revision"]}:
                raise IntegrationError("harness component pin does not match integration manifest")
            report = run_harness(manifest, base, execute)
            status = "passed" if not execute or all(x["status"] == "passed" for x in report["results"]) and len(report["results"]) == len(manifest["steps"]) else "failed"
            results.append({"id": entry["id"], "status": status, "component_id": entry["component_id"],
                            "component_revision": declared["revision"], "verified_checkout_head": verified[entry["component_id"]],
                            "checkout_revision_verified": True, "harness_report": report})
            if status != "passed":
                failed.add(entry["id"])
        except (OSError, json.JSONDecodeError, HarnessError, IntegrationError) as exc:
            results.append({"id": entry["id"], "status": "failed", "reason": str(exc)})
            failed.add(entry["id"])
    return {"report_version": "1.0.0", "engine": "agnostic-integration-harness",
            "mode": "execute" if execute else "plan", "results": results,
            "summary": {"harnesses": len(results), "passed": sum(x["status"] == "passed" for x in results),
                        "failed": sum(x["status"] == "failed" for x in results),
                        "blocked": sum(x["status"] == "blocked" for x in results)},
            "execution": {"provider_reads": False, "provider_writes": False, "workflow_dispatch": False,
                          "network_fetch": False, "component_checkout": False, "checkout_verification": True}}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--execute", action="store_true", help="execute trusted local harnesses; default is plan-only")
    args = parser.parse_args(argv)
    try:
        report = run_integration(json.loads(args.manifest.read_text(encoding="utf-8")), args.root, args.execute)
        print(json.dumps(report, sort_keys=True, indent=2))
        return 0 if not args.execute or report["summary"]["failed"] == 0 and report["summary"]["blocked"] == 0 else 1
    except (OSError, json.JSONDecodeError, IntegrationError) as exc:
        print(json.dumps({"reported": False, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
