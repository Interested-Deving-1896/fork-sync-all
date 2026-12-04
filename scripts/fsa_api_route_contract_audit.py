#!/usr/bin/env python3
"""Audit declared API route requirements against inspected backend capabilities.

Offline/static only: this tool parses route manifests and compares their auth
and method requirements with a conservative capability profile. It never
starts a server, validates credentials, or proves deployed enforcement.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

# These profiles intentionally describe the inspected current wiring, not
# hypothetical capabilities of the underlying third-party servers.
BACKENDS = {
    "shell2http": {"bearer_auth": False, "method_enforcement": False, "secret_header": False},
    "cgi": {"bearer_auth": False, "method_enforcement": False, "secret_header": False},
    "webhook": {"bearer_auth": False, "method_enforcement": False, "secret_header": True},
}
# Actual script roots used by fsa-start.sh and deploy-cgi.sh.
BACKEND_SCRIPT_ROOTS = {
    "shell2http": Path("fsa-api"),
    "webhook": Path("fsa-api"),
    "cgi": Path("fsa-api"),
}


def default_route_manifests(root: Path = Path(".")) -> list[Path]:
    """Return the manifests merged by fsa-start.sh for the active local config."""
    fsa_root = root / "fsa-api"
    manifests = [
        fsa_root / "uaa/config/routes.yml",
        fsa_root / "config/fsa-routes.yml",
    ]
    consumer_config = fsa_root / "config/fsa-consumer.yml"
    if consumer_config.is_file():
        with consumer_config.open(encoding="utf-8") as stream:
            document = yaml.safe_load(stream) or {}
        if not isinstance(document, dict):
            raise ValueError(f"{consumer_config}: expected a mapping")
        consumer = document.get("consumer", {}) or {}
        if not isinstance(consumer, dict):
            raise ValueError(f"{consumer_config}: consumer must be a mapping")
        if consumer.get("enabled", False) is True and consumer.get("serve_alongside_fsa", True) is True:
            configured_path = consumer.get("routes_file")
            if not isinstance(configured_path, str) or not configured_path:
                raise ValueError(f"{consumer_config}: enabled alongside consumer requires routes_file")
            manifests.append(root / configured_path)
    return manifests


def load_routes(paths: list[Path]) -> list[dict[str, Any]]:
    routes: list[dict[str, Any]] = []
    for path in paths:
        with path.open(encoding="utf-8") as stream:
            document = yaml.safe_load(stream)
        if not isinstance(document, dict) or "routes" not in document:
            raise ValueError(f"{path}: expected a mapping with a routes list")
        if not isinstance(document["routes"], list):
            raise ValueError(f"{path}: expected routes to be a list")
        for index, route in enumerate(document["routes"]):
            if not isinstance(route, dict):
                raise ValueError(f"{path}: routes[{index}] must be a mapping")
            item = dict(route)
            item["_manifest"] = path.as_posix()
            item["_index"] = index
            if path.parts[-3:] == ("uaa", "config", "routes.yml"):
                # fsa-start.sh prefixes UAA-relative paths before merging.
                item["_script_root_prefix"] = "uaa"
            routes.append(item)
    if not routes:
        raise ValueError("no routes declared across the supplied manifests")
    return routes


def audit(
    routes: list[dict[str, Any]], backend: str, *, script_root: Path | None = None
) -> dict[str, Any]:
    profile = BACKENDS.get(backend)
    if profile is None:
        return {
            "schema_version": "1.1.0",
            "backend": backend,
            "status": "unknown_backend_hold",
            "startup_allowed_for_declared_contract": False,
            "routes": [],
            "errors": [f"unsupported backend: {backend}"],
        }
    if not routes:
        return {
            "schema_version": "1.1.0",
            "backend": backend,
            "status": "invalid_input_hold",
            "startup_allowed_for_declared_contract": False,
            "route_count": 0,
            "hold_count": 0,
            "routes": [],
            "errors": ["no routes declared"],
        }

    results = []
    errors: list[str] = []
    seen: set[tuple[str, str]] = set()
    seen_paths: set[str] = set()
    seen_cgi_names: set[str] = set()
    seen_webhook_ids: set[str] = set()
    for route in routes:
        path = route.get("path")
        script = route.get("script")
        raw_method = route.get("method", "")
        raw_auth = route.get("auth", False)
        route_errors = []

        if not isinstance(path, str) or not path.startswith("/"):
            route_errors.append("invalid_or_missing_path")
        if not isinstance(script, str) or not script:
            route_errors.append("missing_script")

        script_path_status = "not_checked"
        resolved_script_path = None
        if script_root is not None and isinstance(script, str) and script:
            candidate = Path(script)
            prefix = route.get("_script_root_prefix")
            if prefix and not candidate.is_absolute():
                candidate = Path(prefix) / candidate
            root_resolved = script_root.resolve()
            if candidate.is_absolute():
                script_path_status = "outside_root"
                route_errors.append("script_path_outside_root")
            else:
                try:
                    resolved = (script_root / candidate).resolve()
                    resolved.relative_to(root_resolved)
                    resolved_script_path = resolved.as_posix()
                    if not resolved.is_file():
                        script_path_status = "missing"
                        route_errors.append("script_path_not_found")
                    else:
                        script_path_status = "exists"
                except ValueError:
                    script_path_status = "outside_root"
                    route_errors.append("script_path_outside_root")
                except (OSError, RuntimeError):
                    script_path_status = "unresolvable"
                    route_errors.append("script_path_unresolvable")

        method = ""
        if not isinstance(raw_method, str):
            route_errors.append("invalid_method_declaration")
        else:
            method = raw_method.strip().upper()
            if "method" in route and not method:
                route_errors.append("invalid_method_declaration")
            if method and method not in {"GET", "POST", "PUT", "DELETE", "ANY"}:
                route_errors.append("unsupported_method_declaration")

        if not isinstance(raw_auth, bool):
            route_errors.append("invalid_auth_declaration")
        auth_required = raw_auth is True

        key = (str(path), method)
        if key in seen:
            route_errors.append("duplicate_path_method")
        seen.add(key)
        if isinstance(path, str):
            if path in seen_paths:
                route_errors.append("duplicate_backend_route_path")
            seen_paths.add(path)

        cgi_name = None
        if backend == "cgi" and isinstance(script, str) and script:
            cgi_name = route.get("cgi_name") or Path(script).name
            if (
                not isinstance(cgi_name, str)
                or not cgi_name
                or cgi_name in {".", ".."}
                or Path(cgi_name).name != cgi_name
            ):
                route_errors.append("invalid_cgi_name")
                cgi_name = None
            elif cgi_name in seen_cgi_names:
                route_errors.append("cgi_name_collision")
            else:
                seen_cgi_names.add(cgi_name)

        webhook_id = None
        if backend == "webhook" and isinstance(path, str):
            webhook_id = path.lstrip("/").replace("/", "-")
            if webhook_id in seen_webhook_ids:
                route_errors.append("webhook_hook_id_collision")
            seen_webhook_ids.add(webhook_id)

        auth_status = "not_required"
        if auth_required:
            auth_status = "not_enforced"
            route_errors.append("bearer_auth_requirement_not_enforced")
        method_status = "not_declared"
        if method:
            method_status = "not_enforced"
            route_errors.append("http_method_requirement_not_enforced")
        secret_status = "not_applicable"
        if backend == "webhook" and "secret" in route:
            secret = route.get("secret")
            secret_status = (
                "configured_header_secret"
                if isinstance(secret, str) and secret
                else "invalid_or_empty_secret"
            )
            if secret_status != "configured_header_secret":
                route_errors.append("webhook_secret_empty_or_invalid")
        elif backend == "webhook":
            secret_status = "missing"

        result = {
            "manifest": route.get("_manifest", ""),
            "index": route.get("_index", -1),
            "path": path,
            "script": script,
            "script_path_status": script_path_status,
            "resolved_script_path": resolved_script_path,
            "cgi_name": cgi_name,
            "webhook_id": webhook_id,
            "method": method or None,
            "auth_required": auth_required,
            "auth_status": auth_status,
            "method_status": method_status,
            "webhook_secret_status": secret_status,
            "status": "hold" if route_errors else "requirements_not_declared",
            "errors": route_errors,
        }
        results.append(result)
        errors.extend(f"{path or '<missing>'}: {error}" for error in route_errors)

    return {
        "schema_version": "1.1.0",
        "backend": backend,
        "status": "hold" if errors else "no_declared_requirements",
        "startup_allowed_for_declared_contract": not errors,
        "route_count": len(results),
        "hold_count": sum(item["status"] == "hold" for item in results),
        "routes": results,
        "errors": errors,
        "limitations": [
            "Static manifest audit only; it does not inspect a deployed process or reverse proxy.",
            "Backend capability profiles describe the inspected FSA adapter wiring, not third-party product capabilities.",
            "Script path checks use the roots assigned by the current FSA server wiring; they do not prove that the target file is executable or reachable at runtime.",
            "A webhook secret header is not equivalent to the declared FSA_AUTH bearer-token contract.",
            "No credentials are read, tested, emitted, or stored; no server or provider API is contacted.",
            "A no-error result means only that no auth/method requirements were declared for these routes.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", required=True, choices=sorted(BACKENDS))
    parser.add_argument(
        "--routes",
        nargs="+",
        type=Path,
        default=None,
    )
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        # Resolve defaults only after parsing --repo-root. Computing this
        # argparse default at module startup incorrectly binds it to CWD.
        route_paths = args.routes if args.routes is not None else default_route_manifests(args.repo_root)
        script_root = args.repo_root / BACKEND_SCRIPT_ROOTS[args.backend]
        report = audit(load_routes(route_paths), args.backend, script_root=script_root)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        report = {
            "schema_version": "1.1.0",
            "backend": args.backend,
            "status": "invalid_input_hold",
            "startup_allowed_for_declared_contract": False,
            "routes": [],
            "errors": [str(exc)],
        }
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output == "-":
        print(rendered, end="")
    else:
        Path(args.output).write_text(rendered, encoding="utf-8")
    return 0 if report["startup_allowed_for_declared_contract"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
