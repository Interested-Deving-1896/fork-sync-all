#!/usr/bin/env python3
"""Validate the versioned FSA domain-engine/reusable-capability contract."""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path
from typing import Any

ID_RE = re.compile(r"^[a-z0-9]+(?:[.-][a-z0-9]+)*$")
LIFECYCLES = {"pending", "planned", "partial", "operational", "blocked", "deprecated"}
SAFETY_CLASSES = {"read_only", "planned_mutation", "mutation", "protected_mutation"}
BINDING_STATES = {"missing", "planned", "partial", "operational", "blocked"}

def _strings(value: Any, field: str, errors: list[str], *, present: bool = True) -> list[str]:
    if not present: return []
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        errors.append(f"{field} must be an array of non-empty strings")
        return []
    if len(value) != len(set(value)): errors.append(f"{field} contains duplicate values")
    return value

def _in(value: Any, allowed: set[str]) -> bool:
    return isinstance(value, str) and value in allowed

def validate_manifest(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict): return ["manifest must be a JSON object"]
    unknown_top_level = set(data) - {"schema_version", "entries"}
    if unknown_top_level:
        errors.append(f"manifest contains unknown properties: {', '.join(sorted(unknown_top_level))}")
    version = data.get("schema_version")
    if isinstance(version, bool) or not isinstance(version, (int, float)) or version != 1:
        errors.append("schema_version must be integer 1")
    entries = data.get("entries")
    if not isinstance(entries, list): return errors + ["entries must be an array"]
    indexed: dict[str, dict[str, Any]] = {}
    for i, entry in enumerate(entries):
        p = f"entries[{i}]"
        if not isinstance(entry, dict):
            errors.append(f"{p} must be an object"); continue
        eid, kind = entry.get("id"), entry.get("kind")
        if not isinstance(eid, str) or not ID_RE.fullmatch(eid):
            errors.append(f"{p}.id must be a stable lowercase dotted/dashed identifier")
        elif eid in indexed: errors.append(f"duplicate entry id: {eid}")
        else: indexed[eid] = entry
        if not _in(kind, {"engine", "capability"}): errors.append(f"{p}.kind must be engine or capability")
        if not isinstance(entry.get("owner"), str) or not entry.get("owner", "").strip():
            errors.append(f"{p}.owner is required")
        if not _in(entry.get("lifecycle"), LIFECYCLES): errors.append(f"{p}.lifecycle is invalid")
        if not _in(entry.get("safety_class"), SAFETY_CLASSES): errors.append(f"{p}.safety_class is invalid")
        if not isinstance(entry.get("contract_version"), str) or not entry.get("contract_version", "").strip():
            errors.append(f"{p}.contract_version is required")
        if kind == "engine":
            _strings(entry.get("provides"), f"{p}.provides", errors, present="provides" in entry)
            _strings(entry.get("consumes"), f"{p}.consumes", errors, present="consumes" in entry)
            _strings(entry.get("supported_interfaces"), f"{p}.supported_interfaces", errors, present="supported_interfaces" in entry)
            dependencies = entry.get("dependencies", [])
            if "dependencies" in entry and not isinstance(dependencies, list):
                errors.append(f"{p}.dependencies must be an array")
                dependencies = []
            seen_dependencies: set[tuple[str, str]] = set()
            for j, dependency in enumerate(dependencies if isinstance(dependencies, list) else []):
                dp = f"{p}.dependencies[{j}]"
                if not isinstance(dependency, dict):
                    errors.append(f"{dp} must be an object"); continue
                dep_id, dep_kind = dependency.get("id"), dependency.get("kind")
                if not isinstance(dep_id, str) or not ID_RE.fullmatch(dep_id):
                    errors.append(f"{dp}.id must be a stable lowercase dotted/dashed identifier")
                if not _in(dep_kind, {"engine", "capability"}):
                    errors.append(f"{dp}.kind must be engine or capability")
                if "reason" in dependency and (not isinstance(dependency["reason"], str) or not dependency["reason"].strip()):
                    errors.append(f"{dp}.reason must be a non-empty string when present")
                if isinstance(dep_id, str) and _in(dep_kind, {"engine", "capability"}):
                    key = (dep_kind, dep_id)
                    if key in seen_dependencies: errors.append(f"{dp} duplicates dependency {dep_kind}: {dep_id}")
                    seen_dependencies.add(key)
            impl = entry.get("implementation")
            if "implementation" in entry:
                if not isinstance(impl, dict):
                    errors.append(f"{p}.implementation must be an object")
                elif "entrypoint" in impl and (not isinstance(impl["entrypoint"], str) or not impl["entrypoint"].strip()):
                    errors.append(f"{p}.implementation.entrypoint must be a non-empty string")
            bindings = entry.get("workflow_bindings")
            if "workflow_bindings" in entry and not isinstance(bindings, list):
                errors.append(f"{p}.workflow_bindings must be an array")
                bindings = []
            found_operational = False
            for j, b in enumerate(bindings if isinstance(bindings, list) else []):
                bp = f"{p}.workflow_bindings[{j}]"
                if not isinstance(b, dict):
                    errors.append(f"{bp} must be an object"); continue
                state = b.get("status")
                if "status" not in b or not _in(state, BINDING_STATES):
                    errors.append(f"{bp}.status is invalid")
                for field in ("workflow_file", "invocation", "verification", "workflow_group"):
                    if field in b and (not isinstance(b[field], str) or not b[field].strip()):
                        errors.append(f"{bp}.{field} must be a non-empty string")
                if "repository" in b and (
                    not isinstance(b["repository"], str)
                    or not re.fullmatch(r"[^\s]+/[^\s]+", b["repository"])
                ):
                    errors.append(f"{bp}.repository must be a namespace/project path")
                invocation_types = {"workflow_dispatch", "workflow_call", "push", "pull_request",
                                    "pull_request_target", "schedule", "manual", "other"}
                roles = {"operator", "validation_only", "evidence_only", "orchestration", "maintenance"}
                management_actions = {"discover", "inspect", "validate", "dry_run", "execute",
                                      "monitor", "cancel", "retry", "resume", "verify", "report"}
                if "invocation_type" in b and (not isinstance(b["invocation_type"], str) or b["invocation_type"] not in invocation_types):
                    errors.append(f"{bp}.invocation_type is invalid")
                if "role" in b and (not isinstance(b["role"], str) or b["role"] not in roles):
                    errors.append(f"{bp}.role is invalid")
                if "full_pipeline" in b and not isinstance(b["full_pipeline"], bool):
                    errors.append(f"{bp}.full_pipeline must be a boolean")
                if "management" in b:
                    actions = b["management"]
                    if (not isinstance(actions, list) or not actions
                            or any(not isinstance(action, str) or action not in management_actions for action in actions)):
                        errors.append(f"{bp}.management must be a non-empty list of supported actions")
                    elif len(actions) != len(set(actions)):
                        errors.append(f"{bp}.management contains duplicate actions")
                if state == "operational":
                    found_operational = True
                    if entry.get("lifecycle") == "operational":
                        for field in ("repository", "workflow_file", "invocation_type", "role",
                                      "invocation", "verification"):
                            if not isinstance(b.get(field), str) or not b.get(field, "").strip():
                                errors.append(f"{bp}: operational binding requires {field}")
                        if not isinstance(b.get("management"), list) or not b.get("management"):
                            errors.append(f"{bp}: operational binding requires management actions")
            if entry.get("lifecycle") == "operational":
                if not isinstance(impl, dict) or not isinstance(impl.get("entrypoint"), str) or not impl.get("entrypoint", "").strip():
                    errors.append(f"{p}: operational engine requires implementation.entrypoint")
                if not isinstance(bindings, list) or not bindings:
                    errors.append(f"{p}: operational engine requires a real workflow binding")
                elif not found_operational:
                    errors.append(f"{p}: operational engine has no operational workflow binding")
        elif kind == "capability":
            contract = entry.get("contract")
            if not isinstance(contract, dict): errors.append(f"{p}.contract is required")
            else:
                for field in ("inputs", "outputs", "errors"):
                    values = contract.get(field)
                    if not isinstance(values, list) or not values:
                        errors.append(f"{p}.contract.{field} must be a non-empty array")
                    elif any(not isinstance(value, str) or not value for value in values):
                        errors.append(f"{p}.contract.{field} must contain only non-empty strings")
                if not _in(contract.get("side_effects"), {"none", "read_only", "declared"}):
                    errors.append(f"{p}.contract.side_effects must be none, read_only, or declared")
            _strings(entry.get("implementation_engines"), f"{p}.implementation_engines", errors, present="implementation_engines" in entry)
            _strings(entry.get("consumer_engines"), f"{p}.consumer_engines", errors, present="consumer_engines" in entry)
    engine_ids = {k for k,v in indexed.items() if v.get("kind") == "engine"}
    capability_ids = {k for k,v in indexed.items() if v.get("kind") == "capability"}
    for eid, entry in indexed.items():
        if entry.get("kind") == "engine":
            for j, dependency in enumerate(entry.get("dependencies", []) if isinstance(entry.get("dependencies", []), list) else []):
                if not isinstance(dependency, dict): continue
                dep_id, dep_kind = dependency.get("id"), dependency.get("kind")
                allowed_ids = engine_ids if dep_kind == "engine" else capability_ids if dep_kind == "capability" else set()
                if isinstance(dep_id, str) and dep_id not in allowed_ids:
                    errors.append(f"entry {eid}.dependencies[{j}] references unknown {dep_kind or 'typed'} dependency: {dep_id}")
                if dep_kind == "engine" and dep_id == eid:
                    errors.append(f"entry {eid}.dependencies[{j}] cannot depend on itself")
            for field in ("provides", "consumes"):
                refs = entry.get(field, [])
                if isinstance(refs, list):
                    for ref in refs:
                        if isinstance(ref, str) and ref not in capability_ids:
                            errors.append(f"entry {eid}.{field} references unknown capability: {ref}")
        elif entry.get("kind") == "capability":
            for field in ("implementation_engines", "consumer_engines"):
                refs = entry.get(field, [])
                if isinstance(refs, list):
                    for ref in refs:
                        if isinstance(ref, str) and ref not in engine_ids:
                            errors.append(f"entry {eid}.{field} references unknown engine: {ref}")
    return errors

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try: data = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"domain-engine-manifest: cannot read {args.manifest}: {exc}", file=sys.stderr); return 2
    errors = validate_manifest(data)
    if errors:
        for error in errors: print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("domain-engine-manifest: valid")
    return 0

if __name__ == "__main__": raise SystemExit(main())
