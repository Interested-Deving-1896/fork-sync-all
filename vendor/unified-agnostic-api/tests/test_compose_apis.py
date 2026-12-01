import importlib.util
from pathlib import Path

import pytest
import yaml

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "compose_apis.py"
SPEC = importlib.util.spec_from_file_location("compose_apis", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_yaml(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(value, sort_keys=False), encoding="utf-8")


def api(api_id="uaapi", order=10, prefix=""):
    item = {
        "id": api_id, "owner": "example/project", "role": "foundation",
        "contract_version": "1", "enabled": True, "order": order,
        "routes_file": "routes.yml", "adapter_root": ".",
    }
    if prefix:
        item["route_prefix"] = prefix
    return item


def setup(tmp_path, apis, path="/health", auth=None):
    (tmp_path / "adapters").mkdir(exist_ok=True)
    (tmp_path / "adapters" / "ok.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    route = {"path": path, "script": "adapters/ok.sh", "method": "get"}
    if auth is not None:
        route["auth"] = auth
    write_yaml(tmp_path / "routes.yml", {"routes": [route]})
    registry = tmp_path / "apis.yml"
    write_yaml(registry, {"schema_version": "1.0", "collision_policy": "reject", "apis": apis})
    return registry


def test_deterministic_order_and_metadata(tmp_path):
    registry = setup(tmp_path, [api("fsa-api", 20, "/api/fsa"), api("uaapi", 10)])
    result = MODULE.compose(registry, tmp_path)
    assert [r["api_id"] for r in result["routes"]] == ["uaapi", "fsa-api"]
    assert result["routes"][1]["path"] == "/api/fsa/health"
    assert result["routes"][0]["method"] == "GET"
    assert result["routes"][0]["api_contract_version"] == "1"


def test_prefix_and_auth_preserved(tmp_path):
    registry = setup(tmp_path, [api("bdfs-api", 30, "/api/bdfs")], auth=True)
    result = MODULE.compose(registry, tmp_path)
    assert result["routes"][0]["path"] == "/api/bdfs/health"
    assert result["routes"][0]["auth"] is True


def test_rejects_route_collision(tmp_path):
    registry = setup(tmp_path, [api("uaapi", 10), api("fsa-api", 20)])
    with pytest.raises(MODULE.CompositionError, match="route collision"):
        MODULE.compose(registry, tmp_path)


def test_rejects_duplicate_ids_and_orders(tmp_path):
    registry = setup(tmp_path, [api("uaapi", 10), api("uaapi", 20)])
    with pytest.raises(MODULE.CompositionError, match="duplicate API id"):
        MODULE.compose(registry, tmp_path)
    registry = setup(tmp_path, [api("uaapi", 10), api("fsa-api", 10)])
    with pytest.raises(MODULE.CompositionError, match="unique non-negative"):
        MODULE.compose(registry, tmp_path)


@pytest.mark.parametrize("bad", ["../escape.sh", "/tmp/escape.sh", "adapters/../escape.sh"])
def test_rejects_unsafe_or_missing_script(tmp_path, bad):
    registry = setup(tmp_path, [api()])
    doc = yaml.safe_load((tmp_path / "routes.yml").read_text())
    doc["routes"][0]["script"] = bad
    write_yaml(tmp_path / "routes.yml", doc)
    with pytest.raises(MODULE.CompositionError):
        MODULE.compose(registry, tmp_path)


@pytest.mark.parametrize("path", ["/api/../admin", "/api/./admin", "/api//admin", "/api/admin/"])
def test_rejects_unsafe_route_path(tmp_path, path):
    registry = setup(tmp_path, [api()], path=path)
    with pytest.raises(MODULE.CompositionError, match="route path"):
        MODULE.compose(registry, tmp_path)


def test_disabled_api_is_skipped_without_loading_files(tmp_path):
    item = api()
    item["enabled"] = False
    item["routes_file"] = "missing.yml"
    registry = setup(tmp_path, [item])
    assert MODULE.compose(registry, tmp_path)["routes"] == []


def test_plan_does_not_execute_adapter(tmp_path):
    setup(tmp_path, [api()])
    marker = tmp_path / "executed"
    script = tmp_path / "adapters" / "ok.sh"
    script.write_text(f"#!/bin/sh\ntouch {marker}\n", encoding="utf-8")
    registry = setup(tmp_path, [api()])
    MODULE.compose(registry, tmp_path)
    assert not marker.exists()
