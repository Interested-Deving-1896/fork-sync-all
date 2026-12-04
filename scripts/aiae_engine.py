#!/usr/bin/env python3
"""Agnostic Incus Application Engine: offline, deterministic application planner.

This module validates provider-neutral application manifests and emits plans.
It deliberately has no Incus/LXD client, network access, credential handling,
host integration, or mutation implementation.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any


class ManifestError(ValueError):
    """Raised when an application manifest is unsafe or structurally invalid."""


_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")
_SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
_FORBIDDEN_KEYS = {
    "password", "token", "secret", "private_key", "trust_password",
    "mqtt_password", "credential", "client_key",
}
_HIGH_RISK_CAPABILITIES = {
    "privileged", "nesting", "raw-idmap", "gpu", "host-device",
    "host-mount", "host-network", "x11-host-socket", "wayland-host-socket",
}


def _string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{field} must be a non-empty string")
    return value.strip()


def _reject_secrets(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "_")
            if normalized in _FORBIDDEN_KEYS or any(x in normalized for x in ("password", "private_key")):
                raise ManifestError(f"secret-bearing field is prohibited at {path}.{key}; use a secret reference")
            _reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secrets(child, f"{path}[{index}]")
    elif isinstance(value, str):
        if re.search(r"(?i)(mqtt|incus|lxd)?_?(password|token)\s*[:=]\s*\S+", value):
            raise ManifestError(f"possible embedded credential detected at {path}")


def _topology_order(components: list[dict[str, Any]]) -> list[str]:
    names = {c["name"] for c in components}
    edges: dict[str, set[str]] = defaultdict(set)
    indegree = {name: 0 for name in names}
    for component in components:
        for dependency in component.get("depends_on", []):
            if dependency not in names:
                raise ManifestError(f"component {component['name']} depends on unknown component {dependency}")
            if component["name"] not in edges[dependency]:
                edges[dependency].add(component["name"])
                indegree[component["name"]] += 1
    queue = deque(sorted(name for name, degree in indegree.items() if degree == 0))
    ordered: list[str] = []
    while queue:
        current = queue.popleft()
        ordered.append(current)
        for child in sorted(edges[current]):
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
        queue = deque(sorted(queue))
    if len(ordered) != len(names):
        raise ManifestError("application component dependency graph contains a cycle")
    return ordered


def validate_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(manifest, dict):
        raise ManifestError("manifest must be a JSON object")
    _reject_secrets(manifest)
    if manifest.get("schema_version") != 1 or type(manifest.get("schema_version")) is not int:
        raise ManifestError("schema_version must be integer 1")
    app_id = _string(manifest.get("application_id"), "application_id")
    if not _ID.fullmatch(app_id):
        raise ManifestError("application_id must use lowercase letters, digits, dot, underscore or hyphen")
    _string(manifest.get("name"), "name")
    source = manifest.get("source")
    if not isinstance(source, dict):
        raise ManifestError("source must be an object")
    _string(source.get("name"), "source.name")
    _string(source.get("version"), "source.version")
    digest = source.get("digest")
    if digest is not None and (not isinstance(digest, str) or not _SHA256.fullmatch(digest)):
        raise ManifestError("source.digest must be sha256:<64 lowercase hex> when supplied")
    provider = manifest.get("provider")
    if not isinstance(provider, dict) or provider.get("kind") not in ("incus", "lxd"):
        raise ManifestError("provider.kind must explicitly be incus or lxd")
    _string(provider.get("server_id"), "provider.server_id")
    _string(provider.get("project"), "provider.project")
    components = manifest.get("components")
    if not isinstance(components, list) or not components:
        raise ManifestError("components must be a non-empty array")
    seen: set[str] = set()
    for item in components:
        if not isinstance(item, dict):
            raise ManifestError("each component must be an object")
        name = _string(item.get("name"), "component.name")
        if not _ID.fullmatch(name) or name in seen:
            raise ManifestError(f"component name is invalid or duplicated: {name}")
        seen.add(name)
        _string(item.get("image"), f"component {name}.image")
        arch = _string(item.get("architecture"), f"component {name}.architecture")
        if arch not in ("amd64", "arm64", "armhf", "i386", "riscv64", "s390x", "ppc64le"):
            raise ManifestError(f"component {name} uses unsupported/unknown architecture {arch}")
        limits = item.get("limits", {})
        if not isinstance(limits, dict):
            raise ManifestError(f"component {name}.limits must be an object")
        for key in ("memory_mib", "cpu_count"):
            if key in limits and (type(limits[key]) is not int or limits[key] <= 0):
                raise ManifestError(f"component {name}.limits.{key} must be a positive integer")
        capabilities = item.get("capabilities", [])
        if not isinstance(capabilities, list) or any(not isinstance(x, str) for x in capabilities):
            raise ManifestError(f"component {name}.capabilities must be an array of strings")
        if set(capabilities) & _HIGH_RISK_CAPABILITIES:
            raise ManifestError(f"component {name} requests high-risk host capability; separate authorization required")
        deps = item.get("depends_on", [])
        if not isinstance(deps, list) or any(not isinstance(x, str) for x in deps):
            raise ManifestError(f"component {name}.depends_on must be an array of names")
    order = _topology_order(components)
    return {"application_id": app_id, "component_order": order, "component_count": len(components)}


def build_plan(manifest: dict[str, Any]) -> dict[str, Any]:
    validated = validate_manifest(manifest)
    by_name = {item["name"]: item for item in manifest["components"]}
    components = []
    for name in validated["component_order"]:
        item = by_name[name]
        components.append({
            "name": name,
            "image": item["image"],
            "architecture": item["architecture"],
            "depends_on": sorted(item.get("depends_on", [])),
            "limits": {key: item["limits"][key] for key in sorted(item.get("limits", {}))},
            "operation": "request_instance_plan",
        })
    return {
        "schema_version": 1,
        "engine": "aiae",
        "application_id": validated["application_id"],
        "provider": {
            "kind": manifest["provider"]["kind"],
            "server_id": manifest["provider"]["server_id"],
            "project": manifest["provider"]["project"],
        },
        "source": dict(manifest["source"]),
        "component_order": validated["component_order"],
        "components": components,
        "status": "planned",
        "execution": "not_authorized_read_only_plan",
        "read_only": True,
        "provider_calls": 0,
        "host_changes": 0,
        "credential_values": "not_collected",
        "high_risk_capabilities": "denied",
        "live_deployment": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON application manifest")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args(argv)
    try:
        manifest = json.loads(Path(args.input).read_text(encoding="utf-8"))
        plan = build_plan(manifest)
    except (OSError, json.JSONDecodeError, ManifestError) as exc:
        print(f"AIAE: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(plan, indent=2, sort_keys=True))
    else:
        print(f"# AIAE plan: {plan['application_id']}\n")
        print(f"- Provider: {plan['provider']['kind']} / {plan['provider']['server_id']}")
        print(f"- Project: {plan['provider']['project']}")
        print(f"- Components: {', '.join(plan['component_order'])}")
        print("- Status: planned (read-only; no provider calls or host changes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
