#!/usr/bin/env python3
"""Provider-neutral WebAuthn passkey enrollment and MFA assertion verification."""
from __future__ import annotations
import base64, hashlib, hmac, ipaddress, json, re, secrets, time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol, Sequence
from urllib.parse import urlsplit

class CeremonyStore(Protocol):
    """Host store; consume() must atomically claim/delete a live challenge exactly once."""
    def create(self, ceremony_id: str, payload: Mapping[str, Any], expires_at: int) -> None: ...
    def consume(self, ceremony_id: str, now: int) -> Mapping[str, Any] | None: ...

class CredentialStore(Protocol):
    """Tenant-scoped host store for public credential keys only."""
    def list_for_principal(self, tenant_id: str, principal_id: str) -> Sequence[Mapping[str, Any]]: ...
    def get_by_credential_id(self, tenant_id: str, credential_id: str) -> Mapping[str, Any] | None: ...
    def add_credential(self, tenant_id: str, record: Mapping[str, Any]) -> None: ...
    def update_after_authentication(self, tenant_id: str, credential_id: str, expected_sign_count: int,
        new_sign_count: int, credential_device_type: str, credential_backed_up: bool, last_used_at: str) -> bool: ...

@dataclass(frozen=True)
class PasskeyConfig:
    rp_id: str
    rp_name: str
    origin: str
    challenge_ttl_seconds: int = 120
    timeout_ms: int = 60000

    def validate(self) -> None:
        if not isinstance(self.rp_id, str) or not re.fullmatch(r"[a-z0-9.-]{1,253}", self.rp_id):
            raise ValueError("rp_id must be a lowercase ASCII DNS name")
        labels = self.rp_id.split(".")
        if any(not x or len(x) > 63 or x.startswith("-") or x.endswith("-") for x in labels):
            raise ValueError("rp_id contains an invalid DNS label")
        try: ipaddress.ip_address(self.rp_id)
        except ValueError: pass
        else: raise ValueError("rp_id must be a DNS name, not an IP address")
        if not isinstance(self.rp_name, str) or not self.rp_name.strip() or len(self.rp_name) > 128:
            raise ValueError("rp_name must contain 1 to 128 characters")
        p = urlsplit(self.origin) if isinstance(self.origin, str) else None
        if not p or p.username or p.password or p.query or p.fragment or p.path or not p.netloc:
            raise ValueError("origin must be a canonical origin without path, query, fragment, or credentials")
        host = p.hostname or ""
        if p.scheme not in {"https", "http"} or host != host.lower() or p.netloc != p.netloc.lower():
            raise ValueError("origin scheme and host must be canonical lowercase values")
        if self.origin != f"{p.scheme}://{p.netloc}":
            raise ValueError("origin must not contain a trailing slash or noncanonical authority")
        try: port = p.port
        except ValueError as exc: raise ValueError("origin port is invalid") from exc
        if port == 0 or (p.scheme == "https" and port == 443) or (p.scheme == "http" and port == 80):
            raise ValueError("origin must omit a default or invalid port")
        try: ipaddress.ip_address(host)
        except ValueError: pass
        else: raise ValueError("origin host must be a DNS name")
        local = p.scheme == "http" and host == "localhost" and self.rp_id == "localhost"
        if p.scheme != "https" and not local:
            raise ValueError("HTTPS is required except for localhost development")
        if self.rp_id != host and not host.endswith("." + self.rp_id):
            raise ValueError("rp_id must equal the origin host or be its DNS suffix")
        if isinstance(self.challenge_ttl_seconds, bool) or not isinstance(self.challenge_ttl_seconds, int) or not 60 <= self.challenge_ttl_seconds <= 300:
            raise ValueError("challenge TTL must be 60–300 integer seconds")
        if isinstance(self.timeout_ms, bool) or not isinstance(self.timeout_ms, int) or not 15000 <= self.timeout_ms <= 120000:
            raise ValueError("timeout_ms must be 15000–120000 integer milliseconds")

def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

