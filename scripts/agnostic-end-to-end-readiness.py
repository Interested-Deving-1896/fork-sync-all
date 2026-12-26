#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Deterministic, offline, read-only end-to-end readiness and blocker evaluator."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

SCHEMA_VERSION = "1.0.0"
ENGINE_LIFECYCLE = "pending"  # #1168 registration and #1175 binding are external authorities.
STAGES = (
    "specification",
    "implementation",
    "registration",
    "binding",
    "prerequisites",
    "authorization",
    "execution",
    "postconditions",
)
SECRET_KEY = re.compile(
    r"(?:^|[_-])(token|secret|password|private[_-]?key|cookie|authorization[_-]?header)(?:$|[_-])",
    re.I,
)
UNSAFE_SOURCE_REF = re.compile(r"(?i)(?:[?&](?:access_token|token|secret|password|api_key)=|://[^/@\s]+:[^/@\s]+@)")


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a timezone-aware RFC 3339 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a timezone-aware RFC 3339 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _reject_secret_fields(value: Any, path: str = "$") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if SECRET_KEY.search(str(key)):
                raise ValueError(f"secret-bearing field is prohibited at {path}.{key}")
            _reject_secret_fields(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_fields(child, f"{path}[{index}]")


def _finding_id(outcome_id: str, stage_id: str, code: str, refs: list[str]) -> str:
    seed = json.dumps(
        [outcome_id, stage_id, code, sorted(refs)],
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return "finding-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]


def _finding(
    outcome_id: str,
    stage: Mapping[str, Any],
    classification: str,
    code: str,
    message: str,
    refs: list[str],
) -> dict[str, Any]:
    return {
        "finding_id": _finding_id(outcome_id, str(stage["stage_id"]), code, refs),
        "stage_id": stage["stage_id"],
        "classification": classification,
        "code": code,
        "severity": "high" if classification == "blocking" else "medium",
        "message": message,
        "owner": stage.get("owner", "unassigned"),
        "authority": stage.get("authority", "unassigned"),
        "dependency": stage.get("dependency"),
        "evidence_refs": sorted(set(refs)),
        "resolution_criterion": stage.get(
            "resolution_criterion", "Provide fresh, verified evidence for this stage."
        ),
    }


def assess(document: Mapping[str, Any], as_of: datetime) -> dict[str, Any]:
    """Evaluate a captured evidence document; never accesses providers or authorizes actions."""
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("assessment time must be timezone-aware")
    _reject_secret_fields(document)
    if not isinstance(document, Mapping):
        raise ValueError("input document must be an object")
    if document.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"schema_version must equal {SCHEMA_VERSION}")
    outcome = document.get("outcome")
    if not isinstance(outcome, Mapping):
        raise ValueError("outcome object is required")
    for field in ("outcome_id", "title", "scope"):
        if not isinstance(outcome.get(field), str) or not outcome[field].strip():
            raise ValueError(f"outcome.{field} must be a non-empty string")
    outcome_id = outcome["outcome_id"]
    target_revision = outcome.get("revision")
    if target_revision is not None and (
        not isinstance(target_revision, str) or not target_revision.strip()
    ):
        raise ValueError("outcome.revision must be a non-empty string when supplied")

    stages = document.get("stages")
    evidence_items = document.get("evidence")
    if not isinstance(stages, list):
        raise ValueError("stages must be an array")
    if not isinstance(evidence_items, list):
        raise ValueError("evidence must be an array")

    stage_by_id: dict[str, Mapping[str, Any]] = {}
    for stage in stages:
        if not isinstance(stage, Mapping) or stage.get("stage_id") not in STAGES:
            raise ValueError("each stage must use a supported stage_id")
        stage_id = str(stage["stage_id"])
        if stage_id in stage_by_id:
            raise ValueError(f"duplicate stage_id: {stage_id}")
        if not isinstance(stage.get("required"), bool):
            raise ValueError(f"{stage_id}.required must be boolean")
        if not isinstance(stage.get("evidence_refs"), list):
            raise ValueError(f"{stage_id}.evidence_refs must be an array")
        stage_by_id[stage_id] = stage

    if not any(stage["required"] for stage in stage_by_id.values()):
        raise ValueError("at least one lifecycle stage must be required")

    missing_stages = [stage_id for stage_id in STAGES if stage_id not in stage_by_id]
    if missing_stages:
        raise ValueError("all lifecycle stages must be declared: " + ", ".join(missing_stages))

    evidence_by_id: dict[str, Mapping[str, Any]] = {}
    for item in evidence_items:
        if not isinstance(item, Mapping):
            raise ValueError("each evidence item must be an object")
        evidence_id = item.get("evidence_id")
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError("evidence_id must be a non-empty string")
        if evidence_id in evidence_by_id:
            raise ValueError(f"duplicate evidence_id: {evidence_id}")
        evidence_by_id[evidence_id] = item

    findings: list[dict[str, Any]] = []
    for stage_id in STAGES:
        stage = stage_by_id[stage_id]
        refs = stage["evidence_refs"]
        if any(not isinstance(ref, str) or not ref for ref in refs):
            raise ValueError(f"{stage_id}.evidence_refs must contain non-empty strings")
        resolved_refs = [ref for ref in refs if ref in evidence_by_id]
        if len(resolved_refs) != len(refs):
            missing = sorted(set(refs) - set(resolved_refs))
            findings.append(_finding(
                outcome_id, stage, "unknown", "EVIDENCE_REFERENCE_MISSING",
                "One or more referenced evidence records are unavailable: " + ", ".join(missing),
                refs,
            ))
            continue

        if not refs:
            accepted = stage.get("accepted_limitation")
            if not stage["required"] and isinstance(accepted, Mapping):
                accepted_ref = accepted.get("acceptance_evidence_ref")
                acceptance = evidence_by_id.get(accepted_ref) if isinstance(accepted_ref, str) else None
                accepted_by = accepted.get("accepted_by")
                rationale = accepted.get("rationale")
                if (
                    isinstance(accepted_by, str) and accepted_by.strip()
                    and isinstance(rationale, str) and rationale.strip()
                    and isinstance(acceptance, Mapping)
                    and acceptance.get("status") == "verified"
                    and acceptance.get("scope") == stage.get("expected_scope", outcome["scope"])
                    and isinstance(acceptance.get("source_ref"), str) and acceptance["source_ref"].strip()
                    and not UNSAFE_SOURCE_REF.search(acceptance["source_ref"])
                    and isinstance(acceptance.get("verifier"), str) and acceptance["verifier"].strip()
                ):
                    accepted_at = _timestamp(
                        acceptance.get("observed_at"),
                        f"{accepted_ref}.observed_at",
                    )
                    accepted_expiry = acceptance.get("expires_at")
                    if accepted_at <= as_of and (
                        accepted_expiry is None
                        or _timestamp(accepted_expiry, f"{accepted_ref}.expires_at") > as_of
                    ):
                        findings.append(_finding(
                            outcome_id, stage, "accepted-limitation", "OPTIONAL_STAGE_LIMITATION_ACCEPTED",
                            "Optional stage limitation is accepted by " + accepted_by + ": " + rationale,
                            [accepted_ref],
                        ))
                        continue
            classification = "blocking" if stage["required"] else "warning"
            code = "REQUIRED_EVIDENCE_MISSING" if stage["required"] else "OPTIONAL_EVIDENCE_MISSING"
            findings.append(_finding(
                outcome_id, stage, classification, code,
                "No stage evidence was supplied; an optional limitation is accepted only with separately verified acceptance evidence.",
                [],
            ))
            continue

        records = [evidence_by_id[ref] for ref in refs]
        statuses = [record.get("status") for record in records]
        if any(not isinstance(status, str) or status not in {"verified", "failed", "unverified", "skipped", "pending", "denied", "unavailable", "conflicting"} for status in statuses):
            raise ValueError(f"{stage_id} contains an unsupported evidence status")

        if "conflicting" in statuses or ("verified" in statuses and any(s in {"failed", "denied"} for s in statuses)):
            findings.append(_finding(
                outcome_id, stage, "unknown", "CONTRADICTORY_EVIDENCE",
                "Evidence for this stage is contradictory; a human or accepted verifier must reconcile it.",
                refs,
            ))
            continue

        problem: tuple[str, str, str] | None = None
        for record in records:
            status = record["status"]
            if status in {"failed", "denied"}:
                problem = ("blocking", "EVIDENCE_" + status.upper(),
                           "Evidence reports a failed outcome or explicit denial.")
                break
            if status == "skipped":
                problem = ("blocking", "CHECK_SKIPPED",
                           "A skipped or conditionally omitted check is not a pass.")
                break
            if status == "pending":
                problem = ("blocking", "EVIDENCE_PENDING",
                           "Required evidence is still pending; invocation is not completion.")
                break
            if status in {"unverified", "unavailable"}:
                problem = ("unknown", "EVIDENCE_" + status.upper(),
                           "Evidence is unverified or unavailable; readiness cannot be inferred.")
                break

            observed_at = _timestamp(record.get("observed_at"), f"{record.get('evidence_id')}.observed_at")
            if observed_at > as_of:
                problem = ("unknown", "EVIDENCE_FROM_FUTURE",
                           "Evidence timestamp is later than the declared assessment time.")
                break
            expires_at = record.get("expires_at")
            if expires_at is not None and _timestamp(expires_at, f"{record.get('evidence_id')}.expires_at") <= as_of:
                problem = ("blocking", "EVIDENCE_EXPIRED",
                           "Evidence has expired and must be refreshed.")
                break
            max_age = stage.get("max_age_seconds")
            if max_age is not None:
                if not isinstance(max_age, int) or max_age < 0:
                    raise ValueError(f"{stage_id}.max_age_seconds must be a non-negative integer")
                if (as_of - observed_at).total_seconds() > max_age:
                    problem = ("blocking", "EVIDENCE_STALE",
                               "Evidence exceeds the stage freshness limit.")
                    break
            if record.get("scope") != stage.get("expected_scope", outcome["scope"]):
                problem = ("blocking", "EVIDENCE_SCOPE_MISMATCH",
                           "Evidence scope does not match the declared outcome/stage scope.")
                break
            if stage.get("revision_required") is True:
                if not target_revision or record.get("revision") != target_revision:
                    problem = ("blocking", "EVIDENCE_REVISION_MISMATCH",
                               "Evidence is not bound to the exact requested revision.")
                    break
            if not isinstance(record.get("source_ref"), str) or not record["source_ref"].strip():
                problem = ("unknown", "EVIDENCE_SOURCE_REFERENCE_MISSING",
                           "Evidence has no traceable source reference.")
                break
            if UNSAFE_SOURCE_REF.search(record["source_ref"]):
                problem = ("unknown", "EVIDENCE_SOURCE_REFERENCE_UNSAFE",
                           "Evidence source reference appears to contain embedded credentials.")
                break
            if not isinstance(record.get("verifier"), str) or not record["verifier"].strip():
                problem = ("unknown", "EVIDENCE_VERIFIER_MISSING",
                           "Evidence has no named verifier.")
                break

        if problem:
            classification, code, message = problem
            findings.append(_finding(outcome_id, stage, classification, code, message, refs))
        else:
            findings.append(_finding(
                outcome_id, stage, "resolved", "STAGE_EVIDENCE_VERIFIED",
                "All referenced evidence is verified, fresh, correctly scoped, and revision-bound where required.",
                refs,
            ))

    for finding in findings:
        freshness_records = []
        for evidence_ref in finding["evidence_refs"]:
            record = evidence_by_id.get(evidence_ref)
            if not isinstance(record, Mapping):
                continue
            detail = {
                field: record[field]
                for field in ("evidence_id", "status", "observed_at", "scope")
                if field in record
            }
            for field in ("expires_at", "revision"):
                if field in record:
                    detail[field] = record[field]
            freshness_records.append(detail)
        finding["evidence_freshness"] = freshness_records

    findings.sort(key=lambda item: (STAGES.index(item["stage_id"]), item["finding_id"]))
    required_stages = [stage_id for stage_id in STAGES if stage_by_id[stage_id]["required"]]
    resolved_required = {
        item["stage_id"] for item in findings
        if item["classification"] == "resolved" and item["stage_id"] in required_stages
    }
    blocking = sum(1 for item in findings if item["classification"] == "blocking" and item["stage_id"] in required_stages)
    unknown = sum(1 for item in findings if item["classification"] == "unknown" and item["stage_id"] in required_stages)
    evidence_complete = len(resolved_required) == len(required_stages) and blocking == 0 and unknown == 0
    return {
        "schema_version": SCHEMA_VERSION,
        "engine": {
            "id": "agnostic-remaining-blockers-to-genuine-end-to-end-operation",
            "lifecycle": ENGINE_LIFECYCLE,
            "execution_mode": "offline-read-only",
            "authorization_authority": "#1011",
            "registration_authority": "#1168",
            "binding_authority": "#1175",
        },
        "outcome": dict(outcome),
        "assessment": {
            "assessed_at": as_of.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "outcome_status": "evidence-complete-untrusted" if evidence_complete else "blocked-or-unproven",
            "evidence_complete": evidence_complete,
            "end_to_end_ready": False,
            "required_stage_count": len(required_stages),
            "resolved_required_stage_count": len(resolved_required),
            "blocking_finding_count": blocking,
            "unknown_finding_count": unknown,
            "findings": findings,
            "next_steps": [
                {
                    "stage_id": item["stage_id"],
                    "owner": item["owner"],
                    "authority": item["authority"],
                    "action": item["resolution_criterion"],
                    "evidence_needed": item["evidence_refs"],
                }
                for item in findings
                if item["classification"] not in {"resolved", "accepted-limitation"}
                and item["stage_id"] in required_stages
            ],
            "limitations": [
                "This evaluator consumes captured evidence only; it does not collect provider state.",
                "It cannot authorize, dispatch, remediate, merge, publish, deploy, or mutate providers.",
                "The engine lifecycle remains pending until canonical #1168 registration and #1175 binding are verified.",
                "Evidence status and verifier identity are caller-supplied and are not authenticated by this offline evaluator.",
                "Evidence completeness is not genuine operational proof; trusted verifier policy and independent provider read-back remain required.",
                "Any later readiness claim must be bounded to the declared scope, revision, evidence set, and assessment time.",
            ],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="captured readiness input JSON")
    parser.add_argument("--output", type=Path, help="write deterministic assessment JSON to this path")
    parser.add_argument("--as-of", required=True, help="fixed timezone-aware RFC 3339 assessment time")
    args = parser.parse_args()
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
        assessed_at = _timestamp(args.as_of, "--as-of")
        report = assess(document, assessed_at)
        rendered = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"fsa-end-to-end-readiness: rejected: {exc}", file=sys.stderr)
        return 2
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if report["assessment"]["evidence_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
