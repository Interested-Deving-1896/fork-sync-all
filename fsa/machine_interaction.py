"""Offline-first contracts for the provider-neutral Machine Interaction Engine.

This module contains deterministic domain logic only. It has no network, shell,
filesystem, provider, credential, or remote-machine adapter.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Any, Callable, Mapping, Protocol, Sequence


SUBENGINES = (
    "machine.audit",
    "machine.read",
    "machine.resolve",
    "machine.write",
    "machine.verified",
)
SUPPORTING_CAPABILITIES = (
    "machine.discovery-inventory",
    "machine.identity-classification",
    "machine.capability-detection",
    "machine.diagnostics",
    "machine.session-connectivity",
    "machine.recovery-planning",
    "machine.attestation-consumer",
)
EVIDENCE_STATES = frozenset({
    "observed", "inferred", "inaccessible", "unsupported", "stale", "unverified"
})
PLAN_STATES = frozenset({"audit", "read", "diagnose", "write", "verify"})


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _nonempty(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")


def _timestamp(value: str, name: str) -> datetime:
    _nonempty(value, name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{name} must include a timezone")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class MachineIdentity:
    provider: str
    machine_id: str
    machine_type: str
    tenant_id: str = ""

    def __post_init__(self) -> None:
        _nonempty(self.provider, "provider")
        _nonempty(self.machine_id, "machine_id")
        _nonempty(self.machine_type, "machine_type")

    @property
    def fingerprint(self) -> str:
        return digest({
            "provider": self.provider,
            "machine_id": self.machine_id,
            "machine_type": self.machine_type,
            "tenant_id": self.tenant_id,
        })


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    state: str
    observed_at: str
    source_ref: str
    subject_fingerprint: str
    facts: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("evidence_id", "source_ref", "subject_fingerprint"):
            _nonempty(getattr(self, name), name)
        if self.state not in EVIDENCE_STATES:
            raise ValueError(f"unsupported evidence state: {self.state}")
        _timestamp(self.observed_at, "observed_at")
        if not isinstance(self.facts, Mapping):
            raise ValueError("facts must be a mapping")

    def as_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "state": self.state,
            "observed_at": self.observed_at,
            "source_ref": self.source_ref,
            "subject_fingerprint": self.subject_fingerprint,
            "facts": dict(self.facts),
        }


@dataclass(frozen=True)
class CapabilityDeclaration:
    capability_id: str
    state: str
    evidence_ref: str = ""

    def __post_init__(self) -> None:
        _nonempty(self.capability_id, "capability_id")
        if self.state not in {"supported", "unsupported", "unknown"}:
            raise ValueError("capability state must be supported, unsupported, or unknown")
        if self.state != "unknown" and not self.evidence_ref.strip():
            raise ValueError("supported/unsupported capabilities require evidence_ref")


@dataclass(frozen=True)
class MachineSnapshot:
    identity: MachineIdentity
    observed_at: str
    source_revision: str
    capabilities: tuple[CapabilityDeclaration, ...] = ()
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self) -> None:
        _timestamp(self.observed_at, "observed_at")
        _nonempty(self.source_revision, "source_revision")
        ids = [item.capability_id for item in self.capabilities]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate capability declarations")
        evidence_ids = [item.evidence_id for item in self.evidence]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("duplicate evidence IDs")
        for item in self.evidence:
            if item.subject_fingerprint != self.identity.fingerprint:
                raise ValueError("evidence subject does not match machine identity")


@dataclass(frozen=True)
class AuditReport:
    machine_fingerprint: str
    source_revision: str
    observed_at: str
    evidence_counts: Mapping[str, int]
    supported_capabilities: tuple[str, ...]
    unsupported_capabilities: tuple[str, ...]
    unknown_capabilities: tuple[str, ...]
    coverage_complete: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "machine_fingerprint": self.machine_fingerprint,
            "source_revision": self.source_revision,
            "observed_at": self.observed_at,
            "evidence_counts": dict(sorted(self.evidence_counts.items())),
            "supported_capabilities": list(self.supported_capabilities),
            "unsupported_capabilities": list(self.unsupported_capabilities),
            "unknown_capabilities": list(self.unknown_capabilities),
            "coverage_complete": self.coverage_complete,
        }


def audit_snapshot(snapshot: MachineSnapshot) -> AuditReport:
    counts = {state: 0 for state in sorted(EVIDENCE_STATES)}
    for item in snapshot.evidence:
        counts[item.state] += 1
    supported = tuple(sorted(x.capability_id for x in snapshot.capabilities if x.state == "supported"))
    unsupported = tuple(sorted(x.capability_id for x in snapshot.capabilities if x.state == "unsupported"))
    unknown = tuple(sorted(x.capability_id for x in snapshot.capabilities if x.state == "unknown"))
    complete = bool(snapshot.evidence) and not any(
        counts[state] for state in ("inferred", "inaccessible", "stale", "unverified")
    ) and not unknown
    return AuditReport(
        machine_fingerprint=snapshot.identity.fingerprint,
        source_revision=snapshot.source_revision,
        observed_at=snapshot.observed_at,
        evidence_counts=counts,
        supported_capabilities=supported,
        unsupported_capabilities=unsupported,
        unknown_capabilities=unknown,
        coverage_complete=complete,
    )


@dataclass(frozen=True)
class MachineReadResult:
    machine_fingerprint: str
    source_revision: str
    evidence: tuple[Evidence, ...]

    def __post_init__(self) -> None:
        _nonempty(self.machine_fingerprint, "machine_fingerprint")
        _nonempty(self.source_revision, "source_revision")
        if any(item.subject_fingerprint != self.machine_fingerprint for item in self.evidence):
            raise ValueError("read evidence subject mismatch")


@dataclass(frozen=True)
class DiagnosticFinding:
    finding_id: str
    category: str
    severity: str
    confidence: str
    root_cause_status: str
    summary: str
    evidence_refs: tuple[str, ...]

    def __post_init__(self) -> None:
        for name in ("finding_id", "category", "summary"):
            _nonempty(getattr(self, name), name)
        if self.severity not in {"info", "low", "medium", "high", "critical", "unknown"}:
            raise ValueError("invalid diagnostic severity")
        if self.confidence not in {"low", "medium", "high", "unknown"}:
            raise ValueError("invalid diagnostic confidence")
        if self.root_cause_status not in {"confirmed", "hypothesis", "unknown"}:
            raise ValueError("invalid root-cause status")
        if not self.evidence_refs:
            raise ValueError("diagnostic findings require evidence references")


@dataclass(frozen=True)
class ResolutionPlan:
    plan_id: str
    finding_ids: tuple[str, ...]
    proposed_actions: tuple[str, ...]
    delegated_owner: str
    execution: str
    authorization: str

    def __post_init__(self) -> None:
        _nonempty(self.plan_id, "plan_id")
        _nonempty(self.delegated_owner, "delegated_owner")
        if not self.finding_ids or not self.proposed_actions:
            raise ValueError("resolution plan requires findings and proposed actions")
        if self.execution != "none" or self.authorization != "not_evaluated":
            raise ValueError("resolution planning cannot execute or authorize")


def build_resolution_plan(findings: Sequence[DiagnosticFinding], proposed_actions: Sequence[str], *, delegated_owner: str) -> ResolutionPlan:
    """Create a deterministic proposal; it does not repair, authorize or execute."""
    if not findings:
        raise ValueError("at least one diagnostic finding is required")
    actions = tuple(proposed_actions)
    if not actions or any(not isinstance(item, str) or not item.strip() for item in actions):
        raise ValueError("proposed_actions must contain non-empty strings")
    _nonempty(delegated_owner, "delegated_owner")
    finding_ids = tuple(sorted({item.finding_id for item in findings}))
    payload = {"finding_ids": finding_ids, "proposed_actions": actions, "delegated_owner": delegated_owner}
    return ResolutionPlan(digest(payload), finding_ids, actions, delegated_owner, "none", "not_evaluated")

class MachineReader(Protocol):
    """Read-only adapter surface. It intentionally has no mutation method."""
    def read(self, identity: MachineIdentity, selectors: Sequence[str]) -> MachineReadResult: ...


class MachineWriter(Protocol):
    """Mutation adapter contract. Production adapters are not supplied here."""
    def apply(self, plan: "OperationPlan") -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class OperationPlan:
    operation_id: str
    machine_fingerprint: str
    source_revision: str
    operation: str
    mutation_class: str
    inputs_digest: str
    preconditions_digest: str
    plan_digest: str

    @classmethod
    def build(
        cls,
        *,
        operation_id: str,
        identity: MachineIdentity,
        source_revision: str,
        operation: str,
        mutation_class: str,
        inputs: Mapping[str, Any],
        preconditions: Mapping[str, Any],
    ) -> "OperationPlan":
        for name, value in (
            ("operation_id", operation_id), ("source_revision", source_revision),
            ("operation", operation), ("mutation_class", mutation_class),
        ):
            _nonempty(value, name)
        if not isinstance(inputs, Mapping) or not isinstance(preconditions, Mapping):
            raise ValueError("inputs and preconditions must be mappings")
        inputs_hash = digest(dict(inputs))
        preconditions_hash = digest(dict(preconditions))
        payload = {
            "operation_id": operation_id,
            "machine_fingerprint": identity.fingerprint,
            "source_revision": source_revision,
            "operation": operation,
            "mutation_class": mutation_class,
            "inputs_digest": inputs_hash,
            "preconditions_digest": preconditions_hash,
        }
        return cls(**payload, plan_digest=digest(payload))


@dataclass(frozen=True)
class AuthorizationReceipt:
    """Opaque reference to a #1011 decision; never a locally-issued grant."""
    gate_id: str
    decision_ref: str
    operation_id: str
    plan_digest: str
    machine_fingerprint: str
    mutation_class: str
    expires_at: str

    def __post_init__(self) -> None:
        if self.gate_id != "#1011":
            raise ValueError("authorization receipt must identify #1011")
        for name in ("decision_ref", "operation_id", "plan_digest",
                     "machine_fingerprint", "mutation_class"):
            _nonempty(getattr(self, name), name)
        _timestamp(self.expires_at, "expires_at")


