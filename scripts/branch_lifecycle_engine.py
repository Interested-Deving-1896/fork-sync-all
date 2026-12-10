#!/usr/bin/env python3
"""Offline-first planner and lifecycle contract for dedicated FSA branches.

Branch provisioning is delegated to the existing Agnostic Dedicated Feature
Branch Engine (ADFB). This module does not call Git/provider APIs, authorize
writes, create refs, dispatch workflows, or mutate runtime state.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping

SCHEMA_VERSION = 1
SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
PROVIDER_RE = re.compile(r"^[a-z][a-z0-9-]*$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,239}$")
BAD_REF_CHARS = re.compile(r"[\x00-\x20\x7f~^:?*\\\[]")
REF_PREFIX = "refs/heads/"

BRANCH_KINDS = (
    "chore", "audit", "resolver", "verification",
    "live-deploy", "runtime-state", "integration", "recovery",
)
SUPPORTED_CAPABILITIES = tuple(f"branch.{kind}" for kind in BRANCH_KINDS) + ("branch.lifecycle",)

ROLE_POLICY: dict[str, dict[str, Any]] = {
    "chore": {"content_mode": "maintenance", "finding_required": False,
              "independent_verification": False, "production_authority": False},
    "audit": {"content_mode": "read-only-evidence", "finding_required": False,
              "independent_verification": False, "production_authority": False},
    "resolver": {"content_mode": "bounded-remediation-candidate", "finding_required": True,
                 "independent_verification": True, "production_authority": False},
    "verification": {"content_mode": "independent-verification-evidence", "finding_required": False,
                     "independent_verification": True, "production_authority": False},
    "live-deploy": {"content_mode": "deployment-candidate-only", "finding_required": False,
                    "independent_verification": True, "production_authority": False},
    "runtime-state": {"content_mode": "declarative-state-reference-only", "finding_required": False,
                      "independent_verification": True, "production_authority": False},
    "integration": {"content_mode": "reviewed-integration-candidate", "finding_required": False,
                    "independent_verification": True, "production_authority": False},
    "recovery": {"content_mode": "recovery-plan-candidate-only", "finding_required": False,
                 "independent_verification": True, "production_authority": False},
}

LIFECYCLE_STATES = {
    "requested", "planned", "blocked", "authorized", "created", "verified",
    "active", "completed", "failed", "recovery_required", "recovered",
    "expired", "archived",
}
TRANSITIONS = {
    "requested": {"planned", "blocked"},
    "planned": {"authorized", "blocked", "expired"},
    "blocked": {"planned", "expired"},
    "authorized": {"created", "failed", "expired"},
    "created": {"verified", "failed", "recovery_required"},
    "verified": {"active", "completed", "failed", "recovery_required", "expired"},
    "active": {"completed", "failed", "recovery_required", "expired"},
    "failed": {"recovery_required", "expired", "archived"},
    "recovery_required": {"recovered", "failed", "expired"},
    "recovered": {"verified", "completed", "archived"},
    "completed": {"archived"},
    "expired": {"archived"},
    "archived": set(),
}


class RequestError(ValueError):
    """The branch request is malformed, incomplete, or ambiguous."""


class TransitionError(ValueError):
    """A lifecycle transition is invalid or lacks required evidence."""


def _nonblank(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _valid_ref_name(value: str) -> bool:
    if not NAME_RE.fullmatch(value) or value in ("@", ""):
        return False
    if value.startswith("/") or value.endswith("/") or value.endswith("."):
        return False
    if "//" in value or ".." in value or "@{" in value or BAD_REF_CHARS.search(value):
        return False
    return all(part not in ("", ".", "..") and not part.startswith(".")
               and not part.endswith(".") and not part.endswith(".lock")
               for part in value.split("/"))


def _valid_base_ref(value: str) -> bool:
    return value.startswith(REF_PREFIX) and _valid_ref_name(value[len(REF_PREFIX):])


def _parse_expiry(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise RequestError("retention.expires_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise RequestError("retention.expires_at must include a timezone")
    return parsed


def _validate_input_branches(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list) or not value:
        raise RequestError("integration input_branches must be a non-empty array")
    result = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"ref", "sha"}:
            raise RequestError("each input branch must contain only ref and sha")
        if not _nonblank(item.get("ref")) or not _valid_base_ref(item["ref"]):
            raise RequestError("input branch ref must be a valid full refs/heads ref")
        if not isinstance(item.get("sha"), str) or not SHA_RE.fullmatch(item["sha"]):
            raise RequestError("input branch sha must be an exact 40- or 64-character commit ID")
        result.append({"ref": item["ref"], "sha": item["sha"]})
    if len({item["ref"] for item in result}) != len(result):
        raise RequestError("integration input branch refs must be unique")
    return result


def validate_request(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise RequestError("request must be a JSON object")
    allowed = {
        "schema_version", "operation_id", "repository", "owner", "branch_kind",
        "base_ref", "base_sha", "purpose", "retention", "branch_name",
        "source_revision", "evidence_refs", "finding_id", "candidate_revision",
        "runtime_state_ref", "input_branches", "incident_id", "recovery_plan_ref",
    }
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise RequestError("unsupported fields (secrets and raw runtime state are not accepted): " + ", ".join(unknown))
    if raw.get("schema_version") != SCHEMA_VERSION or isinstance(raw.get("schema_version"), bool):
        raise RequestError("schema_version must be integer 1")
    if not _nonblank(raw.get("operation_id")):
        raise RequestError("operation_id is required")

    repository = raw.get("repository")
    if not isinstance(repository, dict) or set(repository) != {"provider", "owner", "name"}:
        raise RequestError("repository must contain canonical provider, owner, and name")
    provider, repo_owner, repo_name = (repository.get("provider"), repository.get("owner"),
                                       repository.get("name"))
    if (not all(_nonblank(x) for x in (provider, repo_owner, repo_name))
            or not PROVIDER_RE.fullmatch(provider)):
        raise RequestError("repository identity is invalid")

    kind = raw.get("branch_kind")
    if kind not in BRANCH_KINDS:
        raise RequestError("branch_kind must be one of the eight dedicated branch roles")
    if not _nonblank(raw.get("owner")) or not _nonblank(raw.get("purpose")):
        raise RequestError("owner and purpose are required")
    base_ref, base_sha = raw.get("base_ref"), raw.get("base_sha")
    if not _nonblank(base_ref) or not _valid_base_ref(base_ref):
        raise RequestError("base_ref must be a valid full refs/heads branch ref")
    if not isinstance(base_sha, str) or not SHA_RE.fullmatch(base_sha):
        raise RequestError("base_sha must be an exact 40- or 64-character commit ID")

    retention = raw.get("retention")
    if not isinstance(retention, dict) or set(retention) != {"policy", "expires_at"}:
        raise RequestError("retention must contain policy and expires_at")
    if retention.get("policy") not in {"ephemeral", "standard", "long-lived"}:
        raise RequestError("retention.policy must be ephemeral, standard, or long-lived")
    expiry = _parse_expiry(retention.get("expires_at")) if _nonblank(retention.get("expires_at")) else None
    if expiry is None:
        raise RequestError("retention.expires_at is required")

    normalized: dict[str, Any] = {
        "schema_version": 1,
        "operation_id": raw["operation_id"].strip(),
        "repository": {"provider": provider, "owner": repo_owner.strip(), "name": repo_name.strip()},
        "owner": raw["owner"].strip(),
        "branch_kind": kind,
        "base_ref": base_ref,
        "base_sha": base_sha,
        "purpose": raw["purpose"].strip(),
        "retention": {"policy": retention["policy"], "expires_at": expiry.isoformat()},
    }

    optional_sha_fields = ("source_revision", "candidate_revision")
    for field in optional_sha_fields:
        value = raw.get(field)
        if value is not None:
            if not isinstance(value, str) or not SHA_RE.fullmatch(value):
                raise RequestError(f"{field} must be an exact 40- or 64-character commit ID")
            normalized[field] = value

    for field in ("branch_name", "finding_id", "runtime_state_ref", "incident_id", "recovery_plan_ref"):
        value = raw.get(field)
        if value is not None:
            if not _nonblank(value):
                raise RequestError(f"{field} must be a non-empty string")
            normalized[field] = value.strip()

    evidence = raw.get("evidence_refs", [])
    if not isinstance(evidence, list) or any(not _nonblank(x) for x in evidence):
        raise RequestError("evidence_refs must be an array of non-empty references")
    normalized["evidence_refs"] = sorted(set(x.strip() for x in evidence))

    if "input_branches" in raw:
        normalized["input_branches"] = _validate_input_branches(raw["input_branches"])

    if kind == "resolver" and "finding_id" not in normalized:
        raise RequestError("resolver branches require a finding_id")
    if kind in {"verification", "live-deploy"} and "candidate_revision" not in normalized:
        raise RequestError(f"{kind} branches require candidate_revision")
    if kind == "runtime-state" and "runtime_state_ref" not in normalized:
        raise RequestError("runtime-state branches require a declarative runtime_state_ref, not raw state")
    if kind == "integration" and "input_branches" not in normalized:
        raise RequestError("integration branches require exact input_branches")
    if kind == "recovery" and not {"incident_id", "recovery_plan_ref"}.issubset(normalized):
        raise RequestError("recovery branches require incident_id and recovery_plan_ref")

    supplied_name = normalized.get("branch_name")
    if supplied_name is not None and not _valid_ref_name(supplied_name):
        raise RequestError("branch_name must be a safe Git short ref name")
    return normalized


def branch_name_for(request: Mapping[str, Any]) -> str:
    if request.get("branch_name"):
        return str(request["branch_name"])
    repo = request["repository"]
    seed = json.dumps({
        "operation_id": request["operation_id"], "repository": repo,
        "branch_kind": request["branch_kind"], "base_sha": request["base_sha"],
        "purpose": request["purpose"],
    }, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
    slug = re.sub(r"[^a-z0-9]+", "-", request["purpose"].lower()).strip("-")[:32] or "work"
    return f"fsa/{request['branch_kind']}/{slug}-{digest}"


def build_plan(raw: Any, *, observed_base_sha: str | None,
               target_exists: bool = False) -> dict[str, Any]:
    request = validate_request(raw)
    kind = request["branch_kind"]
    policy = ROLE_POLICY[kind]
    reasons: list[str] = []
    if observed_base_sha != request["base_sha"]:
        reasons.append("base ref does not resolve to the exact requested commit ID")
    if target_exists:
        reasons.append("target branch already exists; collisions are never reused or reset")

    branch_ref = REF_PREFIX + branch_name_for(request)
    return {
        "schema_version": 1,
        "engine": "branch.lifecycle",
        "capabilities": [f"branch.{kind}", "branch.lifecycle"],
        "operation_id": request["operation_id"],
        "repository": request["repository"],
        "owner": request["owner"],
        "branch_kind": kind,
        "branch_ref": branch_ref,
        "base_ref": request["base_ref"],
        "base_sha": request["base_sha"],
        "source_revision": request.get("source_revision"),
        "retention": request["retention"],
        "role_policy": policy,
        "required_evidence_refs": request["evidence_refs"],
        "status": "planned" if not reasons else "blocked",
        "reasons": reasons,
        "lifecycle_state": "planned" if not reasons else "blocked",
        "execution": "not_authorized_plan_only",
        "provider_write_performed": False,
        "prohibited_actions": [
            "merge", "auto_merge", "force_push", "branch_delete",
            "workflow_dispatch", "settings_change", "credential_access",
            "deployment", "rollback_execution", "release", "publication",
            "mirror_propagation", "runtime_mutation",
        ],
        "authorization_authority": "FSA #1011",
        "branch_provisioner": "Agnostic Dedicated Feature Branch Engine (#1465 / PR #1480)",
        "registry_authority": "FSA #1168; registration deferred until canonical contract is established",
    }


def validate_transition(current: str, target: str, evidence: Mapping[str, Any] | None = None) -> dict[str, str]:
    evidence = evidence or {}
    if current not in LIFECYCLE_STATES or target not in LIFECYCLE_STATES:
        raise TransitionError("unknown lifecycle state")
    if target not in TRANSITIONS[current]:
        raise TransitionError(f"transition {current} -> {target} is not allowed")

    required: dict[str, tuple[str, ...]] = {
        "authorized": ("authorization_ref", "plan_digest"),
        "created": ("branch_ref", "created_sha", "provisioning_operation_id"),
        "verified": ("verifier_id", "observed_sha", "expected_sha"),
        "completed": ("completion_evidence_ref",),
        "recovery_required": ("incident_id", "recovery_plan_ref"),
        "recovered": ("recovery_evidence_ref",),
        "archived": ("archive_evidence_ref",),
    }
    missing = [key for key in required.get(target, ()) if not _nonblank(evidence.get(key))]
    if missing:
        raise TransitionError("transition requires evidence: " + ", ".join(missing))
    if target == "verified" and evidence.get("observed_sha") != evidence.get("expected_sha"):
        raise TransitionError("verification read-back SHA does not match the expected SHA")
    return {"from": current, "to": target, "validation": "accepted", "writer_invoked": "false"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, help="JSON dedicated-branch request")
    parser.add_argument("--observed-base-sha", help="Exact SHA from a trusted read-only snapshot")
    parser.add_argument("--target-exists", action="store_true")
    args = parser.parse_args()
    try:
        raw = json.loads(Path(args.request).read_text(encoding="utf-8"))
        result = build_plan(raw, observed_base_sha=args.observed_base_sha,
                            target_exists=args.target_exists)
    except (OSError, json.JSONDecodeError, RequestError) as exc:
        print(f"branch-lifecycle: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0 if result["status"] == "planned" else 1


if __name__ == "__main__":
    raise SystemExit(main())
