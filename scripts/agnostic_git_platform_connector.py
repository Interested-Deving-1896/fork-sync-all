"""Provider-neutral contracts and trust-boundary helpers for FSA Git platforms."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Protocol, runtime_checkable
from urllib.parse import urlsplit

CONTRACT_VERSION = "1.0"

class Provider(str, Enum):
    GITHUB="github"; GITLAB="gitlab"; GITEA="gitea"; FORGEJO="forgejo"; CODEBERG="codeberg"

class SupportState(str, Enum):
    NATIVE="native"; EMULATED="emulated"; READ_ONLY="read_only"; UNSUPPORTED="unsupported"; UNKNOWN="unknown"

class Capability(str, Enum):
    INSTANCE_IDENTITY_READ="instance.identity.read"
    AUTH_CONTEXT_INSPECT="auth.context.inspect"
    NAMESPACE_LIST="namespace.list"
    REPOSITORY_LIST="repository.list"
    REPOSITORY_READ="repository.read"
    REPOSITORY_CREATE="repository.create"
    REPOSITORY_DELETE="repository.delete"
    REF_LIST="ref.list"; REF_READ="ref.read"; REF_WRITE="ref.write"
    COMMIT_READ="commit.read"; COMPARE_READ="compare.read"
    PULL_REQUEST_READ="pull_request.read"; PULL_REQUEST_WRITE="pull_request.write"
    MERGE_REQUEST_READ="merge_request.read"; MERGE_REQUEST_WRITE="merge_request.write"
    WORKFLOW_LIST="workflow.list"; WORKFLOW_DISPATCH="workflow.dispatch"; WORKFLOW_RUN_READ="workflow_run.read"
    RELEASE_READ="release.read"; RELEASE_WRITE="release.write"
    WEBHOOK_READ="webhook.read"; WEBHOOK_WRITE="webhook.write"
    CHECK_READ="check.read"; STATUS_WRITE="status.write"; AUDIT_READ="audit.read"
    GIT_FETCH="git.fetch"; GIT_PUSH="git.push"

@dataclass(frozen=True)
class ProviderIdentity:
    provider: Provider
    instance_url: str
    instance_id: str
    api_version: str | None = None
    native_metadata: Mapping[str, Any] = field(default_factory=dict)

@dataclass(frozen=True)
class CapabilityRecord:
    capability: Capability
    state: SupportState
    reason: str | None = None
    evidence: str | None = None

@dataclass(frozen=True)
class ErrorEnvelope:
    code: str
    message: str
    retryable: bool = False
    ambiguous: bool = False
    http_status: int | None = None
    provider_code: str | None = None
    correlation_id: str | None = None

@dataclass(frozen=True)
class OperationResult:
    ok: bool
    data: Mapping[str, Any] = field(default_factory=dict)
    error: ErrorEnvelope | None = None
    native_metadata: Mapping[str, Any] = field(default_factory=dict)
    correlation_id: str | None = None
    def __post_init__(self) -> None:
        if self.ok and self.error is not None:
            raise ValueError("successful result cannot contain an error")
        if not self.ok and self.error is None:
            raise ValueError("failed result must contain an error")

class CapabilityRegistry:
    """Explicit per-instance states; absent capabilities are unknown."""
    def __init__(self, records: Mapping[Capability, CapabilityRecord] | None = None):
        self._records = dict(records or {})
        for key, record in self._records.items():
            if key != record.capability:
                raise ValueError("capability registry key does not match record")
    def get(self, capability: Capability) -> CapabilityRecord:
        return self._records.get(capability, CapabilityRecord(capability, SupportState.UNKNOWN))
    def snapshot(self) -> tuple[CapabilityRecord, ...]:
        return tuple(self.get(capability) for capability in Capability)

@runtime_checkable
class GitPlatformConnector(Protocol):
    """Provider adapter contract; implementations must not own credentials."""
    @property
    def identity(self) -> ProviderIdentity: ...
    @property
    def capabilities(self) -> CapabilityRegistry: ...
    def get_repository(self, namespace: str, repository: str) -> OperationResult: ...

def _origin(parts: Any) -> tuple[str, str, int | None]:
    try:
        return parts.scheme.lower(), (parts.hostname or "").lower().rstrip("."), parts.port
    except ValueError as exc:
        raise ValueError("invalid URL port") from exc

def validate_instance_url(instance_url: str, trusted_hosts: set[str] | frozenset[str]) -> str:
    """Require HTTPS and an exact configured hostname (including non-default port)."""
    try:
        parts = urlsplit(instance_url)
        _origin(parts)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid instance URL") from exc
    if parts.scheme.lower() != "https":
        raise ValueError("only HTTPS platform instances are allowed")
    if not parts.hostname or parts.username is not None or parts.password is not None:
        raise ValueError("instance URL must not contain credentials and must include a host")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("instance URL must be an origin without path, query, or fragment")
    host_port = parts.hostname.lower().rstrip(".")
    if parts.port is not None:
        host_port = f"{host_port}:{parts.port}"
    normalized_trust = {host.lower().rstrip(".") for host in trusted_hosts}
    if host_port not in normalized_trust:
        raise ValueError("platform host is not explicitly trusted")
    port = None if parts.port in (None, 443) else parts.port
    suffix = f":{port}" if port else ""
    return f"https://{parts.hostname.lower().rstrip('.')}{suffix}"

def validate_api_target(instance_origin: str, target_url: str) -> str:
    """Reject API targets that escape the configured origin or contain userinfo."""
    try:
        base, target = urlsplit(instance_origin), urlsplit(target_url)
        if target.scheme.lower() != "https" or not target.hostname:
            raise ValueError
        if target.username is not None or target.password is not None or _origin(base) != _origin(target):
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ValueError("API target must remain on the trusted HTTPS origin") from exc
    return target_url

def validate_redirect(instance_origin: str, redirect_url: str) -> str:
    """Only permit same-origin redirects before any credential is forwarded."""
    return validate_api_target(instance_origin, redirect_url)

def redact_url(value: str) -> str:
    """Remove URL userinfo, query values, and fragments for diagnostics."""
    try:
        parts = urlsplit(value)
        if not parts.scheme or not parts.netloc:
            return value
        host = parts.hostname or ""
        if parts.port:
            host = f"{host}:{parts.port}"
        return parts._replace(netloc=host, query="", fragment="").geturl()
    except ValueError:
        return "[invalid-url]"

def capability_allows(record: CapabilityRecord, *, write: bool = False) -> bool:
    """Unknown and unsupported fail closed; read_only never permits writes."""
    if record.state in (SupportState.NATIVE, SupportState.EMULATED):
        return True
    return record.state == SupportState.READ_ONLY and not write