def execute_authorized(
    plan: OperationPlan,
    receipt: AuthorizationReceipt,
    *,
    now: str,
    verify_with_global_gate: Callable[[AuthorizationReceipt, OperationPlan], bool],
    writer: MachineWriter,
) -> Mapping[str, Any]:
    """Call a supplied writer only after exact binding and gate verification.

    This is an adapter contract, not a production writer. No live writer is
    included in this module. Replay/idempotency persistence belongs to #1240.
    """
    if plan.mutation_class == "read":
        raise ValueError("read operations must not enter the writer boundary")
    if receipt.operation_id != plan.operation_id:
        raise ValueError("authorization operation identity mismatch")
    if receipt.plan_digest != plan.plan_digest:
        raise ValueError("authorization plan digest mismatch")
    if receipt.machine_fingerprint != plan.machine_fingerprint:
        raise ValueError("authorization machine target mismatch")
    if receipt.mutation_class != plan.mutation_class:
        raise ValueError("authorization mutation class mismatch")
    if _timestamp(receipt.expires_at, "expires_at") <= _timestamp(now, "now"):
        raise ValueError("authorization receipt expired")
    if not callable(verify_with_global_gate) or not verify_with_global_gate(receipt, plan):
        raise PermissionError("Global Authorization Gate #1011 did not verify the decision")
    return writer.apply(plan)


