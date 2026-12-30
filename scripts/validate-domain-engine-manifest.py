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
ALIAS_STATUSES = {"proposed", "active", "deprecated"}
ALIAS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+-]{1,63}$")

def normalize_alias(value: str) -> str:
    """Normalize display aliases for case-insensitive, whitespace-stable lookup."""
    return " ".join(value.split()).casefold()

def _validate_aliases(value: Any, field: str, errors: list[str], *, present: bool = True) -> list[dict[str, Any]]:
    if not present:
        return []
    if not isinstance(value, list):
        errors.append(f"{field} must be an array")
        return []
    seen: set[str] = set()
    aliases: list[dict[str, Any]] = []
    for index, alias in enumerate(value):
        path = f"{field}[{index}]"
        if not isinstance(alias, dict):
            errors.append(f"{path} must be an object")
            continue
        if set(alias) - {"value", "status", "provenance", "replaced_by", "introduced_at", "deprecated_at"}:
            errors.append(f"{path} contains unknown properties")
        name = alias.get("value")
        if not isinstance(name, str) or not ALIAS_RE.fullmatch(name) or name != name.strip():
            errors.append(f"{path}.value must be a trimmed 2-64 character alias")
        else:
            key = normalize_alias(name)
            if key in seen:
                errors.append(f"{path}.value duplicates an alias after normalization")
            seen.add(key)
        if not _in(alias.get("status"), ALIAS_STATUSES):
            errors.append(f"{path}.status must be proposed, active, or deprecated")
        if not isinstance(alias.get("provenance"), str) or not alias.get("provenance", "").strip():
            errors.append(f"{path}.provenance must be a non-empty string")
        replacement = alias.get("replaced_by")
        if replacement is not None:
            if alias.get("status") != "deprecated":
                errors.append(f"{path}.replaced_by is only valid for deprecated aliases")
            if not isinstance(replacement, str) or not ID_RE.fullmatch(replacement):
                errors.append(f"{path}.replaced_by must be a stable canonical identifier")
        from datetime import date
        for date_field in ("introduced_at", "deprecated_at"):
            date_value = alias.get(date_field)
            if date_value is not None:
                if date_field == "deprecated_at" and alias.get("status") != "deprecated":
                    errors.append(f"{path}.deprecated_at is only valid for deprecated aliases")
                if not isinstance(date_value, str):
                    errors.append(f"{path}.{date_field} must be an ISO date")
                else:
                    try:
                        date.fromisoformat(date_value)
                    except ValueError:
                        errors.append(f"{path}.{date_field} must be an ISO date")
        aliases.append(alias)
    return aliases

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
        if "display_name" in entry and (
            not isinstance(entry["display_name"], str) or not entry["display_name"].strip()
        ):
            errors.append(f"{p}.display_name must be a non-empty string when present")
        _validate_aliases(entry.get("aliases"), f"{p}.aliases", errors, present="aliases" in entry)
        if kind == "engine":
            allowed = {"id", "kind", "owner", "lifecycle", "contract_version", "safety_class", "aliases", "display_name", "provides", "consumes", "implementation", "workflow_bindings", "dependencies", "supported_interfaces", "notes"}
            if set(entry) - allowed:
                errors.append(f"{p} contains unknown engine properties")
            if "notes" in entry and not isinstance(entry["notes"], str):
                errors.append(f"{p}.notes must be a string")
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
                if set(dependency) - {"id", "kind", "reason"}:
                    errors.append(f"{dp} contains unknown properties")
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
                elif set(impl) - {"entrypoint", "scope"}:
                    errors.append(f"{p}.implementation contains unknown properties")
                elif "entrypoint" in impl and (not isinstance(impl["entrypoint"], str) or not impl["entrypoint"].strip()):
                    errors.append(f"{p}.implementation.entrypoint must be a non-empty string")
                if isinstance(impl, dict) and "scope" in impl and not isinstance(impl["scope"], str):
                    errors.append(f"{p}.implementation.scope must be a string")
            bindings = entry.get("workflow_bindings")
            if "workflow_bindings" in entry and not isinstance(bindings, list):
                errors.append(f"{p}.workflow_bindings must be an array")
                bindings = []
            found_operational = False
            for j, b in enumerate(bindings if isinstance(bindings, list) else []):
                bp = f"{p}.workflow_bindings[{j}]"
                if not isinstance(b, dict):
                    errors.append(f"{bp} must be an object"); continue
                if set(b) - {"status", "workflow_file", "job_name", "repository", "workflow_identity", "provider", "invocation", "event_types", "verification", "verification_contract", "authorization", "permissions", "safety_mode", "invocation_contract", "aliases", "reason", "role"}:
                    errors.append(f"{bp} contains unknown properties")
                for optional_text in ("reason", "role", "workflow_file", "job_name", "repository", "workflow_identity", "invocation", "verification", "safety_mode", "invocation_contract"):
                    if optional_text in b and (not isinstance(b[optional_text], str) or not b[optional_text].strip()):
                        errors.append(f"{bp}.{optional_text} must be a non-empty string")
                if "provider" in b and not _in(b["provider"], {"github_actions", "gitlab_ci"}):
                    errors.append(f"{bp}.provider must be github_actions or gitlab_ci")
                if "invocation" in b and not _in(b["invocation"], {"workflow_dispatch", "pull_request", "push", "merge_request_event", "pipeline", "reusable_workflow", "internal_api"}):
                    errors.append(f"{bp}.invocation is unsupported")
                if "role" in b and not _in(b["role"], {"validation_only", "operational", "monitoring", "reporting", "dispatch"}):
                    errors.append(f"{bp}.role is unsupported")
                if "safety_mode" in b and not _in(b["safety_mode"], {"read_only", "plan_only", "authorized_operation"}):
                    errors.append(f"{bp}.safety_mode is unsupported")
                event_types = b.get("event_types")
                if "event_types" in b:
                    allowed_events = {"pull_request", "push", "workflow_dispatch", "workflow_run", "merge_request_event", "pipeline"}
                    if not isinstance(event_types, list) or not event_types or any(not _in(x, allowed_events) for x in event_types):
                        errors.append(f"{bp}.event_types must be a non-empty array of supported event types")
                    elif len(event_types) != len(set(event_types)):
                        errors.append(f"{bp}.event_types contains duplicates")
                _strings(b.get("permissions"), f"{bp}.permissions", errors, present="permissions" in b)
                authorization = b.get("authorization")
                if "authorization" in b:
                    if not isinstance(authorization, dict) or set(authorization) != {"authority", "required", "mode"}:
                        errors.append(f"{bp}.authorization must contain authority, required, and mode only")
                    elif authorization.get("authority") != "#1011" or authorization.get("required") is not True or not _in(authorization.get("mode"), {"read_only", "operation_bound"}):
                        errors.append(f"{bp}.authorization must require #1011 with a supported mode")
                    elif b.get("safety_mode") in {"read_only", "plan_only"} and authorization.get("mode") != "read_only":
                        errors.append(f"{bp}.authorization mode must be read_only for read_only/plan_only bindings")
                    elif b.get("safety_mode") == "authorized_operation" and authorization.get("mode") != "operation_bound":
                        errors.append(f"{bp}.authorization mode must be operation_bound for authorized_operation bindings")
                verification_contract = b.get("verification_contract")
                if "verification_contract" in b:
                    if not isinstance(verification_contract, dict) or set(verification_contract) != {"exact_head", "exact_base", "postcondition"}:
                        errors.append(f"{bp}.verification_contract must contain exact_head, exact_base, and postcondition only")
                    elif verification_contract.get("exact_head") is not True or verification_contract.get("exact_base") is not True or not isinstance(verification_contract.get("postcondition"), str) or not verification_contract.get("postcondition", "").strip():
                        errors.append(f"{bp}.verification_contract must require exact head/base and a postcondition")
                state = b.get("status")
                if "status" not in b or not _in(state, BINDING_STATES):
                    errors.append(f"{bp}.status is invalid")

                _validate_aliases(b.get("aliases"), f"{bp}.aliases", errors, present="aliases" in b)
                if state == "operational":
                    found_operational = True
                    if entry.get("lifecycle") != "operational":
                        errors.append(f"{bp}: operational binding requires engine lifecycle operational")
                    if b.get("role") == "validation_only":
                        errors.append(f"{bp}: validation_only binding cannot be operational")
                    for field in ("provider", "repository", "workflow_identity", "invocation", "event_types", "role", "authorization", "verification", "verification_contract", "safety_mode"):
                        if field not in b:
                            errors.append(f"{bp}: operational binding requires {field}")
                    if b.get("provider") == "github_actions" and not isinstance(b.get("workflow_file"), str):
                        errors.append(f"{bp}: GitHub Actions binding requires workflow_file")
                    if b.get("provider") == "gitlab_ci" and not isinstance(b.get("job_name"), str):
                        errors.append(f"{bp}: GitLab CI binding requires job_name")
            if entry.get("lifecycle") == "operational":
                if not isinstance(impl, dict) or not isinstance(impl.get("entrypoint"), str) or not impl.get("entrypoint", "").strip():
                    errors.append(f"{p}: operational engine requires implementation.entrypoint")
                if not isinstance(bindings, list) or not bindings:
                    errors.append(f"{p}: operational engine requires a real workflow binding")
                elif not found_operational:
                    errors.append(f"{p}: operational engine has no operational workflow binding")
        elif kind == "capability":
            allowed = {"id", "kind", "owner", "lifecycle", "contract_version", "safety_class", "aliases", "display_name", "contract", "implementation_engines", "consumer_engines", "notes"}
            if set(entry) - allowed:
                errors.append(f"{p} contains unknown capability properties")
            if "notes" in entry and not isinstance(entry["notes"], str):
                errors.append(f"{p}.notes must be a string")
            contract = entry.get("contract")
            if not isinstance(contract, dict): errors.append(f"{p}.contract is required")
            else:
                if set(contract) - {"inputs", "outputs", "errors", "side_effects"}:
                    errors.append(f"{p}.contract contains unknown properties")
                for field in ("inputs", "outputs", "errors"):
                    values = contract.get(field)
                    if not isinstance(values, list) or not values:
                        errors.append(f"{p}.contract.{field} must be a non-empty array")
                    elif any(not isinstance(value, str) or not value.strip() for value in values):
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
    # Canonical IDs and aliases share one case-insensitive namespace. Alias
    # collisions are rejected even when an alias is only proposed or deprecated.
    claimed_names: dict[str, str] = {}
    for entry_id in indexed:
        key = normalize_alias(entry_id)
        if key in claimed_names:
            errors.append(f"canonical identifier collides after normalization: {entry_id}")
        claimed_names[key] = f"canonical id {entry_id}"
    for entry_id, entry in indexed.items():
        alias_groups = [("aliases", entry.get("aliases", []))]
        bindings = entry.get("workflow_bindings", [])
        if isinstance(bindings, list):
            for index, binding in enumerate(bindings):
                if isinstance(binding, dict):
                    alias_groups.append((f"workflow_bindings[{index}].aliases", binding.get("aliases", [])))
        for field, values in alias_groups:
            if not isinstance(values, list):
                continue
            for index, alias in enumerate(values):
                if not isinstance(alias, dict) or not isinstance(alias.get("value"), str):
                    continue
                key = normalize_alias(alias["value"])
                previous = claimed_names.get(key)
                if previous:
                    errors.append(
                        f"alias collision for {alias['value']!r} on {entry_id}.{field}[{index}]; already claimed by {previous}"
                    )
                else:
                    claimed_names[key] = f"alias {alias['value']!r} on {entry_id}"
                replacement = alias.get("replaced_by")
                if isinstance(replacement, str) and replacement not in indexed:
                    errors.append(
                        f"{entry_id}.{field}[{index}].replaced_by references unknown canonical id: {replacement}"
                    )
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
