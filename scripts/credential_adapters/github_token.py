"""GitHub-specific credential metadata contract for FSA.

This module deliberately models references and evidence only. Secret material
must be resolved by an approved runtime broker and must never enter this API.
It is an adapter contract, not a token issuer, secret-store writer, or revoker.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from urllib.parse import urlsplit


class GitHubCredentialType(str, Enum):
    CLASSIC_PAT = "github_classic_pat"
    FINE_GRAINED_PAT = "github_fine_grained_pat"
    APP_PRIVATE_KEY = "github_app_private_key"
    APP_JWT = "github_app_jwt"
    APP_INSTALLATION_TOKEN = "github_app_installation_token"
    ACTIONS_GITHUB_TOKEN = "github_actions_github_token"
    OAUTH_TOKEN = "github_oauth_token"
    DEPLOY_KEY = "github_deploy_key"


class CapabilityState(str, Enum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class LifecycleState(str, Enum):
    DISCOVERED = "discovered"
    HEALTHY = "healthy"
    EXPIRING = "expiring"
    EXPIRED = "expired"
    STALE = "stale"
    INVALID = "invalid"
    REVOKED = "revoked"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class Evidence:
    source: str
    observed_at: str
    confidence: str = "observed"
    freshness: str = "current"

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError("evidence source is required")
        _parse_timestamp(self.observed_at)
        if self.confidence not in {"authoritative", "observed", "inferred"}:
            raise ValueError("invalid evidence confidence")
        if self.freshness not in {"current", "stale", "unknown"}:
            raise ValueError("invalid evidence freshness")


@dataclass(frozen=True)
class Capability:
    name: str
    state: CapabilityState
    evidence: tuple[Evidence, ...] = ()
    reason: str = ""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("capability name is required")
        if self.state is CapabilityState.SUPPORTED and not self.evidence:
            raise ValueError("supported capability requires evidence")


@dataclass(frozen=True)
class GitHubCredentialReference:
    """Non-secret identity and dependency metadata for one credential."""

    credential_ref: str
    host: str
    credential_type: GitHubCredentialType
    owner: str
    consumers: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    created_at: str | None = None
    last_rotated_at: str | None = None
    expires_at: str | None = None
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self) -> None:
        if not self.credential_ref.strip() or not self.owner.strip():
            raise ValueError("credential_ref and owner are required")
        parsed = urlsplit(self.host)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("host must be an HTTPS origin")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("host must not contain credentials, query, or fragment")
        if parsed.path not in {"", "/"}:
            raise ValueError("host must be an origin, not a path")
        for value in (self.created_at, self.last_rotated_at, self.expires_at):
            if value is not None:
                _parse_timestamp(value)
        if any(not item.strip() for item in self.consumers):
            raise ValueError("consumer references must be non-empty")
        if any(not item.strip() for item in self.permissions):
            raise ValueError("permission names must be non-empty")

    def public_record(self) -> dict[str, Any]:
        """Return JSON-safe metadata; no field can contain credential material."""
        return {
            "credential_ref": self.credential_ref,
            "provider": "github",
            "host": self.host,
            "credential_type": self.credential_type.value,
            "owner": self.owner,
            "consumers": list(self.consumers),
            "permissions": list(self.permissions),
            "created_at": self.created_at,
            "last_rotated_at": self.last_rotated_at,
            "expires_at": self.expires_at,
            "evidence": [asdict(item) for item in self.evidence],
        }


def _parse_timestamp(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as error:
        raise ValueError("timestamps must be ISO-8601") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def classify_observation(
    *,
    authenticated: bool | None,
    expiry_known: bool,
    expires_at: str | None,
    evidence_freshness: str,
    now: datetime | None = None,
    warning_days: int = 45,
) -> LifecycleState:
    """Conservative read-only status classification; missing data is never healthy."""
    if warning_days < 0:
        raise ValueError("warning_days must be non-negative")
    if authenticated is False:
        return LifecycleState.INVALID
    if authenticated is None or evidence_freshness != "current":
        return LifecycleState.UNKNOWN
    if not expiry_known or expires_at is None:
        return LifecycleState.UNKNOWN
    expiry = _parse_timestamp(expires_at)
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must include a timezone")
    days_left = (expiry - current.astimezone(timezone.utc)).total_seconds() / 86400
    if days_left <= 0:
        return LifecycleState.EXPIRED
    if days_left <= warning_days:
        return LifecycleState.EXPIRING
    return LifecycleState.HEALTHY


def capability_matrix(capabilities: tuple[Capability, ...]) -> dict[str, str]:
    """Return explicit per-operation support; absent operations remain unknown."""
    return {item.name: item.state.value for item in capabilities}