@dataclass(frozen=True)
class VerificationResult:
    status: str
    machine_fingerprint: str
    source_revision: str
    matched: tuple[str, ...]
    mismatched: tuple[str, ...]
    unavailable: tuple[str, ...]
    evidence_refs: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "machine_fingerprint": self.machine_fingerprint,
            "source_revision": self.source_revision,
            "matched": list(self.matched),
            "mismatched": list(self.mismatched),
            "unavailable": list(self.unavailable),
            "evidence_refs": list(self.evidence_refs),
        }


def verify_readback(
    *,
    identity: MachineIdentity,
    source_revision: str,
    expected: Mapping[str, Any],
    readback: MachineReadResult,
) -> VerificationResult:
    """Verify postconditions from independent read-back evidence, not writer output."""
    if readback.machine_fingerprint != identity.fingerprint:
        raise ValueError("read-back target does not match requested machine")
    if readback.source_revision != source_revision:
        raise ValueError("read-back source revision mismatch")
    facts: dict[str, Any] = {}
    conflicting: set[str] = set()
    unavailable: list[str] = []
    refs: list[str] = []
    for item in readback.evidence:
        refs.append(item.evidence_id)
        if item.state != "observed":
            unavailable.append(item.evidence_id)
            continue
        for key, value in item.facts.items():
            if key in facts and facts[key] != value:
                conflicting.add(key)
            else:
                facts[key] = value
    matched = tuple(sorted(key for key, value in expected.items() if key in facts and facts[key] == value and key not in conflicting))
    mismatched = tuple(sorted(key for key, value in expected.items() if (key in facts and facts[key] != value) or key in conflicting))
    missing = tuple(sorted(key for key in expected if key not in facts))
    unavailable.extend(missing)
    if mismatched:
        status = "failed"
    elif unavailable:
        status = "inconclusive"
    else:
        status = "verified"
    return VerificationResult(
        status=status,
        machine_fingerprint=identity.fingerprint,
        source_revision=source_revision,
        matched=matched,
        mismatched=mismatched,
        unavailable=tuple(sorted(unavailable)),
        evidence_refs=tuple(sorted(set(refs))),
    )


class OfflineFakeWriter:
    """Test-only fake writer. It records calls and never contacts a machine."""
    def __init__(self, result: Mapping[str, Any] | None = None) -> None:
        self.calls: list[str] = []
        self.result = dict(result or {"accepted": True, "execution": "offline_fake"})

    def apply(self, plan: OperationPlan) -> Mapping[str, Any]:
        self.calls.append(plan.plan_digest)
        return dict(self.result)
