#!/usr/bin/env python3
"""Offline provider identity, verification lifecycle, and mirror parity evaluator."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from typing import Any, Mapping
from urllib.parse import urlsplit, urlunsplit

PROVIDERS = {"github", "gitlab", "gitea", "forgejo", "codeberg"}
KINDS = {"user", "organization", "group", "subgroup", "workspace"}
SECRET = re.compile(r"(token|secret|password|authorization|private.?key|api.?key|cookie)", re.I)
OBJECT_ID = re.compile(r"^(?:[a-fA-F0-9]{40}|[a-fA-F0-9]{64})$")


class ContractError(ValueError):
    """Raised when untrusted provider evidence violates the offline contract."""


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{label} must be a non-empty string")
    return value.strip()


def _safe(value: Any, path: str = "$") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if SECRET.search(str(key)):
                raise ContractError(f"secret-like field forbidden at {path}.{key}")
            _safe(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _safe(child, f"{path}[{index}]")


def normalize_host(value: str) -> str:
    raw = _text(value, "host")
    try:
        parsed = urlsplit(raw if "://" in raw else "https://" + raw)
        port = parsed.port
        hostname = parsed.hostname
    except ValueError as exc:
        raise ContractError("host is malformed or contains an invalid port") from exc
    if (
        parsed.scheme.lower() != "https"
        or not hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
    ):
        raise ContractError("host must be an HTTPS origin without credentials, path, query, or fragment")
    try:
        host = hostname.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ContractError("host contains an invalid internationalized name") from exc
    port_suffix = f":{port}" if port and port != 443 else ""
    return f"https://{host}{port_suffix}"


def normalize_identity(record: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(record, Mapping):
        raise ContractError("identity record must be an object")
    _safe(record)
    provider = _text(record.get("provider"), "provider").lower()
    if provider not in PROVIDERS:
        raise ContractError("unsupported provider")
    host = normalize_host(_text(record.get("host"), "host"))
    namespace, repository = record.get("namespace"), record.get("repository")
    if not isinstance(namespace, Mapping) or not isinstance(repository, Mapping):
        raise ContractError("namespace and repository must be objects")
    kind = _text(namespace.get("kind"), "namespace.kind").lower()
    if kind not in KINDS:
        raise ContractError("unsupported namespace kind")
    namespace_id = _text(namespace.get("id"), "namespace.id")
    namespace_path = _text(namespace.get("path"), "namespace.path").strip("/")
    repository_id = _text(repository.get("id"), "repository.id")
    repository_path = _text(repository.get("path"), "repository.path").strip("/")
    canonical_url = _text(repository.get("canonical_url"), "repository.canonical_url")
    try:
        parsed = urlsplit(canonical_url)
        canonical_host = normalize_host(parsed.netloc)
    except (ContractError, ValueError) as exc:
        raise ContractError("canonical_url must be a well-formed URL on the declared HTTPS host") from exc
    if (
        parsed.scheme.lower() != "https"
        or canonical_host != host
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ContractError("canonical_url must be HTTPS on declared host without credentials/query/fragment")
    expected_path = "/" + "/".join((namespace_path, repository_path))
    normalized_path = parsed.path.rstrip("/")
    if normalized_path != expected_path:
        raise ContractError("canonical_url path must match namespace and repository paths")
    canonical = urlunsplit(("https", host.removeprefix("https://"), normalized_path, "", ""))
    identity_key = "|".join((provider, host, kind, namespace_id, repository_id))
    return {
        "provider": provider,
        "host": host,
        "namespace": {"kind": kind, "id": namespace_id, "path": namespace_path},
        "repository": {"id": repository_id, "path": repository_path, "canonical_url": canonical},
        "identity_key": identity_key,
    }


def detect_identity_ambiguity(records: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(records, list):
        raise ContractError("identity records must be an array")
    grouped: dict[str, set[str]] = {};
    for record in records:
        identity = normalize_identity(record)
        grouped.setdefault(identity["identity_key"], set()).add(identity["repository"]["canonical_url"])
    return [
        {"identity_key": key, "canonical_urls": sorted(urls), "status": "ambiguous"}
        for key, urls in sorted(grouped.items())
        if len(urls) > 1
    ]


def _time(value: Any):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except ValueError:
        return None


def evaluate_verification(
    request: Mapping[str, Any], *, now: datetime | None = None
) -> dict[str, Any]:
    if not isinstance(request, Mapping):
        raise ContractError("verification request must be an object")
    _safe(request)
    identity = normalize_identity(request.get("identity", {}))
    checks, required = request.get("checks", []), request.get("required_checks", [])
    if not isinstance(checks, list) or not isinstance(required, list) or not required:
        raise ContractError("checks and non-empty required_checks are required")
    if any(not isinstance(name, str) or not name.strip() for name in required) or len(set(required)) != len(required):
        raise ContractError("required_checks must contain unique non-empty strings")
    indexed = {}
    for item in checks:
        if not isinstance(item, Mapping) or not isinstance(item.get("name"), str) or item["name"] in indexed:
            raise ContractError("checks must have unique named objects")
        indexed[item["name"]] = item
    observation = request.get("observation", {})
    if not isinstance(observation, Mapping):
        raise ContractError("observation must be an object")
    observation_identity_valid = False
    try:
        observation_identity = normalize_identity(observation.get("identity", {}))
        observation_identity_valid = observation_identity == identity
    except (ContractError, AttributeError, TypeError):
        observation_identity_valid = False
    observed_evidence = observation.get("evidence_refs", [])
    observed_evidence_valid = (
        isinstance(observed_evidence, list)
        and all(isinstance(ref, str) and ref.strip() for ref in observed_evidence)
        and len(set(observed_evidence)) == len(observed_evidence)
    )
    freshness = request.get("freshness_seconds", 3600)
    if not isinstance(freshness, int) or isinstance(freshness, bool) or freshness <= 0:
        raise ContractError("freshness_seconds must be positive")
    now = datetime.now(timezone.utc) if now is None else now
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ContractError("now must be a timezone-aware datetime")
    now_utc = now.astimezone(timezone.utc)
    observed_at = _time(observation.get("observed_at"))
    failed = [name for name in required if name in indexed and indexed[name].get("result") == "fail"]
    malformed = [
        name for name in required
        if name in indexed
        and (
            not isinstance(indexed[name].get("result"), str)
            or indexed[name].get("result") not in {"pass", "fail"}
        )
    ]
    no_evidence = [
        name for name in required
        if name in indexed
        and (
            not isinstance(indexed[name].get("evidence_ref"), str)
            or not indexed[name]["evidence_ref"].strip()
            or not observed_evidence_valid
            or indexed[name]["evidence_ref"] not in observed_evidence
        )
    ]
    missing = [name for name in required if name not in indexed]
    permission = observation.get("permission_state", "unknown")
    identity_ambiguous = request.get("identity_ambiguous", False)
    if not isinstance(identity_ambiguous, bool):
        raise ContractError("identity_ambiguous must be a boolean when supplied")
    if (
        identity_ambiguous
        or request.get("mapping_match") is not True
        or not observation_identity_valid
    ):
        status, reason = "unknown", "provider identity, captured observation identity, or repository mapping is ambiguous/unconfirmed"
    elif not observed_evidence_valid:
        status, reason = "unknown", "captured observation evidence references are malformed"
    elif observed_at is None:
        status, reason = "unknown", "observation timestamp is missing or invalid"
    elif observed_at > now_utc:
        status, reason = "unknown", "observation timestamp is in the future"
    elif (now_utc - observed_at).total_seconds() > freshness:
        status, reason = "stale", "observation exceeded freshness window"
    elif observation.get("coverage_complete") is not True or observation.get("pagination_complete") is not True:
        status, reason = "partial", "namespace coverage or pagination is incomplete"
    elif permission != "granted":
        status, reason = "blocked", "effective provider permissions are not explicitly granted"
    elif malformed or no_evidence:
        status, reason = "unknown", "mandatory result or evidence reference is invalid"
    elif failed:
        status, reason = "failed", "one or more mandatory checks failed with attributable evidence"
    elif missing:
        status, reason = "verifying", "mandatory checks are outstanding"
    else:
        status, reason = "verified", "all mandatory checks have fresh, complete, attributable evidence"
    evidence_refs = sorted({
        item["evidence_ref"]
        for item in checks
        if isinstance(item, Mapping)
        and isinstance(item.get("evidence_ref"), str)
        and item["evidence_ref"].strip()
    })
    return {
        "schema_version": "1.0",
        "engine": "agnostic-provider-verification",
        "status": status,
        "reason": reason,
        "identity": identity,
        "scope": sorted(required),
        "evidence_refs": evidence_refs,
        "observed_at": observation.get("observed_at"),
        "freshness_seconds": freshness,
        "verifier_version": "1.0.0",
        "read_only": True,
    }


def compare_mirror_parity(
    source: Mapping[str, Any], target: Mapping[str, Any], edge_policy: Mapping[str, Any]
) -> dict[str, Any]:
    if not isinstance(source, Mapping) or not isinstance(target, Mapping) or not isinstance(edge_policy, Mapping):
        raise ContractError("source, target, and edge_policy must be objects")
    _safe(source)
    _safe(target)
    _safe(edge_policy)
    required = edge_policy.get("required_refs", [])
    if (
        not isinstance(required, list)
        or not required
        or any(not isinstance(ref, str) or not ref.strip() for ref in required)
        or len(set(required)) != len(required)
    ):
        raise ContractError("edge policy requires unique, non-empty required_refs")
    source_refs, target_refs = source.get("refs", {}), target.get("refs", {})
    if not isinstance(source_refs, Mapping) or not isinstance(target_refs, Mapping):
        raise ContractError("refs must be objects")
    for label, refs in (("source", source_refs), ("target", target_refs)):
        if any(not isinstance(ref, str) or not ref.strip() or not isinstance(oid, str) or not OBJECT_ID.fullmatch(oid)
               for ref, oid in refs.items()):
            raise ContractError(f"{label} refs must map non-empty ref names to full Git object IDs")
    source_complete = source.get("coverage_complete") is True and source.get("pagination_complete") is True
    target_complete = target.get("coverage_complete") is True and target.get("pagination_complete") is True
    # A ref comparison is not attributable unless both captured snapshots are
    # pinned to complete immutable Git object IDs.
    source_revision = source.get("revision")
    target_revision = target.get("revision")
    source_revision_valid = isinstance(source_revision, str) and OBJECT_ID.fullmatch(source_revision) is not None
    target_revision_valid = isinstance(target_revision, str) and OBJECT_ID.fullmatch(target_revision) is not None
    missing = [ref for ref in required if ref not in source_refs or ref not in target_refs]
    mismatches = [
        {"ref": ref, "source": source_refs[ref], "target": target_refs[ref]}
        for ref in required
        if ref in source_refs and ref in target_refs and source_refs[ref] != target_refs[ref]
    ]
    compare_tags = edge_policy.get("compare_tags", False)
    if not isinstance(compare_tags, bool):
        raise ContractError("compare_tags must be a boolean when supplied")
    if compare_tags:
        source_tags, target_tags = source.get("tags", {}), target.get("tags", {})
        if not isinstance(source_tags, Mapping) or not isinstance(target_tags, Mapping):
            raise ContractError("tags must be objects")
        for label, tags in (("source", source_tags), ("target", target_tags)):
            if any(not isinstance(name, str) or not name.strip() or not isinstance(oid, str) or not OBJECT_ID.fullmatch(oid)
                   for name, oid in tags.items()):
                raise ContractError(f"{label} tags must map non-empty names to full Git object IDs")
        for name in sorted(set(source_tags) | set(target_tags)):
            if name not in source_tags or name not in target_tags:
                missing.append("tag:" + name)
            elif source_tags[name] != target_tags[name]:
                mismatches.append({"ref": "tag:" + name, "source": source_tags[name], "target": target_tags[name]})
    status = "partial" if (
        not source_complete or not target_complete or missing
        or not source_revision_valid or not target_revision_valid
    ) else ("mismatch" if mismatches else "parity")
    result = {
        "schema_version": "1.0",
        "engine": "agnostic-mirror-parity",
        "status": status,
        "edge_id": _text(edge_policy.get("edge_id"), "edge_id"),
        "required_refs": sorted(required),
        "missing_refs": sorted(missing),
        "mismatches": mismatches,
        "source_revision": source_revision,
        "target_revision": target_revision,
        "coverage": {
            "source_complete": source_complete,
            "target_complete": target_complete,
            "source_revision_valid": source_revision_valid,
            "target_revision_valid": target_revision_valid,
        },
        "read_only": True,
        "remediation_authorized": False,
    }
    result["finding_digest"] = sha256(
        json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return result
