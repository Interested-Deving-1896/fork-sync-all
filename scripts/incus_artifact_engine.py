#!/usr/bin/env python3
"""Offline, deterministic Docker/OCI/LXD artifact planner with Incus as target."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - exercised only in minimal installations
    yaml = None


class ArtifactError(ValueError):
    pass


SECRET_RE = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|private[_-]?key)\s*[:=]\s*[^\s,]+",
    re.IGNORECASE,
)
UNSAFE_COMPOSE_KEYS = {
    "privileged", "cap_add", "devices", "pid", "network_mode", "security_opt"
}
DOCKER_INSTRUCTIONS = {
    "FROM", "ARG", "ENV", "RUN", "COPY", "ADD", "WORKDIR", "USER",
    "ENTRYPOINT", "CMD", "EXPOSE", "HEALTHCHECK", "LABEL", "SHELL",
    "STOPSIGNAL", "VOLUME", "ONBUILD"
}
LXD_CONFIG_ALLOWLIST = {
    "limits.cpu", "limits.memory", "boot.autostart", "boot.autostart.delay",
    "boot.autostart.priority", "environment.LANG", "environment.TZ",
    "security.protection.delete", "security.protection.shift"
}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _load_structured(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if not isinstance(value, str):
        raise ArtifactError("structured artifact content must be an object, array, or YAML text")
    if yaml is None:
        raise ArtifactError("PyYAML is required to parse YAML source artifacts")
    try:
        return yaml.safe_load(value)
    except Exception as exc:
        raise ArtifactError(f"invalid YAML source: {type(exc).__name__}") from exc


def _secret_findings(value: Any, path: str = "content") -> list[str]:
    findings: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            key_text = str(key)
            if re.search(r"(password|passwd|secret|token|api[_-]?key|private[_-]?key)", key_text, re.I):
                if item not in (None, "", [], {}):
                    findings.append(f"{path}.{key_text}: secret-like field must be a reference, not a literal")
            findings.extend(_secret_findings(item, f"{path}.{key_text}"))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            findings.extend(_secret_findings(item, f"{path}[{index}]"))
    elif isinstance(value, str) and SECRET_RE.search(value):
        findings.append(f"{path}: possible embedded credential")
    return findings


def _result(artifact: dict[str, Any], status: str, mappings: list[dict[str, Any]],
            losses: list[str], warnings: list[str], required: list[str]) -> dict[str, Any]:
    return {
        "artifact_id": artifact["id"],
        "source_type": artifact["source_type"],
        "source_ref": artifact.get("source_ref"),
        "target": {"runtime": "incus", "kind": "instance_or_native_oci"},
        "status": status,
        "mappings": sorted(mappings, key=_canonical),
        "losses": sorted(set(losses)),
        "warnings": sorted(set(warnings)),
        "incus_capabilities_required": sorted(set(required)),
        "execution": "none",
        "source_mutation": "none",
    }


def _parse_dockerfile(text: str) -> list[tuple[str, str]]:
    logical: list[str] = []
    pending = ""
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if pending:
            pending += " " + line.lstrip()
        else:
            pending = line.strip()
        if pending.endswith("\\"):
            pending = pending[:-1].rstrip()
            continue
        logical.append(pending)
        pending = ""
    if pending:
        logical.append(pending)
    instructions = []
    for line in logical:
        match = re.match(r"^([A-Za-z]+)\s+(.*)$", line)
        if not match:
            raise ArtifactError("unrecognized Dockerfile instruction line")
        instructions.append((match.group(1).upper(), match.group(2).strip()))
    return instructions


def _plan_dockerfile(artifact: dict[str, Any]) -> dict[str, Any]:
    text = artifact.get("content", "")
    if not isinstance(text, str) or not text.strip():
        raise ArtifactError("Dockerfile content is required")
    instructions = _parse_dockerfile(text)
    unknown = sorted({name for name, _ in instructions if name not in DOCKER_INSTRUCTIONS})
    froms = [arg for name, arg in instructions if name == "FROM"]
    if not froms:
        raise ArtifactError("Dockerfile must contain FROM")
    if _secret_findings(text):
        return _result(artifact, "unsafe", [], ["embedded credentials must be replaced with secret references"], [], [])
    losses: list[str] = []
    warnings: list[str] = []
    required = ["oci-image-consumption"]
    mappings = [{"source": "Dockerfile", "target": "daemonless OCI build input",
                 "reason": "Dockerfile is a build recipe, not an OCI image"}]
    if unknown:
        losses.append("unknown Dockerfile instructions: " + ", ".join(unknown))
    if any(name == "ONBUILD" for name, _ in instructions):
        losses.append("ONBUILD trigger semantics require a dedicated builder compatibility check")
    if any(name == "ADD" for name, _ in instructions):
        warnings.append("ADD requires source-context and remote-URL semantics validation")
    if len(froms) > 1:
        warnings.append("multi-stage build detected; stage dependency graph must be retained by the OCI builder")
    if any("--mount=type=secret" in arg or "--mount=type=ssh" in arg
           for name, arg in instructions if name == "RUN"):
        losses.append("BuildKit secret/SSH mounts are not resolved by this offline planner")
    if any(name == "VOLUME" for name, _ in instructions):
        warnings.append("image-declared volumes need explicit Incus disk-device mapping")
        required.append("disk-devices")
    if any(name == "EXPOSE" for name, _ in instructions):
        required.append("proxy-devices")
    mappings.extend(
        {"source": name, "target": target}
        for name, target in (
            ("ENV", "instance.environment"),
            ("WORKDIR", "instance.config"),
            ("USER", "OCI image runtime user metadata"),
            ("ENTRYPOINT/CMD", "OCI image runtime command metadata"),
            ("EXPOSE", "Incus proxy-device plan"),
            ("HEALTHCHECK", "health-monitoring follow-up; no automatic parity claim"),
        )
        if any(n == name or (name == "ENTRYPOINT/CMD" and n in {"ENTRYPOINT", "CMD"})
               for n, _ in instructions)
    )
    status = "unsupported" if losses else ("converted_with_warnings" if warnings else "planned")
    return _result(artifact, status, mappings, losses, warnings, required)


def _plan_oci(artifact: dict[str, Any]) -> dict[str, Any]:
    ref = artifact.get("source_ref") or artifact.get("content")
    if not isinstance(ref, str) or not ref.strip():
        raise ArtifactError("OCI artifact requires source_ref")
    ref = ref.strip()
    if "://" in ref or "@" in ref.split("/", 1)[0] or SECRET_RE.search(ref):
        return _result(artifact, "unsafe", [], ["registry references must not contain credentials or URL userinfo"], [], [])
    immutable = "@sha256:" in ref
    warnings = [] if immutable else ["tag or implicit tag is mutable; pin an OCI digest before reproducible promotion"]
    status = "planned" if immutable else "converted_with_warnings"
    return _result(
        artifact, status, [
            {"source": "OCI image reference", "target": "Incus native OCI remote / application container"},
            {"source": "OCI manifest/index digest" if immutable else "OCI tag",
             "target": "Incus image source identity"},
        ], [], warnings, ["incus-oci-remote", "oci-application-container"]
    )


def _dependency_order(services: dict[str, Any]) -> tuple[list[str], bool]:
    graph = {name: set((svc or {}).get("depends_on", {}).keys()
                       if isinstance((svc or {}).get("depends_on"), dict)
                       else (svc or {}).get("depends_on", []) or [])
             for name, svc in services.items()}
    if any(dep not in graph for deps in graph.values() for dep in deps):
        return sorted(services), True
    result: list[str] = []
    pending = {name: set(deps) for name, deps in graph.items()}
    while pending:
        ready = sorted(name for name, deps in pending.items() if not deps)
        if not ready:
            return sorted(services), True
        for name in ready:
            result.append(name)
            pending.pop(name)
        for deps in pending.values():
            deps.difference_update(ready)
    return result, False


def _plan_compose(artifact: dict[str, Any]) -> dict[str, Any]:
    data = _load_structured(artifact.get("content"))
    if not isinstance(data, dict) or not isinstance(data.get("services"), dict) or not data["services"]:
        raise ArtifactError("Compose source must contain a non-empty services mapping")
    services = data["services"]
    order, dependency_error = _dependency_order(services)
    losses: list[str] = []
    warnings: list[str] = []
    mappings = [{"source": "Compose project", "target": "Incus project and ordered instance plan"}]
    required = ["incus-projects", "incus-instances"]
    if dependency_error:
        losses.append("service dependency graph contains unknown dependencies or a cycle")
    for name in sorted(services):
        service = services[name] or {}
        if not isinstance(service, dict):
            losses.append(f"service {name}: definition must be a mapping")
            continue
        unsafe = sorted(UNSAFE_COMPOSE_KEYS.intersection(service))
        if unsafe:
            losses.append(f"service {name}: unsafe or host-coupled fields require explicit redesign: {', '.join(unsafe)}")
        if "image" in service:
            mappings.append({"source": f"services.{name}.image", "target": f"Incus OCI instance {name}"})
            required.extend(["incus-oci-remote", "oci-application-container"])
        elif "build" in service:
            mappings.append({"source": f"services.{name}.build", "target": f"daemonless OCI build then Incus OCI instance {name}"})
            warnings.append(f"service {name}: build context requires separate OCI builder validation")
            required.append("oci-image-consumption")
        else:
            losses.append(f"service {name}: neither image nor build is defined")
        for field, target in (
            ("environment", "instance.environment"),
            ("ports", "Incus proxy devices"),
            ("volumes", "Incus disk devices"),
            ("restart", "Incus instance lifecycle policy"),
            ("depends_on", "dependency order"),
            ("networks", "Incus network attachments"),
            ("healthcheck", "health-monitoring plan"),
        ):
            if field in service:
                mappings.append({"source": f"services.{name}.{field}", "target": target})
        if "ports" in service:
            required.append("proxy-devices")
        if "volumes" in service:
            required.append("disk-devices")
        if "secrets" in service or "configs" in service:
            warnings.append(f"service {name}: Compose secrets/configs require external secret/config references and are not copied")
        if _secret_findings(service):
            losses.append(f"service {name}: literal secret-like values are forbidden")
    mappings.append({"source": "Compose service graph", "target": "Incus dependency order: " + " -> ".join(order)})
    status = "unsafe" if any("literal secret" in x for x in losses) else (
        "unsupported" if losses else ("converted_with_warnings" if warnings else "planned"))
    return _result(artifact, status, mappings, losses, warnings, required)


def _plan_lxd(artifact: dict[str, Any]) -> dict[str, Any]:
    data = _load_structured(artifact.get("content"))
    if not isinstance(data, dict):
        raise ArtifactError("LXD configuration must be a mapping")
    config = data.get("config", {}) or {}
    devices = data.get("devices", {}) or {}
    if not isinstance(config, dict) or not isinstance(devices, dict):
        raise ArtifactError("LXD config and devices must be mappings")
    losses: list[str] = []
    warnings: list[str] = []
    mappings: list[dict[str, Any]] = []
    required = ["incus-instance-api"]
    for key, value in sorted(config.items()):
        if key in LXD_CONFIG_ALLOWLIST or key.startswith("user.") or key.startswith("environment."):
            mappings.append({"source": f"config.{key}", "target": f"Incus config.{key}", "value": value})
        elif key.startswith("raw.") or key in {"security.privileged", "security.nesting"}:
            losses.append(f"config.{key}: high-risk or daemon-specific setting requires manual security review")
        else:
            losses.append(f"config.{key}: no verified Incus mapping in this engine version")
    for name, device in sorted(devices.items()):
        if not isinstance(device, dict):
            losses.append(f"device {name}: definition must be a mapping")
            continue
        kind = device.get("type")
        if kind == "disk" and device.get("path") == "/" and device.get("pool"):
            mappings.append({"source": f"devices.{name}", "target": "Incus root disk device"})
            required.append("storage-pools")
        elif kind == "nic" and (device.get("network") or device.get("nictype")):
            mappings.append({"source": f"devices.{name}", "target": "Incus NIC device"})
            required.append("incus-networks")
        else:
            losses.append(f"device {name}: device type or properties are not verified for conversion")
    if data.get("profiles"):
        mappings.append({"source": "profiles", "target": "Incus profile references"})
        warnings.append("profile inheritance and referenced profile existence require separate snapshot validation")
    if data.get("project"):
        mappings.append({"source": "project", "target": "Incus project reference"})
    status = "unsupported" if losses else ("converted_with_warnings" if warnings else "planned")
    return _result(artifact, status, mappings, losses, warnings, required)


def build_plan(document: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise ArtifactError("input schema_version must be 1")
    artifacts = document.get("artifacts")
    if not isinstance(artifacts, list):
        raise ArtifactError("artifacts must be an array")
    ids: set[str] = set()
    plans = []
    planners = {
        "dockerfile": _plan_dockerfile,
        "oci_image": _plan_oci,
        "compose": _plan_compose,
        "lxd_instance": _plan_lxd,
        "lxd_profile": _plan_lxd,
    }
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            raise ArtifactError("each artifact must be an object")
        artifact_id = artifact.get("id")
        kind = artifact.get("source_type")
        if not isinstance(artifact_id, str) or not artifact_id.strip() or artifact_id in ids:
            raise ArtifactError("artifact ids must be non-empty and unique")
        ids.add(artifact_id)
        if kind not in planners:
            raise ArtifactError(f"unsupported source_type: {kind}")
        plan = planners[kind](artifact)
        plan["source_ref"] = artifact.get("source_ref")
        plans.append(plan)
    plans.sort(key=lambda item: item["artifact_id"])
    return {
        "schema_version": 1,
        "engine": "incus-first-artifact-conversion",
        "target_runtime": "incus",
        "status": "planned" if all(p["status"] == "planned" for p in plans) else "review_required",
        "execution": "none",
        "source_mutation": "none",
        "plans": plans,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON input document")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()
    try:
        document = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = build_plan(document)
    except (OSError, json.JSONDecodeError, ArtifactError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("# Incus-First Artifact Conversion Plan\n")
        print(f"- Status: {report['status']}")
        print("- Target runtime: Incus")
        print("- Execution: none")
        for item in report["plans"]:
            print(f"\n## {item['artifact_id']} — {item['status']}")
            print(f"- Source type: {item['source_type']}")
            for loss in item["losses"]:
                print(f"- Loss/blocker: {loss}")
            for warning in item["warnings"]:
                print(f"- Warning: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
