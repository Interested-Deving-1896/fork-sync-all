#!/usr/bin/env python3
"""Validate and assess explicit GitHub Organization ↔ GitLab top-level Group mappings.

Offline only: this module consumes caller-supplied snapshots and never contacts a
provider, creates/adopts resources, changes namespaces, or synchronizes access.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ID_RE = re.compile(r"^[a-z0-9]+(?:[.-][a-z0-9]+)*$")
DIRECTIONS = {"github_to_gitlab", "gitlab_to_github"}


class ContractError(ValueError):
    """Invalid or ambiguous mapping contract."""


def _positive_id(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def validate_document(document: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(document, dict):
        return ["document must be a JSON object"]
    if set(document) != {"schema_version", "mapping_revision", "mappings", "observations"}:
        errors.append("document must contain exactly schema_version, mapping_revision, mappings, observations")
    if type(document.get("schema_version")) is not int or document.get("schema_version") != 1:
        errors.append("schema_version must be integer 1")
    if not isinstance(document.get("mapping_revision"), str) or not document.get("mapping_revision", "").strip():
        errors.append("mapping_revision must be a non-empty string")
    mappings = document.get("mappings")
    if not isinstance(mappings, list):
        errors.append("mappings must be an array")
        mappings = []
    seen_ids: set[str] = set()
    seen_orgs: set[tuple[str, int]] = set()
    seen_groups: set[tuple[str, int]] = set()
    seen_operations: set[str] = set()
    for index, item in enumerate(mappings):
        p = f"mappings[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{p} must be an object")
            continue
        mid = item.get("mapping_id")
        if not isinstance(mid, str) or not ID_RE.fullmatch(mid):
            errors.append(f"{p}.mapping_id must be a stable lowercase identifier")
        elif mid in seen_ids:
            errors.append(f"duplicate mapping_id: {mid}")
        else:
            seen_ids.add(mid)
        if not isinstance(item.get("status"), str) or item.get("status") not in {"proposed", "active", "retired"}:
            errors.append(f"{p}.status is invalid")
        if not isinstance(item.get("authority"), str) or item.get("authority") not in {"github", "gitlab", "joint"}:
            errors.append(f"{p}.authority is invalid")
        org = item.get("github_org")
        if not isinstance(org, dict):
            errors.append(f"{p}.github_org must be an object")
        else:
            for field in ("instance", "login", "node_id"):
                if not isinstance(org.get(field), str) or not org.get(field, "").strip():
                    errors.append(f"{p}.github_org.{field} is required")
            if not _positive_id(org.get("id")):
                errors.append(f"{p}.github_org.id must be a positive integer")
            if isinstance(org.get("instance"), str) and _positive_id(org.get("id")):
                key = (org["instance"], org["id"])
                if key in seen_orgs:
                    errors.append(f"GitHub organization identity is mapped more than once: {key}")
                seen_orgs.add(key)
        group = item.get("gitlab_group")
        if not isinstance(group, dict):
            errors.append(f"{p}.gitlab_group must be an object")
        else:
            for field in ("instance", "full_path"):
                if not isinstance(group.get(field), str) or not group.get(field, "").strip():
                    errors.append(f"{p}.gitlab_group.{field} is required")
            if not _positive_id(group.get("id")):
                errors.append(f"{p}.gitlab_group.id must be a positive integer")
            if group.get("parent_id", object()) is not None:
                errors.append(f"{p}.gitlab_group.parent_id must be null: only top-level groups map to organizations")
            if isinstance(group.get("instance"), str) and _positive_id(group.get("id")):
                key = (group["instance"], group["id"])
                if key in seen_groups:
                    errors.append(f"GitLab group identity is mapped more than once: {key}")
                seen_groups.add(key)
        provenance = item.get("provenance")
        if not isinstance(provenance, dict):
            errors.append(f"{p}.provenance must be an object")
        else:
            for field in ("source", "reference", "recorded_at"):
                if not isinstance(provenance.get(field), str) or not provenance.get(field, "").strip():
                    errors.append(f"{p}.provenance.{field} is required")
            if provenance.get("recorded_at") and _parse_timestamp(provenance["recorded_at"]) is None:
                errors.append(f"{p}.provenance.recorded_at must be timezone-aware ISO-8601")
        loop = item.get("loop_prevention", {})
        if not isinstance(loop, dict):
            errors.append(f"{p}.loop_prevention must be an object")
        else:
            operation = loop.get("origin_operation_id")
            if operation is not None:
                if not isinstance(operation, str) or not operation.strip():
                    errors.append(f"{p}.loop_prevention.origin_operation_id must be non-empty")
                elif operation in seen_operations:
                    errors.append(f"duplicate origin_operation_id: {operation}")
                else:
                    seen_operations.add(operation)
            revision = loop.get("last_reconciled_revision")
            if revision is not None and (not isinstance(revision, str) or not revision.strip()):
                errors.append(f"{p}.loop_prevention.last_reconciled_revision must be non-empty")
    observations = document.get("observations")
    if not isinstance(observations, dict):
        errors.append("observations must be an object")
        return errors
    if _parse_timestamp(observations.get("observed_at")) is None:
        errors.append("observations.observed_at must be timezone-aware ISO-8601")
    policy = observations.get("freshness_policy")
    if not isinstance(policy, dict):
        errors.append("observations.freshness_policy must be an object")
    else:
        if _parse_timestamp(policy.get("evaluation_time")) is None:
            errors.append("observations.freshness_policy.evaluation_time must be timezone-aware ISO-8601")
        if type(policy.get("max_age_seconds")) is not int or policy.get("max_age_seconds", -1) < 0:
            errors.append("observations.freshness_policy.max_age_seconds must be a non-negative integer")
    reasons = observations.get("incomplete_reasons")
    if not isinstance(reasons, list) or any(not isinstance(x, str) or not x.strip() for x in reasons):
        errors.append("observations.incomplete_reasons must be an array of non-empty strings")
    for provider, collection, identity in (
        ("github", "organizations", "id"), ("gitlab", "groups", "id")
    ):
        data = observations.get(provider)
        if not isinstance(data, dict):
            errors.append(f"observations.{provider} must be an object")
            continue
        if not isinstance(data.get("instance"), str) or not data.get("instance", "").strip():
            errors.append(f"observations.{provider}.instance is required")
        if type(data.get("complete")) is not bool:
            errors.append(f"observations.{provider}.complete must be boolean")
        resources = data.get(collection)
        if not isinstance(resources, list):
            errors.append(f"observations.{provider}.{collection} must be an array")
            continue
        seen: set[tuple[str, int]] = set()
        for j, resource in enumerate(resources):
            rp = f"observations.{provider}.{collection}[{j}]"
            if not isinstance(resource, dict) or not _positive_id(resource.get(identity)):
                errors.append(f"{rp}.id must be a positive integer")
                continue
            key = (data.get("instance"), resource[identity])
            if key in seen:
                errors.append(f"duplicate observed {provider} identity: {key}")
            seen.add(key)
            if provider == "github":
                if not isinstance(resource.get("login"), str) or not resource.get("login", "").strip():
                    errors.append(f"{rp}.login is required")
                if not isinstance(resource.get("node_id"), str) or not resource.get("node_id", "").strip():
                    errors.append(f"{rp}.node_id is required")
                if type(resource.get("archived")) is not bool:
                    errors.append(f"{rp}.archived must be boolean")
                if type(resource.get("accessible")) is not bool:
                    errors.append(f"{rp}.accessible must be boolean")
            else:
                if not isinstance(resource.get("full_path"), str) or not resource.get("full_path", "").strip():
                    errors.append(f"{rp}.full_path is required")
                if resource.get("parent_id") is not None and not _positive_id(resource.get("parent_id")):
                    errors.append(f"{rp}.parent_id must be null or a positive integer")
                for field in ("archived", "marked_for_deletion", "accessible"):
                    if type(resource.get(field)) is not bool:
                        errors.append(f"{rp}.{field} must be boolean")
    return sorted(set(errors))


def assess(document: dict[str, Any], direction: str) -> dict[str, Any]:
    if direction not in DIRECTIONS:
        raise ContractError(f"direction must be one of: {', '.join(sorted(DIRECTIONS))}")
    errors = validate_document(document)
    if errors:
        raise ContractError("; ".join(errors))
    obs = document["observations"]
    gh, gl = obs["github"], obs["gitlab"]
    incomplete = sorted(set(obs["incomplete_reasons"]))
    observed_at = _parse_timestamp(obs["observed_at"])
    policy = obs["freshness_policy"]
    evaluation_time = _parse_timestamp(policy["evaluation_time"])
    age_seconds = (evaluation_time - observed_at).total_seconds()
    if age_seconds < 0:
        incomplete.append("observation timestamp is later than evaluation time")
    elif age_seconds > policy["max_age_seconds"]:
        incomplete.append("provider observations exceed the configured maximum age")
    if not gh["complete"]:
        incomplete.append("GitHub organization pagination/access is incomplete")
    if not gl["complete"]:
        incomplete.append("GitLab group pagination/access is incomplete")
    incomplete = sorted(set(incomplete))
    orgs = {(gh["instance"], x["id"]): x for x in gh["organizations"]}
    groups = {(gl["instance"], x["id"]): x for x in gl["groups"]}
    results: list[dict[str, Any]] = []
    for mapping in sorted(document["mappings"], key=lambda x: x["mapping_id"]):
        org_key = (mapping["github_org"]["instance"], mapping["github_org"]["id"])
        group_key = (mapping["gitlab_group"]["instance"], mapping["gitlab_group"]["id"])
        org = orgs.get(org_key)
        group = groups.get(group_key)
        reasons: list[str] = []
        if incomplete:
            status = "incomplete"
            reasons.extend(incomplete)
        elif mapping["status"] == "retired":
            status = "retired"
            reasons.append("mapping is explicitly retired")
        elif org is None:
            status = "organization_not_observed"
            reasons.append("mapped GitHub organization identity was not present in the complete observation")
        elif group is None:
            status = "group_not_observed"
            reasons.append("mapped GitLab group identity was not present in the complete observation")
        elif not org["accessible"] or not group["accessible"]:
            status = "resource_inaccessible"
            reasons.append("one or both mapped resources were inaccessible during observation")
        elif org["node_id"] != mapping["github_org"]["node_id"]:
            status = "identity_mismatch"
            reasons.append("GitHub GraphQL node ID does not match the pinned mapping identity")
        elif org["archived"] or group["archived"] or group["marked_for_deletion"]:
            status = "resource_unavailable"
            reasons.append("organization/group is archived or deletion-pending")
        elif group["parent_id"] is not None:
            status = "wrong_resource_type"
            reasons.append("mapped GitLab resource is a subgroup, not a top-level group")
        else:
            drift: list[str] = []
            if org["login"] != mapping["github_org"]["login"]:
                drift.append("github_org.login")
            if group["full_path"] != mapping["gitlab_group"]["full_path"]:
                drift.append("gitlab_group.full_path")
            if drift:
                status = "metadata_drift"
                reasons.append("mutable metadata changed; immutable IDs still match: " + ", ".join(drift))
            else:
                # Caller-supplied offline snapshots cannot authenticate provider state.
                status = "matched_unverified"
        source = "github_org" if direction == "github_to_gitlab" else "gitlab_group"
        target = "gitlab_group" if direction == "github_to_gitlab" else "github_org"
        results.append({
            "mapping_id": mapping["mapping_id"],
            "mapping_lifecycle_status": mapping["status"],
            "direction": direction,
            "source_identity": mapping[source],
            "target_identity": mapping[target],
            "status": status,
            "reasons": reasons,
            "action": "none",
            "execution": "not_authorized_offline_assessment",
        })
    return {
        "schema_version": 1,
        "engine": "agnostic-git-organizations-groups",
        "direction": direction,
        "mapping_revision": document["mapping_revision"],
        "observed_at": obs["observed_at"],
        "freshness": {
            "evaluation_time": policy["evaluation_time"],
            "max_age_seconds": policy["max_age_seconds"],
            "age_seconds": age_seconds,
        },
        "status": "incomplete" if incomplete else (
            "blocked" if any(x["status"] not in {"matched_unverified", "metadata_drift", "retired"} for x in results)
            else "review_required" if any(x["status"] == "metadata_drift" for x in results)
            else "unverified"
        ),
        "read_only": True,
        "provider_requests": 0,
        "provider_mutations": 0,
        "member_or_permission_sync": False,
        "workflow_dispatch": False,
        "mirror_propagation": False,
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="offline mapping/observation JSON")
    parser.add_argument("--direction", choices=sorted(DIRECTIONS), required=True)
    args = parser.parse_args()
    try:
        document = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = assess(document, args.direction)
    except (OSError, json.JSONDecodeError, ContractError) as exc:
        print(f"org-group-mapping: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
