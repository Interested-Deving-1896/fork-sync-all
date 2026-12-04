from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "incus_artifact_engine", ROOT / "scripts" / "incus_artifact_engine.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def artifact(kind, content=None, **extra):
    value = {"id": extra.pop("id", "a1"), "source_type": kind}
    if content is not None:
        value["content"] = content
    value.update(extra)
    return value


def plan(*items):
    return MODULE.build_plan({"schema_version": 1, "artifacts": list(items)})


def test_oci_image_defaults_to_native_incus_oci_and_warns_on_mutable_tag():
    result = plan(artifact("oci_image", source_ref="docker.io/library/alpine:3.21"))
    item = result["plans"][0]
    assert result["target_runtime"] == "incus"
    assert item["status"] == "converted_with_warnings"
    assert any(m["target"].startswith("Incus native OCI") for m in item["mappings"])
    assert any("mutable" in warning for warning in item["warnings"])
    assert item["execution"] == "none"


def test_oci_digest_is_preserved_as_immutable_source_identity():
    ref = "ghcr.io/example/app@sha256:" + "a" * 64
    item = plan(artifact("oci_image", source_ref=ref))["plans"][0]
    assert item["source_ref"] == ref
    assert any("digest" in m["source"] for m in item["mappings"])
    assert item["warnings"] == []


def test_oci_reference_with_embedded_credentials_is_unsafe():
    item = plan(artifact("oci_image", source_ref="https://user:password@registry.example/app:latest"))["plans"][0]
    assert item["status"] == "unsafe"


def test_dockerfile_is_a_build_recipe_not_a_runtime():
    dockerfile = "FROM alpine:3.21\nENV APP_MODE=prod\nWORKDIR /srv/app\nEXPOSE 8080\nCMD [\"app\"]\n"
    item = plan(artifact("dockerfile", dockerfile))["plans"][0]
    assert item["target"]["runtime"] == "incus"
    assert any(m["target"] == "daemonless OCI build input" for m in item["mappings"])
    assert "oci-image-consumption" in item["incus_capabilities_required"]


def test_dockerfile_unsupported_instruction_fails_closed():
    item = plan(artifact("dockerfile", "FROM alpine\nSOMEUNKNOWN value\n"))["plans"][0]
    assert item["status"] == "unsupported"
    assert any("unknown Dockerfile instructions" in loss for loss in item["losses"])


def test_dockerfile_embedded_password_is_unsafe_without_echoing_value():
    item = plan(artifact("dockerfile", "FROM alpine\nENV API_PASSWORD=do-not-copy-this\n"))["plans"][0]
    assert item["status"] == "unsafe"
    assert "do-not-copy-this" not in json.dumps(item)


def test_compose_services_become_ordered_incus_instance_plan():
    compose = {
        "services": {
            "db": {"image": "postgres:17"},
            "web": {"image": "ghcr.io/example/web@sha256:" + "b" * 64,
                    "depends_on": ["db"], "ports": ["8080:80"],
                    "volumes": ["data:/var/lib/app"], "environment": {"MODE": "prod"}}
        }
    }
    item = plan(artifact("compose", compose))["plans"][0]
    assert item["status"] == "planned"
    assert any("db -> web" in m["target"] for m in item["mappings"])
    assert "proxy-devices" in item["incus_capabilities_required"]
    assert "disk-devices" in item["incus_capabilities_required"]


def test_compose_cycle_is_unsupported():
    compose = {"services": {"a": {"image": "a", "depends_on": ["b"]},
                            "b": {"image": "b", "depends_on": ["a"]}}}
    item = plan(artifact("compose", compose))["plans"][0]
    assert item["status"] == "unsupported"
    assert any("cycle" in loss for loss in item["losses"])


def test_compose_privileged_service_is_not_silently_translated():
    compose = {"services": {"app": {"image": "example/app", "privileged": True}}}
    item = plan(artifact("compose", compose))["plans"][0]
    assert item["status"] == "unsupported"
    assert any("privileged" in loss for loss in item["losses"])


def test_lxd_common_config_and_devices_map_to_incus():
    lxd = {
        "config": {"limits.cpu": "2", "limits.memory": "2GiB", "user.role": "worker"},
        "devices": {
            "root": {"type": "disk", "path": "/", "pool": "default"},
            "eth0": {"type": "nic", "network": "incusbr0"}
        },
        "profiles": ["default"]
    }
    item = plan(artifact("lxd_instance", lxd))["plans"][0]
    assert item["status"] == "converted_with_warnings"
    assert any(m["target"] == "Incus root disk device" for m in item["mappings"])
    assert any(m["target"] == "Incus NIC device" for m in item["mappings"])


def test_lxd_privileged_and_unknown_config_do_not_fall_back_to_lxd():
    lxd = {"config": {"security.privileged": "true", "volatile.some-unknown": "x"}, "devices": {}}
    item = plan(artifact("lxd_instance", lxd))["plans"][0]
    assert item["status"] == "unsupported"
    assert all("lxd" not in m["target"].lower() for m in item["mappings"])


def test_plan_is_deterministic_and_never_executes_or_mutates_sources():
    source = [
        artifact("oci_image", source_ref="registry.example/app@sha256:" + "c" * 64, id="z"),
        artifact("dockerfile", "FROM alpine\n", id="a"),
    ]
    first = MODULE.build_plan({"schema_version": 1, "artifacts": source})
    second = MODULE.build_plan({"schema_version": 1, "artifacts": source})
    assert first == second
    assert [p["artifact_id"] for p in first["plans"]] == ["a", "z"]
    assert first["execution"] == "none"
    assert first["source_mutation"] == "none"
    assert all(p["source_mutation"] == "none" for p in first["plans"])


def test_duplicate_ids_and_unsupported_source_types_are_rejected():
    try:
        plan(artifact("oci_image", source_ref="example/app", id="same"),
             artifact("oci_image", source_ref="example/other", id="same"))
    except MODULE.ArtifactError:
        pass
    else:
        raise AssertionError("duplicate artifact ids must be rejected")
    try:
        plan(artifact("docker_compose", {}))
    except MODULE.ArtifactError:
        pass
    else:
        raise AssertionError("unknown source types must be rejected")
