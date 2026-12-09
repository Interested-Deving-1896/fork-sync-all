#!/usr/bin/env python3
"""Offline trust-bundle lifecycle contracts for FSA #1011 receipt verification.

This module validates public-key metadata, monotonic bundle evolution,
revocation history, and cache freshness. It performs no network access,
signature verification, key custody, persistence, or authorization decision.
A structurally valid bundle is NOT an authenticated trust root.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from typing import Any, Mapping


class TrustBundleDenied(ValueError):
    """A trust bundle is malformed, stale, rolled back, or unsafe to use."""


def _time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise TrustBundleDenied(f"{field} missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TrustBundleDenied(f"{field} malformed") from exc
    if parsed.tzinfo is None:
        raise TrustBundleDenied(f"{field} must include timezone")
    return parsed.astimezone(timezone.utc)


def _nonempty(value: Any, field: str, limit: int = 512) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise TrustBundleDenied(f"{field} must be a bounded non-empty string")
    return value


def canonical_digest(value: Mapping[str, Any]) -> str:
    try:
        encoded = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise TrustBundleDenied("bundle is not canonical JSON") from exc
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class TrustKeyRecord:
    key_id: str
    algorithm: str
    public_key_hex: str
    not_before: datetime
    not_after: datetime
    state: str


@dataclass(frozen=True)
class RevocationRecord:
    key_id: str
    revoked_at: datetime
    reason: str
    sequence: int


@dataclass(frozen=True)
class TrustBundle:
    bundle_id: str
    issuer: str
    sequence: int
    generated_at: datetime
    valid_from: datetime
    valid_until: datetime
    keys: tuple[TrustKeyRecord, ...]
    revocations: tuple[RevocationRecord, ...]
    digest: str

    @classmethod
    def parse(cls, raw: Mapping[str, Any]) -> "TrustBundle":
        if not isinstance(raw, Mapping):
            raise TrustBundleDenied("bundle must be an object")
        required = {
            "schema_version", "bundle_id", "issuer", "sequence", "generated_at",
            "valid_from", "valid_until", "keys", "revocations",
        }
        if set(raw) != required:
            raise TrustBundleDenied("bundle fields are incomplete or unknown")
        if raw.get("schema_version") != "1.0.0":
            raise TrustBundleDenied("unsupported trust-bundle schema")
        sequence = raw.get("sequence")
        if type(sequence) is not int or sequence < 1:
            raise TrustBundleDenied("sequence must be a positive integer")
        generated = _time(raw.get("generated_at"), "generated_at")
        valid_from = _time(raw.get("valid_from"), "valid_from")
        valid_until = _time(raw.get("valid_until"), "valid_until")
        if valid_from >= valid_until or generated >= valid_until:
            raise TrustBundleDenied("bundle validity window is invalid")

        raw_keys = raw.get("keys")
        raw_revocations = raw.get("revocations")
        if not isinstance(raw_keys, list) or not isinstance(raw_revocations, list):
            raise TrustBundleDenied("keys and revocations must be arrays")

        keys: list[TrustKeyRecord] = []
        seen_keys: set[str] = set()
        key_fields = {"key_id", "algorithm", "public_key_hex", "not_before", "not_after", "state"}
        for item in raw_keys:
            if not isinstance(item, Mapping) or set(item) != key_fields:
                raise TrustBundleDenied("key record fields are incomplete or unknown")
            key_id = _nonempty(item.get("key_id"), "key_id", 128)
            if key_id in seen_keys:
                raise TrustBundleDenied("duplicate key_id")
            seen_keys.add(key_id)
            if item.get("algorithm") != "Ed25519":
                raise TrustBundleDenied("unsupported trust-key algorithm")
            public_key = item.get("public_key_hex")
            if not isinstance(public_key, str) or not re.fullmatch(r"[0-9a-f]{64}", public_key):
                raise TrustBundleDenied("Ed25519 public key must be 32-byte lowercase hex")
            not_before = _time(item.get("not_before"), "key.not_before")
            not_after = _time(item.get("not_after"), "key.not_after")
            if not_before >= not_after:
                raise TrustBundleDenied("key validity window is invalid")
            state = item.get("state")
            if not isinstance(state, str) or state not in {"active", "retired", "revoked"}:
                raise TrustBundleDenied("unknown key lifecycle state")
            keys.append(TrustKeyRecord(
                key_id, "Ed25519", public_key, not_before, not_after, state
            ))

        revocations: list[RevocationRecord] = []
        seen_revocations: set[str] = set()
        revocation_fields = {"key_id", "revoked_at", "reason", "sequence"}
        key_by_id = {key.key_id: key for key in keys}
        for item in raw_revocations:
            if not isinstance(item, Mapping) or set(item) != revocation_fields:
                raise TrustBundleDenied("revocation record fields are incomplete or unknown")
            key_id = _nonempty(item.get("key_id"), "revocation.key_id", 128)
            if key_id in seen_revocations:
                raise TrustBundleDenied("duplicate revocation record")
            seen_revocations.add(key_id)
            if key_id not in key_by_id or key_by_id[key_id].state != "revoked":
                raise TrustBundleDenied("revocation must refer to a revoked key")
            revoked_at = _time(item.get("revoked_at"), "revoked_at")
            if revoked_at > generated or revoked_at < key_by_id[key_id].not_before:
                raise TrustBundleDenied("revocation timestamp is outside the recorded key/bundle period")
            reason = _nonempty(item.get("reason"), "revocation.reason")
            revocation_sequence = item.get("sequence")
            if type(revocation_sequence) is not int or not 1 <= revocation_sequence <= sequence:
                raise TrustBundleDenied("revocation sequence is invalid")
            revocations.append(RevocationRecord(key_id, revoked_at, reason, revocation_sequence))

        for key in keys:
            if (key.state == "revoked") != (key.key_id in seen_revocations):
                raise TrustBundleDenied("revoked key and revocation history must agree")

        return cls(
            bundle_id=_nonempty(raw.get("bundle_id"), "bundle_id", 128),
            issuer=_nonempty(raw.get("issuer"), "issuer", 256),
            sequence=sequence,
            generated_at=generated,
            valid_from=valid_from,
            valid_until=valid_until,
            keys=tuple(keys),
            revocations=tuple(revocations),
            digest=canonical_digest(raw),
        )

    def is_fresh(self, now: datetime, max_age: timedelta) -> bool:
        if now.tzinfo is None or max_age <= timedelta(0):
            return False
        current = now.astimezone(timezone.utc)
        age = current - self.generated_at
        return (
            self.valid_from <= current < self.valid_until
            and timedelta(0) <= age <= max_age
        )

    def active_key(self, key_id: str, now: datetime, max_age: timedelta) -> TrustKeyRecord:
        if not self.is_fresh(now, max_age):
            raise TrustBundleDenied("trust bundle is stale or outside its validity window")
        matches = [key for key in self.keys if key.key_id == key_id]
        if len(matches) != 1:
            raise TrustBundleDenied("unknown trust key")
        key = matches[0]
        current = now.astimezone(timezone.utc)
        if key.state != "active" or not key.not_before <= current < key.not_after:
            raise TrustBundleDenied("trust key is not currently active")
        return key


def validate_transition(previous: TrustBundle, candidate: TrustBundle) -> None:
    """Enforce monotonic, append-only trust metadata and revocation history."""
    if previous.issuer != candidate.issuer:
        raise TrustBundleDenied("trust-bundle issuer changed")
    if candidate.sequence <= previous.sequence:
        raise TrustBundleDenied("trust-bundle rollback or sequence reuse")
    new_keys = {key.key_id: key for key in candidate.keys}
    old_keys = {key.key_id: key for key in previous.keys}
    if not old_keys.keys() <= new_keys.keys():
        raise TrustBundleDenied("existing trust-key history cannot be removed")
    for key_id, old in old_keys.items():
        new = new_keys[key_id]
        if (
            old.algorithm != new.algorithm
            or old.public_key_hex != new.public_key_hex
            or old.not_before != new.not_before
            or old.not_after != new.not_after
        ):
            raise TrustBundleDenied("key identity or validity metadata changed")
        allowed = {
            "active": {"active", "retired", "revoked"},
            "retired": {"retired", "revoked"},
            "revoked": {"revoked"},
        }
        if new.state not in allowed[old.state]:
            raise TrustBundleDenied("invalid key lifecycle transition")
    new_revocations = {record.key_id: record for record in candidate.revocations}
    for old in previous.revocations:
        new = new_revocations.get(old.key_id)
        if new != old:
            raise TrustBundleDenied("revocation history cannot be removed or rewritten")


class TrustBundleCache:
    """In-memory offline cache; no persistence or authenticated ingestion."""

    def __init__(self, *, max_age: timedelta) -> None:
        if max_age <= timedelta(0):
            raise ValueError("max_age must be positive")
        self.max_age = max_age
        self.current: TrustBundle | None = None

    def install(self, raw: Mapping[str, Any], now: datetime) -> str:
        candidate = TrustBundle.parse(raw)
        if not candidate.is_fresh(now, self.max_age):
            raise TrustBundleDenied("candidate trust bundle is stale or not yet valid")
        if self.current is not None:
            if candidate.digest == self.current.digest:
                return self.current.digest
            validate_transition(self.current, candidate)
        self.current = candidate
        return candidate.digest

    def active_key(self, key_id: str, now: datetime) -> TrustKeyRecord:
        if self.current is None:
            raise TrustBundleDenied("trust bundle unavailable")
        return self.current.active_key(key_id, now, self.max_age)
