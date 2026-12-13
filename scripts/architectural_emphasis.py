#!/usr/bin/env python3
"""Offline evidence-backed architectural-point validation and reporting."""
from __future__ import annotations
import hashlib, json
from collections import defaultdict
from collections.abc import Mapping
from typing import Any

SCHEMA_VERSION="1.0.0"
CATEGORIES={"invariant","boundary","dependency","decision","compatibility_constraint","security_property","lifecycle_contract","risk","trade_off","assumption","unresolved_question","migration_constraint"}
KINDS={"authoritative","proposal","inference","recommendation"}
EVIDENCE_KINDS={"verified_source","supplied_source","inferred","unverified"}

class ArchitecturalPointError(ValueError):
    """Raised when a point cannot be safely interpreted as a sourced record."""

def _required(value: Any, field: str) -> str:
    if not isinstance(value,str) or not value.strip() or value!=value.strip():
        raise ArchitecturalPointError(f"{field} must be a non-empty trimmed string")
    return value

def _digest(value: Any) -> str:
    raw=json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def assess_points(snapshot: Mapping[str,Any]) -> dict[str,Any]:
    if not isinstance(snapshot,Mapping): raise ArchitecturalPointError("snapshot must be an object")
    scope=_required(snapshot.get("scope"),"scope")
    assessed_at=_required(snapshot.get("assessed_at"),"assessed_at")
    points=snapshot.get("points")
    if not isinstance(points,list): raise ArchitecturalPointError("points must be a list")
    output=[]; by_subject=defaultdict(list)
    for index,point in enumerate(points):
        if not isinstance(point,Mapping): raise ArchitecturalPointError(f"points[{index}] must be an object")
        point_id=_required(point.get("point_id"),f"points[{index}].point_id")
        category=_required(point.get("category"),f"points[{index}].category")
        kind=_required(point.get("kind"),f"points[{index}].kind")
        statement=_required(point.get("statement"),f"points[{index}].statement")
        subject=_required(point.get("subject"),f"points[{index}].subject")
        if category not in CATEGORIES: raise ArchitecturalPointError(f"unsupported category: {category}")
        if kind not in KINDS: raise ArchitecturalPointError(f"unsupported kind: {kind}")
        evidence=point.get("evidence")
        if not isinstance(evidence,list): raise ArchitecturalPointError(f"points[{index}].evidence must be a list")
        valid=[]; limitations=[]
        for item in evidence:
            if not isinstance(item,Mapping): raise ArchitecturalPointError("each evidence item must be an object")
            ref=_required(item.get("ref"),"evidence.ref")
            revision=_required(item.get("revision"),"evidence.revision")
            evidence_kind=_required(item.get("kind"),"evidence.kind")
            if evidence_kind not in EVIDENCE_KINDS: raise ArchitecturalPointError(f"unsupported evidence kind: {evidence_kind}")
            if evidence_kind in {"verified_source","supplied_source"}:
                valid.append({"ref":ref,"revision":revision,"kind":evidence_kind})
            else:
                limitations.append(f"evidence {ref} is {evidence_kind}, not authoritative source evidence")
        if not valid: limitations.append("no verified or explicitly supplied source evidence")
        status=("source_supported" if valid and kind=="authoritative" else
                "proposal" if kind=="proposal" else
                "inferred" if kind=="inference" else "recommendation")
        if not valid and kind=="authoritative": status="evidence_incomplete"
        rationale=point.get("rationale")
        if not isinstance(rationale,str) or not rationale.strip():
            limitations.append("rationale is absent; significance is not inferred")
        record={"point_id":point_id,"category":category,"kind":kind,"subject":subject,"statement":statement,
            "status":status,"rationale":rationale if isinstance(rationale,str) and rationale.strip() else None,
            "impact":point.get("impact"),"owner":point.get("owner"),"evidence":valid,"limitations":limitations}
        output.append(record); by_subject[(subject,category)].append(record)
    conflicts=[]
    for (subject,category),items in by_subject.items():
        statements={x["statement"] for x in items if x["status"]=="source_supported"}
        if len(statements)>1:
            ids=sorted(x["point_id"] for x in items if x["status"]=="source_supported")
            conflicts.append({"subject":subject,"category":category,"point_ids":ids,"state":"conflicting_source_supported_claims"})
    canonical={"scope":scope,"assessed_at":assessed_at,"points":output,"conflicts":conflicts}
    return {"schema_version":SCHEMA_VERSION,"scope":scope,"assessed_at":assessed_at,
        "points":output,"conflicts":conflicts,"point_count":len(output),
        "source_supported_count":sum(x["status"]=="source_supported" for x in output),
        "evidence_incomplete_count":sum(x["status"]=="evidence_incomplete" for x in output),
        "report_digest":_digest(canonical),"mode":"offline_read_only",
        "decision_authority":False,"requirements_mutated":False,"provider_write_performed":False}
