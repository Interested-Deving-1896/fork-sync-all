#!/usr/bin/env python3
"""Offline contract for resolving current FSA #1011 decision evidence.

The source and snapshot authenticator are injected. This module does not call
GitHub, interpret free-form prose as a grant, issue decisions, or authorize
mutations. It accepts only complete authenticated snapshots containing an
explicit owner-authored structured decision and signed receipt.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
from typing import Any, Mapping, Protocol

from scripts.fsa_trusted_verifier import SignedDecision


class DecisionEvidenceDenied(ValueError):
    """Current #1011 decision evidence is missing, stale, ambiguous, or invalid."""


class AuthorityEvidenceSource(Protocol):
    def read_snapshot(self) -> Mapping[str, Any]:
        """Return a complete normalized snapshot from the canonical #1011 source."""


class SnapshotAuthenticator(Protocol):
    def verify(self, snapshot: Mapping[str, Any]) -> bool:
        """Authenticate snapshot provenance and integrity using configured trust."""


def _parse_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise DecisionEvidenceDenied(f"{field} missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DecisionEvidenceDenied(f"{field} malformed") from exc
    if parsed.tzinfo is None:
        raise DecisionEvidenceDenied(f"{field} must include timezone")
    return parsed.astimezone(timezone.utc)


class FSA1011DecisionResolver:
    """Resolve one exact active decision from authenticated, complete evidence."""

    REPOSITORY = "Interested-Deving-1896/fork-sync-all"
    REPOSITORY_ID = 1168744302
    ISSUE_NUMBER = 1011
    OWNER_LOGIN = "Interested-Deving-1896"
    OWNER_ID = 202036334

    def __init__(
        self,
        *,
        source: AuthorityEvidenceSource,
        authenticator: SnapshotAuthenticator,
        max_snapshot_age: timedelta,
        clock: Any = None,
    ) -> None:
        if max_snapshot_age <= timedelta(0):
            raise ValueError("max_snapshot_age must be positive")
        self.source = source
        self.authenticator = authenticator
        self.max_snapshot_age = max_snapshot_age
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def resolve(self, decision_ref: str) -> SignedDecision:
        if not isinstance(decision_ref, str) or not decision_ref.strip():
            raise DecisionEvidenceDenied("decision reference missing")
        try:
            raw = self.source.read_snapshot()
        except Exception as exc:
            raise DecisionEvidenceDenied("authoritative #1011 evidence unavailable") from exc
        if not isinstance(raw, Mapping):
            raise DecisionEvidenceDenied("authority snapshot must be an object")
        try:
            authenticated = self.authenticator.verify(raw)
        except Exception as exc:
            raise DecisionEvidenceDenied("authority snapshot authentication unavailable") from exc
        if authenticated is not True:
            raise DecisionEvidenceDenied("authority snapshot provenance or integrity failed")

        if raw.get("schema_version") != "1.0.0":
            raise DecisionEvidenceDenied("unsupported authority snapshot schema")
        if set(raw) != {"schema_version", "repository", "issue", "snapshot", "active_decision_refs", "comments"}:
            raise DecisionEvidenceDenied("authority snapshot fields are incomplete or unknown")
        repository = raw.get("repository")
        issue = raw.get("issue")
        snapshot = raw.get("snapshot")
        comments = raw.get("comments")
        active_refs = raw.get("active_decision_refs")
        if (
            not isinstance(repository, Mapping)
            or set(repository) != {"full_name", "id"}
            or repository.get("full_name") != self.REPOSITORY
            or type(repository.get("id")) is not int
            or repository["id"] != self.REPOSITORY_ID
        ):
            raise DecisionEvidenceDenied("canonical authority repository mismatch")
        if (
            not isinstance(issue, Mapping)
            or set(issue) != {"number", "state", "updated_at"}
            or type(issue.get("number")) is not int
            or issue["number"] != self.ISSUE_NUMBER
        ):
            raise DecisionEvidenceDenied("authority issue identity mismatch")
        if issue.get("state") != "open":
            raise DecisionEvidenceDenied("authority issue is not open")
        if not isinstance(snapshot, Mapping) or set(snapshot) != {
            "observed_at", "latest_comment_id", "policy_revision", "complete", "pagination_complete"
        }:
            raise DecisionEvidenceDenied("authority snapshot metadata missing or malformed")
        if snapshot.get("complete") is not True or snapshot.get("pagination_complete") is not True:
            raise DecisionEvidenceDenied("authority evidence inventory is incomplete")
        policy_revision = snapshot.get("policy_revision")
        if not isinstance(policy_revision, str) or not policy_revision.strip():
            raise DecisionEvidenceDenied("current policy revision missing")
        latest_comment_id = snapshot.get("latest_comment_id")
        if type(latest_comment_id) is not int or latest_comment_id < 0:
            raise DecisionEvidenceDenied("latest comment identity is invalid")
        if not isinstance(active_refs, list) or any(not isinstance(ref, str) or not ref.strip() for ref in active_refs):
            raise DecisionEvidenceDenied("active decision reference inventory is invalid")
        if len(active_refs) != len(set(active_refs)):
            raise DecisionEvidenceDenied("duplicate active decision reference")

        now_value = self.clock()
        if not isinstance(now_value, datetime) or now_value.tzinfo is None:
            raise DecisionEvidenceDenied("resolver clock must be timezone-aware")
        now = now_value.astimezone(timezone.utc)
        observed_at = _parse_time(snapshot.get("observed_at"), "snapshot.observed_at")
        issue_updated_at = _parse_time(issue.get("updated_at"), "issue.updated_at")
        if observed_at > now or now - observed_at > self.max_snapshot_age:
            raise DecisionEvidenceDenied("authority snapshot is future-dated or stale")
        if issue_updated_at > observed_at:
            raise DecisionEvidenceDenied("snapshot predates the latest issue update")
        if not isinstance(comments, list):
            raise DecisionEvidenceDenied("comment inventory missing")

        comment_ids: set[int] = set()
        decision_refs: set[str] = set()
        matches: list[Mapping[str, Any]] = []
        for comment in comments:
            if not isinstance(comment, Mapping) or set(comment) != {
                "comment_id", "author_id", "author_login", "created_at", "comment_url",
                "body_sha256", "decision_ref", "policy_revision", "decision_status", "signed_receipt"
            }:
                raise DecisionEvidenceDenied("malformed issue comment evidence")
            comment_id = comment.get("comment_id")
            if type(comment_id) is not int or comment_id < 1 or comment_id in comment_ids:
                raise DecisionEvidenceDenied("duplicate or invalid comment identity")
            comment_ids.add(comment_id)
            created_at = _parse_time(comment.get("created_at"), "comment.created_at")
            if created_at > observed_at or comment_id > latest_comment_id:
                raise DecisionEvidenceDenied("comment falls outside authenticated snapshot")
            if comment.get("author_id") != self.OWNER_ID or comment.get("author_login") != self.OWNER_LOGIN:
                continue
            ref = comment.get("decision_ref")
            if not isinstance(ref, str) or not ref.strip():
                continue
            if ref in decision_refs:
                raise DecisionEvidenceDenied("ambiguous duplicate decision reference")
            decision_refs.add(ref)
            expected_url = (
                f"https://github.com/{self.REPOSITORY}/issues/{self.ISSUE_NUMBER}"
                f"#issuecomment-{comment_id}"
            )
            if comment.get("comment_url") != expected_url:
                raise DecisionEvidenceDenied("decision comment provenance URL mismatch")
            if not isinstance(comment.get("body_sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", comment["body_sha256"]):
                raise DecisionEvidenceDenied("decision comment body digest is invalid")
            if comment.get("policy_revision") != policy_revision:
                continue
            if ref == decision_ref:
                matches.append(comment)

        if decision_ref not in active_refs:
            raise DecisionEvidenceDenied("decision is not in the current active decision set")
        if len(matches) != 1:
            raise DecisionEvidenceDenied("decision reference is missing or ambiguous")
        comment = matches[0]
        if comment.get("decision_status") != "authorized":
            raise DecisionEvidenceDenied("current decision is not explicitly authorized")
        receipt = comment.get("signed_receipt")
        if not isinstance(receipt, Mapping) or set(receipt) != {"payload", "key_id", "algorithm", "signature"}:
            raise DecisionEvidenceDenied("signed decision receipt is incomplete")
        payload = receipt.get("payload")
        if not isinstance(payload, Mapping):
            raise DecisionEvidenceDenied("signed decision payload missing")
        if (
            payload.get("authority_issue") != self.ISSUE_NUMBER
            or payload.get("decision_ref") != decision_ref
            or payload.get("policy_revision") != policy_revision
            or payload.get("authorized") is not True
        ):
            raise DecisionEvidenceDenied("signed receipt does not match current #1011 evidence")
        key_id = receipt.get("key_id")
        algorithm = receipt.get("algorithm")
        signature = receipt.get("signature")
        if (
            not isinstance(key_id, str) or not key_id.strip()
            or not isinstance(algorithm, str)
            or algorithm not in {"Ed25519", "HMAC-SHA256"}
            or not isinstance(signature, str) or not signature
        ):
            raise DecisionEvidenceDenied("signed receipt envelope is malformed")
        return SignedDecision(payload, key_id, algorithm, signature)
