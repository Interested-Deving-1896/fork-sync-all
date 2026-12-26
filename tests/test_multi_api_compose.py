import importlib.util
import yaml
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
    with pytest.raises(MODULE.RegistryError, match="escapes repository root"):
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


def test_emits_versioned_shared_output_envelope(tmp_path):
    registry = setup_registry(tmp_path, [api()])
    result = MODULE.compose(registry, tmp_path)
    assert result["schema_version"] == "1.0"
    assert result["collision_policy"] == "reject"


def test_normalizes_method_and_script_path(tmp_path):
    registry = setup_registry(tmp_path, [api()])
    routes_file = tmp_path / "routes.yml"
    doc = __import__("yaml").safe_load(routes_file.read_text(encoding="utf-8"))
    doc["routes"][0]["method"] = "get"
    write_yaml(routes_file, doc)
    result = MODULE.compose(registry, tmp_path)
    assert result["routes"][0]["method"] == "GET"
    assert result["routes"][0]["script"] == "adapters/ok.sh"


def test_prefixed_root_route_maps_to_prefix_without_trailing_slash(tmp_path):
    registry = setup_registry(tmp_path, [api("bdfs-api", 30, "/api/bdfs")], route_path="/")
    result = MODULE.compose(registry, tmp_path)
    assert result["routes"][0]["path"] == "/api/bdfs"


@pytest.mark.parametrize("version", ["v1", "1.0.0.1", "", "1..2"])
def test_rejects_non_numeric_dotted_contract_versions(tmp_path, version):
    entry = api()
    entry["contract_version"] = version
    registry = setup_registry(tmp_path, [entry])
    with pytest.raises(MODULE.RegistryError, match="invalid contract_version"):
        MODULE.compose(registry, tmp_path)


def test_rejects_non_string_route_method(tmp_path):
    registry = setup_registry(tmp_path, [api()])
    routes_file = tmp_path / "routes.yml"
    doc = __import__("yaml").safe_load(routes_file.read_text(encoding="utf-8"))
    doc["routes"][0]["method"] = 7
    write_yaml(routes_file, doc)
    with pytest.raises(MODULE.RegistryError, match="unsupported method"):
        MODULE.compose(registry, tmp_path)



def test_shared_uaapi_consumer_conformance_fixture():
    fixture_root = Path(__file__).parent / "fixtures" / "multi-api-conformance"
    repo_root = Path(__file__).parents[1]
    actual = MODULE.compose(fixture_root / "registry.yml", repo_root)
    expected = yaml.safe_load((fixture_root / "expected.yml").read_text(encoding="utf-8"))
    assert actual == expected
