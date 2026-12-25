from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("aiae_engine", ROOT / "scripts" / "aiae_engine.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def manifest(**overrides):
    value = {
        "schema_version": 1,
        "application_id": "demo-stack",
        "name": "Demo stack",
        "source": {"name": "example/catalogue", "version": "1.2.3", "digest": "sha256:" + "a" * 64},
        "provider": {"kind": "incus", "server_id": "test-server", "project": "aiae-test"},
        "components": [
            {"name": "database", "image": "images:debian/13", "architecture": "amd64", "limits": {"memory_mib": 1024}},
            {"name": "web", "image": "images:debian/13", "architecture": "amd64", "depends_on": ["database"], "limits": {"cpu_count": 2}},
        ],
    }
    value.update(overrides)
    return value


def test_plan_is_deterministic_and_dependency_ordered():
    plan = MODULE.build_plan(manifest())
    assert plan["component_order"] == ["database", "web"]
    assert plan["components"][1]["depends_on"] == ["database"]
    assert plan["read_only"] is True
    assert plan["provider_calls"] == 0
    assert plan["host_changes"] == 0
    assert plan["live_deployment"] is False
    assert plan == MODULE.build_plan(manifest())


def test_rejects_embedded_secret_fields_and_secret_values():
    bad = manifest()
    bad["components"][0]["environment"] = {"MQTT_PASSWORD": "not-a-real-secret"}
    try:
        MODULE.build_plan(bad)
    except MODULE.ManifestError as exc:
        assert "secret-bearing" in str(exc)
    else:
        raise AssertionError("secret field must be rejected")


def test_rejects_high_risk_host_capabilities():
    bad = manifest()
    bad["components"][0]["capabilities"] = ["privileged", "host-device"]
    try:
        MODULE.build_plan(bad)
    except MODULE.ManifestError as exc:
        assert "high-risk" in str(exc)
    else:
        raise AssertionError("high-risk capability must be denied")


def test_rejects_unknown_provider_and_unknown_architecture():
    for changes in ({"provider": {"kind": "docker", "server_id": "s", "project": "p"}},
                    {"components": [{"name": "app", "image": "img", "architecture": "mips"}]}):
        bad = manifest()
        bad.update(changes)
        try:
            MODULE.build_plan(bad)
        except MODULE.ManifestError:
            pass
        else:
            raise AssertionError("unknown provider/architecture must fail closed")


def test_rejects_unknown_dependency_and_cycles():
    bad = manifest()
    bad["components"][0]["depends_on"] = ["missing"]
    try:
        MODULE.build_plan(bad)
    except MODULE.ManifestError as exc:
        assert "unknown component" in str(exc)
    else:
        raise AssertionError("unknown dependency must fail")
    cycle = manifest()
    cycle["components"][0]["depends_on"] = ["web"]
    try:
        MODULE.build_plan(cycle)
    except MODULE.ManifestError as exc:
        assert "cycle" in str(exc)
    else:
        raise AssertionError("cycle must fail")


def test_rejects_duplicate_component_ids_and_bad_source_digest():
    bad = manifest()
    bad["components"][1]["name"] = "database"
    try:
        MODULE.build_plan(bad)
    except MODULE.ManifestError as exc:
        assert "duplicated" in str(exc)
    else:
        raise AssertionError("duplicate component must fail")
    bad = manifest()
    bad["source"]["digest"] = "sha256:bad"
    try:
        MODULE.build_plan(bad)
    except MODULE.ManifestError as exc:
        assert "digest" in str(exc)
    else:
        raise AssertionError("invalid digest must fail")