def _b64d(text: str) -> bytes:
    if not isinstance(text, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        raise ValueError("invalid base64url value")
    raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    if _b64e(raw) != text: raise ValueError("noncanonical base64url value")
    return raw

def _library() -> dict[str, Any]:
    try:
        from webauthn import (generate_authentication_options, generate_registration_options, options_to_json,
            verify_authentication_response, verify_registration_response)
        from webauthn.helpers.structs import (AttestationConveyancePreference, AuthenticatorSelectionCriteria,
            PublicKeyCredentialDescriptor, ResidentKeyRequirement, UserVerificationRequirement)
    except ImportError as exc:
        raise RuntimeError("install requirements-webauthn.txt before using the passkey engine") from exc
    return locals()

def _now(value: int | None) -> int:
    result = int(time.time()) if value is None else value
    if isinstance(result, bool) or not isinstance(result, int): raise ValueError("now must be an integer Unix timestamp")
    return result

def _session_hash(binding: str) -> str:
    if not isinstance(binding, str) or not binding or len(binding) > 4096: raise ValueError("server session binding is required")
    return hashlib.sha256(binding.encode()).hexdigest()

def _identity(tenant: str, principal: str, name: str, handle: bytes) -> None:
    for value, field in ((tenant, "tenant_id"), (principal, "principal_id"), (name, "user_name")):
        if not isinstance(value, str) or not value.strip() or len(value) > 256 or any(ord(c) < 32 for c in value):
            raise ValueError(f"{field} is invalid")
    if not isinstance(handle, bytes) or not 1 <= len(handle) <= 64:
        raise ValueError("user_handle must be 1–64 opaque bytes; never use an email address")

def _descriptors(lib: Mapping[str, Any], records: Sequence[Mapping[str, Any]]) -> list[Any]:
    result = []
    for item in records:
        if not isinstance(item, Mapping): raise ValueError("credential store returned malformed data")
        result.append(lib["PublicKeyCredentialDescriptor"](id=_b64d(item["credential_id"])))
    return result

def _options(lib: Mapping[str, Any], value: Any) -> dict[str, Any]:
    raw = lib["options_to_json"](value)
    result = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(result, dict): raise ValueError("WebAuthn library returned malformed options")
    return result

def _save(store: CeremonyStore, kind: str, tenant: str, principal: str | None, challenge: bytes,
          binding: str, config: PasskeyConfig, now: int, handle: bytes | None = None) -> tuple[str, int]:
    cid, expiry = secrets.token_urlsafe(32), now + config.challenge_ttl_seconds
    store.create(cid, {"kind": kind, "tenant_id": tenant, "principal_id": principal,
        "user_handle": _b64e(handle) if handle is not None else None, "challenge": _b64e(challenge),
        "session_binding_hash": _session_hash(binding), "rp_id": config.rp_id,
        "origin": config.origin, "expires_at": expiry}, expiry)
    return cid, expiry

def _consume(store: CeremonyStore, cid: str, kind: str, tenant: str, binding: str,
             config: PasskeyConfig, now: int) -> Mapping[str, Any]:
    if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,100}", cid): raise ValueError("invalid ceremony ID")
    p = store.consume(cid, now)
    if not isinstance(p, Mapping): raise ValueError("ceremony is unknown, expired, or replayed")
    if p.get("kind") != kind or p.get("tenant_id") != tenant: raise ValueError("ceremony tenant or kind mismatch")
    if p.get("rp_id") != config.rp_id or p.get("origin") != config.origin: raise ValueError("relying-party configuration changed")
    if isinstance(p.get("expires_at"), bool) or not isinstance(p.get("expires_at"), int) or now > p["expires_at"]:
        raise ValueError("ceremony expired")
    if not isinstance(p.get("session_binding_hash"), str) or not hmac.compare_digest(p["session_binding_hash"], _session_hash(binding)):
        raise ValueError("ceremony session binding mismatch")
    return p

