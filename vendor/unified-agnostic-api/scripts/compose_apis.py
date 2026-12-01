#!/usr/bin/env python3
"""Validate and deterministically compose provider-neutral API route manifests.

The composer is deliberately plan-only: it reads manifests and adapter metadata,
never imports or executes adapters, starts services, or mutates provider resources.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import yaml

API_ID = re.compile(r"^[a-z][a-z0-9-]{1,62}$")
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "ANY"}
SAFE_ROUTE = re.compile(r"^/[A-Za-z0-9_./:{}-]*$")


class CompositionError(ValueError):
    """Invalid or unsafe API composition input."""


def _load_yaml(path: Path):
    try:
        with path.open(encoding="utf-8") as stream:
            value = yaml.safe_load(stream)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise CompositionError(f"cannot read YAML {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise CompositionError(f"YAML document must be a mapping: {path}")
    return value


def _safe_file(value: str, root: Path, field: str, *, must_exist: bool = True) -> Path:
    if not isinstance(value, str) or not value or os.path.isabs(value) or "\\" in value:
        raise CompositionError(f"{field} must be a non-empty repository-relative POSIX path")
    parts = Path(value).parts
    if any(part in {"", ".", ".."} for part in parts):
        raise CompositionError(f"{field} contains an unsafe path: {value}")
    candidate = root / value
    cursor = root
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise CompositionError(f"{field} must not traverse symlinks: {value}")
    try:
        resolved = candidate.resolve(strict=must_exist)
        resolved.relative_to(root.resolve())
    except (OSError, ValueError) as exc:
        raise CompositionError(f"{field} escapes the repository or does not exist: {value}") from exc
    if must_exist and not resolved.is_file():
        raise CompositionError(f"{field} is not a regular file: {value}")
    return resolved


def _safe_route(value: str, field: str, *, allow_root: bool = False) -> str:
    if not isinstance(value, str) or not SAFE_ROUTE.fullmatch(value) or not value.startswith("/"):
        raise CompositionError(f"{field} must be an absolute, safe URL path")
    if "//" in value or (value.endswith("/") and not (allow_root and value == "/")):
        raise CompositionError(f"{field} must not contain empty path segments")
    if any(part in {".", ".."} for part in value.split("/")[1:]):
        raise CompositionError(f"{field} must not contain dot segments")
    return value


def compose(registry_path: Path, repo_root: Path) -> dict:
    root = repo_root.resolve(strict=True)
    registry_file = registry_path.resolve(strict=True)
    try:
        registry_file.relative_to(root)
    except ValueError as exc:
        raise CompositionError("registry must be inside repository root") from exc
    registry = _load_yaml(registry_file)
    if registry.get("schema_version") != "1.0":
        raise CompositionError("schema_version must be '1.0'")
    if registry.get("collision_policy") != "reject":
        raise CompositionError("collision_policy must be 'reject'")
    apis = registry.get("apis")
    if not isinstance(apis, list) or not apis:
        raise CompositionError("apis must be a non-empty list")

    ids, orders, owners, merged = set(), set(), {}, []
    normalized = sorted(apis, key=lambda item: item.get("order", -1) if isinstance(item, dict) else -1)
    for api in normalized:
        if not isinstance(api, dict):
            raise CompositionError("each API entry must be a mapping")
        api_id = api.get("id")
        if not isinstance(api_id, str) or not API_ID.fullmatch(api_id):
            raise CompositionError(f"invalid API id: {api_id!r}")
        if api_id in ids:
            raise CompositionError(f"duplicate API id: {api_id}")
        ids.add(api_id)
        order = api.get("order")
        if not isinstance(order, int) or isinstance(order, bool) or order < 0 or order in orders:
            raise CompositionError(f"API {api_id}: order must be a unique non-negative integer")
        orders.add(order)
        if not isinstance(api.get("owner"), str) or not api["owner"].strip():
            raise CompositionError(f"API {api_id}: owner is required")
        if api.get("role") not in {"foundation", "domain", "extension"}:
            raise CompositionError(f"API {api_id}: unsupported role")
        version = api.get("contract_version")
        if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\\.[0-9]+){0,2}", version):
            raise CompositionError(f"API {api_id}: invalid contract_version")
        if not isinstance(api.get("enabled"), bool):
            raise CompositionError(f"API {api_id}: enabled must be boolean")
        if not api["enabled"]:
            continue

        routes_path = _safe_file(api.get("routes_file"), root, f"API {api_id} routes_file")
        adapter_root_value = api.get("adapter_root", ".")
        if not isinstance(adapter_root_value, str) or os.path.isabs(adapter_root_value) or "\\" in adapter_root_value:
            raise CompositionError(f"API {api_id}: adapter_root must be repository-relative")
        adapter_root = (root / adapter_root_value).resolve(strict=True)
        try:
            adapter_root.relative_to(root)
        except ValueError as exc:
            raise CompositionError(f"API {api_id}: adapter_root escapes repository") from exc
        if not adapter_root.is_dir():
            raise CompositionError(f"API {api_id}: adapter_root is not a directory")
        routes = _load_yaml(routes_path).get("routes")
        if not isinstance(routes, list):
            raise CompositionError(f"API {api_id}: route manifest must contain a routes list")
        prefix = api.get("route_prefix", "")
        if not isinstance(prefix, str):
            raise CompositionError(f"API {api_id}: route_prefix must be a string")
        if prefix:
            prefix = _safe_route(prefix, f"API {api_id} route_prefix")

        for route in routes:
            if not isinstance(route, dict):
                raise CompositionError(f"API {api_id}: route must be a mapping")
            path = _safe_route(route.get("path"), f"API {api_id} route path", allow_root=True)
            method = route.get("method", "GET")
            if not isinstance(method, str) or method.upper() not in METHODS:
                raise CompositionError(f"API {api_id}: unsupported method {method!r}")
            method = method.upper()
            auth = route.get("auth", False)
            if not isinstance(auth, bool):
                raise CompositionError(f"API {api_id}: route auth must be boolean")
            script = route.get("script")
            script_file = _safe_file(script, adapter_root, f"API {api_id} route script")
            composed_path = f"{prefix}{path}" if prefix and path != "/" else (prefix or path)
            composed_path = _safe_route(composed_path, f"API {api_id} composed route", allow_root=True)
            key = (method, composed_path)
            if key in owners:
                raise CompositionError(
                    f"route collision {method} {composed_path}: {owners[key]} and {api_id}"
                )
            owners[key] = api_id
            item = dict(route)
            item.update({
                "path": composed_path,
                "method": method,
                "script": script_file.relative_to(root).as_posix(),
                "api_id": api_id,
                "api_owner": api["owner"],
                "api_contract_version": version,
            })
            merged.append(item)

    return {"schema_version": "1.0", "collision_policy": "reject", "routes": merged}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        result = compose(args.registry.resolve(), args.repo_root.resolve())
        rendered = yaml.safe_dump(result, sort_keys=False, allow_unicode=True)
        if args.output and not args.dry_run:
            output = args.output.resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered, encoding="utf-8")
            print(f"wrote: {output}")
        else:
            print(rendered, end="")
        print(f"valid: composed {len(result['routes'])} routes", file=sys.stderr)
        return 0
    except CompositionError as exc:
        print(f"invalid API registry: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
