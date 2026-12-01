import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).parents[1] / "fsa-api" / "multi-api" / "compose_routes.py"
SPEC = importlib.util.spec_from_file_location("compose_routes", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_yaml(path, value):
    import yaml
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(value, sort_keys=False), encoding="utf-8")


def setup_registry(tmp_path, apis, route_path="/health", route_auth=None):
    (tmp_path / "adapters").mkdir()
    (tmp_path / "adapters" / "ok.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    route = {"path": route_path, "script": "adapters/ok.sh", "method": "GET"}
    if route_auth is not None:
        route["auth"] = route_auth
    write_yaml(tmp_path / "routes.yml", {"routes": [route]})
    registry = tmp_path / "apis.yml"
    write_yaml(registry, {"schema_version": "1.0", "collision_policy": "reject", "apis": apis})
    return registry


def api(api_id="uaapi", order=10, prefix=""):
    item = {
        "id": api_id, "owner": "example/project", "role": "foundation",
        "contract_version": "1", "enabled": True, "order": order,
        "routes_file": "routes.yml",
    }
    if prefix:
        item["route_prefix"] = prefix
    return item


def test_composes_and_prefixes_routes(tmp_path):
    registry = setup_registry(tmp_path, [api("bdfs-api", 20, "/api/bdfs")])
    result = MODULE.compose(registry, tmp_path)
    assert result["routes"][0]["path"] == "/api/bdfs/health"
    assert result["routes"][0]["api_id"] == "bdfs-api"


def test_preserves_route_authentication_metadata(tmp_path):
    registry = setup_registry(tmp_path, [api()], route_auth=True)
    result = MODULE.compose(registry, tmp_path)
    assert result["routes"][0]["auth"] is True


def test_rejects_non_boolean_route_authentication_metadata(tmp_path):
    registry = setup_registry(tmp_path, [api()], route_auth="true")
    with pytest.raises(MODULE.RegistryError, match="route auth must be boolean"):
        MODULE.compose(registry, tmp_path)


def test_rejects_route_collision(tmp_path):
    registry = setup_registry(tmp_path, [api("uaapi", 10), api("bdfs-api", 20)])
    with pytest.raises(MODULE.RegistryError, match="route collision"):
        MODULE.compose(registry, tmp_path)


def test_rejects_duplicate_ids(tmp_path):
    registry = setup_registry(tmp_path, [api("uaapi", 10), api("uaapi", 20)])
    with pytest.raises(MODULE.RegistryError, match="duplicate API id"):
        MODULE.compose(registry, tmp_path)


def test_rejects_path_traversal(tmp_path):
    entry = api()
    entry["routes_file"] = "../outside.yml"
    registry = setup_registry(tmp_path, [entry])
    with pytest.raises(MODULE.RegistryError, match="unsafe path|escapes repository root"):
        MODULE.compose(registry, tmp_path)


@pytest.mark.parametrize("prefix", [
    "/api/../admin",
    "/api/./admin",
    "/api//admin",
    "api/bdfs",
])
def test_rejects_unsafe_route_prefix(tmp_path, prefix):
    registry = setup_registry(tmp_path, [api("bdfs-api", 20, prefix)])
    with pytest.raises(MODULE.RegistryError, match="route_prefix"):
        MODULE.compose(registry, tmp_path)


@pytest.mark.parametrize("route_path", [
    "/api/../admin",
    "/api/./admin",
    "/api//admin",
    "/api/admin/",
])
def test_rejects_unsafe_route_path(tmp_path, route_path):
    registry = setup_registry(tmp_path, [api()], route_path=route_path)
    with pytest.raises(MODULE.RegistryError, match="route path"):
        MODULE.compose(registry, tmp_path)


def test_disabled_api_is_not_loaded(tmp_path):
    entry = api()
    entry["enabled"] = False
    entry["routes_file"] = "missing.yml"
    registry = setup_registry(tmp_path, [entry])
    assert MODULE.compose(registry, tmp_path)["routes"] == []


def test_vendored_uaa_runtime_copies_are_complete_and_mergeable(tmp_path):
    import py_compile
    import subprocess
    import sys

    repo_root = Path(__file__).parents[1]
    destinations = [
        repo_root / "vendor" / "unified-agnostic-api",
        repo_root / "fsa-api" / "uaa",
    ]
    required = [
        "lib/log.sh",
        "lib/shared.sh",
        "lib/routes.sh",
        "config/routes.yml",
        "server/deploy-cgi.sh",
        "scripts/uaa-merge-routes.py",
        "scripts/compose_apis.py",
        "config/api-registry.schema.json",
        "docs/api-composition.md",
        "tests/test_compose_apis.py",
    ]

    for relative in required:
        left = (destinations[0] / relative).read_bytes()
        right = (destinations[1] / relative).read_bytes()
        assert left == right, f"vendored copies differ: {relative}"

    for index, root in enumerate(destinations):
        for relative in required:
            assert (root / relative).is_file(), f"missing {root / relative}"

        for relative in ("lib/log.sh", "lib/shared.sh", "lib/routes.sh", "server/deploy-cgi.sh"):
            result = subprocess.run(
                ["bash", "-n", str(root / relative)],
                capture_output=True,
                text=True,
                check=False,
            )
            assert result.returncode == 0, result.stderr

        py_compile.compile(
            str(root / "scripts" / "uaa-merge-routes.py"),
            cfile=str(tmp_path / f"uaa-merge-routes-{index}.pyc"),
            doraise=True,
        )

        route_file = root / "config" / "routes.yml"
        route_data = MODULE.yaml.safe_load(route_file.read_text(encoding="utf-8"))
        routes = route_data.get("routes")
        assert isinstance(routes, list) and routes
        route_paths = [route.get("path") for route in routes]
        assert all(isinstance(route_path, str) and route_path.startswith("/") for route_path in route_paths)
        assert len(route_paths) == len(set(route_paths)), "duplicate UAAPI route paths"
        for route in routes:
            assert route.get("method") in {"GET", "POST", "PUT", "DELETE", "ANY"}
            assert isinstance(route.get("script"), str) and route["script"]
            if "auth" in route:
                assert isinstance(route["auth"], bool)

        toggles_file = tmp_path / f"uaa-toggles-{index}.yml"
        output_file = tmp_path / f"uaa-merged-routes-{index}.yml"
        toggles_file.write_text("toggles: {}\n", encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable,
                str(root / "scripts" / "uaa-merge-routes.py"),
                str(toggles_file),
                str(output_file),
                str(route_file),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        merged = MODULE.yaml.safe_load(output_file.read_text(encoding="utf-8"))
        assert merged["routes"] == routes


def test_all_shared_uaapi_runtime_paths_are_identical_between_consumers():
    roots = [
        Path(__file__).parents[1] / "vendor" / "unified-agnostic-api",
        Path(__file__).parents[1] / "fsa-api" / "uaa",
    ]
    for relative in ("adapters", "cli", "lib", "server"):
        left = {p.relative_to(roots[0]).as_posix() for p in (roots[0] / relative).rglob("*") if p.is_file()}
        right = {p.relative_to(roots[1]).as_posix() for p in (roots[1] / relative).rglob("*") if p.is_file()}
        assert left == right, f"UAAPI runtime file sets differ under {relative}"
        for name in sorted(left):
            assert (roots[0] / name).read_bytes() == (roots[1] / name).read_bytes(), f"UAAPI copies differ: {name}"

    shared_files = [
        "config/api-registry.schema.json", "config/hooks.json", "config/routes.yml",
        "config/toggles.yml", "docs/adapter-authoring.md", "docs/api-composition.md",
        "scripts/compose_apis.py", "scripts/scaffold-consumer.sh",
        "scripts/uaa-merge-routes.py", "tests/test_compose_apis.py",
    ]
    for relative in shared_files:
        assert (roots[0] / relative).read_bytes() == (roots[1] / relative).read_bytes(), relative