def begin_registration(*, config: PasskeyConfig, ceremony_store: CeremonyStore, credential_store: CredentialStore,
    tenant_id: str, principal_id: str, user_name: str, user_handle: bytes, session_binding: str,
    trusted_reauth_at: int, now: int | None = None) -> dict[str, Any]:
    """Begin enrollment only after trusted existing-factor reauthentication within five minutes."""
    config.validate(); _identity(tenant_id, principal_id, user_name, user_handle); _session_hash(session_binding)
    ts = _now(now)
    if isinstance(trusted_reauth_at, bool) or not isinstance(trusted_reauth_at, int) or not 0 <= ts-trusted_reauth_at <= 300:
        raise ValueError("trusted existing-factor reauthentication must be no more than five minutes old")
    lib = _library(); records = credential_store.list_for_principal(tenant_id, principal_id)
    if not isinstance(records, Sequence) or isinstance(records, (str, bytes)): raise ValueError("credential store list is invalid")
    challenge = secrets.token_bytes(32)
    options = lib["generate_registration_options"](rp_id=config.rp_id, rp_name=config.rp_name,
        user_name=user_name, user_display_name=user_name, user_id=user_handle, challenge=challenge,
        timeout=config.timeout_ms, attestation=lib["AttestationConveyancePreference"].NONE,
        authenticator_selection=lib["AuthenticatorSelectionCriteria"](
            resident_key=lib["ResidentKeyRequirement"].REQUIRED,
            user_verification=lib["UserVerificationRequirement"].REQUIRED),
        exclude_credentials=_descriptors(lib, records))
    cid, expiry = _save(ceremony_store, "registration", tenant_id, principal_id, challenge,
        session_binding, config, ts, user_handle)
    return {"ceremony_id": cid, "expires_at": expiry, "public_key": _options(lib, options)}

def finish_registration(*, config: PasskeyConfig, ceremony_store: CeremonyStore, credential_store: CredentialStore,
    tenant_id: str, ceremony_id: str, session_binding: str, credential: Mapping[str, Any],
    now: int | None = None) -> dict[str, Any]:
    config.validate(); ts = _now(now)
    p = _consume(ceremony_store, ceremony_id, "registration", tenant_id, session_binding, config, ts)
    if not isinstance(credential, Mapping) or not isinstance(credential.get("id"), str) or not isinstance(credential.get("response"), Mapping):
        raise ValueError("registration credential response is malformed")
    lib = _library(); verified = lib["verify_registration_response"](credential=dict(credential),
        expected_challenge=_b64d(p["challenge"]), expected_rp_id=config.rp_id, expected_origin=config.origin,
        require_user_presence=True, require_user_verification=True)
    if getattr(verified, "user_verified", False) is not True: raise ValueError("authenticator user verification is required")
    cid = _b64e(verified.credential_id)
    if credential["id"] != cid or not verified.credential_public_key: raise ValueError("verified credential ID or key is invalid")
    transports = credential["response"].get("transports", [])
    if not isinstance(transports, list) or any(not isinstance(x, str) for x in transports): transports = []
    allowed = {"usb", "nfc", "ble", "internal", "hybrid", "smart-card", "cable"}
    record = {"principal_id": p["principal_id"], "user_handle": p["user_handle"], "credential_id": cid,
        "credential_public_key": _b64e(verified.credential_public_key), "sign_count": int(verified.sign_count),
        "credential_device_type": getattr(verified.credential_device_type, "value", str(verified.credential_device_type)),
        "credential_backed_up": bool(verified.credential_backed_up), "transports": sorted(set(transports) & allowed),
        "rp_id": config.rp_id, "created_at": datetime.fromtimestamp(ts, timezone.utc).isoformat()}
    credential_store.add_credential(tenant_id, record)
    return {"ok": True, "passkey_enrolled": True, "user_verified": True,
        "credential_ref": hashlib.sha256(verified.credential_id).hexdigest()[:24]}

def begin_authentication(*, config: PasskeyConfig, ceremony_store: CeremonyStore, credential_store: CredentialStore,
    tenant_id: str, session_binding: str, principal_id: str | None = None, now: int | None = None) -> dict[str, Any]:
    config.validate()
    if not isinstance(tenant_id, str) or not tenant_id.strip() or len(tenant_id) > 256: raise ValueError("tenant_id is invalid")
    if principal_id is not None: _identity(tenant_id, principal_id, "preauth", b"x")
    _session_hash(session_binding); ts = _now(now); lib = _library(); allowed = []
    if principal_id is not None:
        records = credential_store.list_for_principal(tenant_id, principal_id)
        if not isinstance(records, Sequence) or isinstance(records, (str, bytes)): raise ValueError("credential store list is invalid")
        allowed = _descriptors(lib, records)
    challenge = secrets.token_bytes(32)
    options = lib["generate_authentication_options"](rp_id=config.rp_id, challenge=challenge,
        timeout=config.timeout_ms, allow_credentials=allowed, user_verification=lib["UserVerificationRequirement"].REQUIRED)
    cid, expiry = _save(ceremony_store, "authentication", tenant_id, principal_id, challenge, session_binding, config, ts)
    return {"ceremony_id": cid, "expires_at": expiry, "public_key": _options(lib, options)}

def finish_authentication(*, config: PasskeyConfig, ceremony_store: CeremonyStore, credential_store: CredentialStore,
    tenant_id: str, ceremony_id: str, session_binding: str, credential: Mapping[str, Any],
    now: int | None = None) -> dict[str, Any]:
    config.validate(); ts = _now(now)
    p = _consume(ceremony_store, ceremony_id, "authentication", tenant_id, session_binding, config, ts)
    if not isinstance(credential, Mapping) or not isinstance(credential.get("id"), str) or not isinstance(credential.get("response"), Mapping):
        raise ValueError("authentication credential response is malformed")
    cid = credential["id"]; stored = credential_store.get_by_credential_id(tenant_id, cid)
    if not isinstance(stored, Mapping) or stored.get("credential_id") != cid or stored.get("rp_id") != config.rp_id:
        raise ValueError("passkey is not registered for this tenant and relying party")
    principal = stored.get("principal_id")
    if not isinstance(principal, str) or not principal or (p.get("principal_id") is not None and p["principal_id"] != principal):
        raise ValueError("passkey principal binding mismatch")
    user_handle = stored.get("user_handle"); response_handle = credential["response"].get("userHandle")
    if not isinstance(user_handle, str):
        raise ValueError("stored passkey user handle is invalid")
    if p.get("principal_id") is None:
        if not isinstance(response_handle, str) or response_handle != user_handle:
            raise ValueError("discoverable passkey user handle missing or mismatched")
    elif response_handle is not None and response_handle != user_handle:
        raise ValueError("passkey user handle mismatched")
    counter = stored.get("sign_count")
    if isinstance(counter, bool) or not isinstance(counter, int) or counter < 0: raise ValueError("stored sign counter is invalid")
    lib = _library(); verified = lib["verify_authentication_response"](credential=dict(credential),
        expected_challenge=_b64d(p["challenge"]), expected_rp_id=config.rp_id, expected_origin=config.origin,
        credential_public_key=_b64d(stored.get("credential_public_key")),
        credential_current_sign_count=counter, require_user_verification=True)
    if getattr(verified, "user_verified", False) is not True or _b64e(verified.credential_id) != cid:
        raise ValueError("passkey assertion did not verify the expected credential and user")
    device = getattr(verified.credential_device_type, "value", str(verified.credential_device_type))
    at = datetime.fromtimestamp(ts, timezone.utc).isoformat()
    if credential_store.update_after_authentication(tenant_id, cid, counter, int(verified.new_sign_count),
        device, bool(verified.credential_backed_up), at) is not True:
        raise ValueError("passkey credential changed concurrently; retry authentication")
    ref = hashlib.sha256(verified.credential_id).hexdigest()[:24]
    return {"ok": True, "identity_assertion": {"authenticated": True, "assurance": "verified",
        "principal": principal, "scopes": [], "roles": [], "mfa_verified": True},
        "mfa_evidence": {"method": "webauthn-passkey", "assurance": "phishing-resistant-mfa",
        "factors": ["credential-possession", "authenticator-user-verification"], "user_present": True,
        "user_verified": True, "rp_id": config.rp_id, "origin": config.origin, "credential_ref": ref,
        "credential_device_type": device, "credential_backed_up": bool(verified.credential_backed_up), "verified_at": at}}
