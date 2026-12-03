#!/usr/bin/env python3
"""Offline, metadata-only credential auditor. Never handles credential values."""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

FORBIDDEN_KEYS = {
    "token", "tokenvalue", "accesstoken", "refreshtoken", "secret",
    "secretvalue", "clientsecret", "apikey", "password", "privatekey",
    "sshprivatekey", "authorization", "authorizationheader", "cookie",
    "setcookie", "credentialvalue", "bearertoken",
}
SECRET_VALUE_PATTERNS = (
    re.compile(r"(?i)\\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}\\b"),
    re.compile(r"(?i)\\b(?:glpat|glrt|gldt|glcbt|glsoat)-[A-Za-z0-9_-]{20,}\\b"),
    re.compile(r"(?i)\\b(?:xox[baprs])-[A-Za-z0-9-]{20,}\\b"),
    re.compile(r"(?i)\\bAKIA[0-9A-Z]{16}\\b"),
    re.compile(r"(?i)\\bBearer\\s+[A-Za-z0-9._~+/-]{20,}"),
    re.compile(r"\\beyJ[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}\\b"),
)
REQUIRED = {"id", "platform", "host", "credential_type", "owner", "purpose", "consumers", "evidence"}


class InventoryError(ValueError):
    """Raised when an inventory is malformed or contains secret material."""


def _normalized_key(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _reject_secrets(value, path="$"):
    """Reject secret-shaped fields and common raw-token encodings anywhere."""
    if isinstance(value, dict):
        for key, child in value.items():
            if _normalized_key(key) in FORBIDDEN_KEYS:
                raise InventoryError(f"secret-bearing field forbidden at {path}.{key}")
            _reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secrets(child, f"{path}[{index}]")
    elif isinstance(value, str):
        if any(pattern.search(value) for pattern in SECRET_VALUE_PATTERNS):
            raise InventoryError(f"secret-like value forbidden at {path}")


def _required_text(value, field, maximum=512):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise InventoryError(f"{field} must be a non-empty string of at most {maximum} characters")
    return value.strip()


def _iso_date(value, field):
    if not isinstance(value, str):
        raise InventoryError(f"{field} must be an ISO date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise InventoryError(f"{field} must be an exact YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise InventoryError(f"{field} must be an exact YYYY-MM-DD date")
    return parsed


def _validate_host(value, field):
    host = _required_text(value, field, 255)
    candidate = host if "://" in host else f"https://{host}"
    parsed = urlsplit(candidate)
    try:
        port = parsed.port
    except ValueError as exc:
        raise InventoryError(f"{field} has an invalid port") from exc
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or
            parsed.password or parsed.path not in {"", "/"} or parsed.query or
            parsed.fragment or (port is not None and not 1 <= port <= 65535)):
        raise InventoryError(f"{field} must be an HTTPS host origin without credentials or paths")
    if parsed.hostname != parsed.hostname.lower():
        raise InventoryError(f"{field} must use a lowercase host")
    return parsed.hostname


def audit_inventory(doc, today=None):
    if not isinstance(doc, dict):
        raise InventoryError("inventory root must be an object")
    _reject_secrets(doc)
    if doc.get("schema_version") != 1:
        raise InventoryError("schema_version must equal 1")
    if not isinstance(doc.get("inventory_complete"), bool):
        raise InventoryError("inventory_complete must be boolean")
    warn_days = doc.get("warn_days", 45)
    if isinstance(warn_days, bool) or not isinstance(warn_days, int) or not 0 <= warn_days <= 3650:
        raise InventoryError("warn_days must be an integer from 0 to 3650")
    records = doc.get("credentials")
    if not isinstance(records, list):
        raise InventoryError("credentials must be an array")
    current = today or datetime.now(timezone.utc).date()
    if isinstance(current, datetime) or not isinstance(current, date):
        raise InventoryError("today must be a date")

    complete = doc["inventory_complete"]
    seen, audited, plan = set(), [], []
    for index, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise InventoryError(f"credentials[{index}] must be an object")
        missing = REQUIRED - rec.keys()
        if missing:
            raise InventoryError(f"credentials[{index}] missing: {', '.join(sorted(missing))}")

        cid = _required_text(rec["id"], f"credentials[{index}].id", 128)
        if cid in seen:
            raise InventoryError(f"duplicate credential id: {cid}")
        seen.add(cid)
        platform = _required_text(rec["platform"], f"{cid}.platform", 64).lower()
        host = _validate_host(rec["host"], f"{cid}.host")
        credential_type = _required_text(rec["credential_type"], f"{cid}.credential_type", 128)
        owner = _required_text(rec["owner"], f"{cid}.owner")
        purpose = _required_text(rec["purpose"], f"{cid}.purpose")
        consumers = rec["consumers"]
        if (not isinstance(consumers, list) or not consumers or
                any(not isinstance(item, str) or not item.strip() or len(item) > 256 for item in consumers)):
            raise InventoryError(f"{cid}: consumers must be a non-empty array of short strings")
        if len(set(consumers)) != len(consumers):
            raise InventoryError(f"{cid}: consumers must be unique")

        ev = rec["evidence"]
        if not isinstance(ev, dict):
            raise InventoryError(f"{cid}: evidence must be an object")
        source = ev.get("source")
        observed = ev.get("observed_at")
        if not isinstance(source, str) or not source.strip():
            state, reason = "unknown", "missing evidence source"
        elif not isinstance(observed, str):
            state, reason = "unknown", "missing evidence observation date"
        else:
            observation_date = _iso_date(observed, f"{cid}.evidence.observed_at")
            freshness = ev.get("freshness_days", 7)
            if isinstance(freshness, bool) or not isinstance(freshness, int) or not 0 <= freshness <= 3650:
                raise InventoryError(f"{cid}: freshness_days must be an integer from 0 to 3650")
            age = (current - observation_date).days
            auth = ev.get("authentication", "unknown")
            permissions = ev.get("permissions", "unknown")
            if auth not in {"valid", "invalid", "unknown", "unsupported"}:
                raise InventoryError(f"{cid}: invalid authentication evidence value")
            if permissions not in {"verified", "insufficient", "unknown", "unsupported"}:
                raise InventoryError(f"{cid}: invalid permissions evidence value")
            if age < 0 or age > freshness:
                state, reason = "stale", f"evidence is {age} days old (limit {freshness})"
            elif auth == "invalid":
                state, reason = "invalid", "authentication evidence reports invalid"
            elif auth in {"unknown", "unsupported"}:
                state, reason = auth, "authentication evidence is inconclusive"
            elif permissions == "insufficient":
                state, reason = "blocked", "permissions are insufficient"
            elif permissions in {"unknown", "unsupported"}:
                state, reason = permissions, "permission evidence is inconclusive"
            else:
                expires_at = rec.get("expires_at")
                if expires_at is None:
                    state, reason = "unknown", "expiry is unknown; non-expiry is not inferred"
                else:
                    expiry_date = _iso_date(expires_at, f"{cid}.expires_at")
                    days = (expiry_date - current).days
                    if days < 0:
                        state, reason = "invalid", f"expired {abs(days)} days ago"
                    elif days <= warn_days:
                        state, reason = "expiring", f"expires in {days} days"
                    else:
                        state, reason = "healthy", "available metadata checks passed"

        if not complete and state in {"healthy", "expiring"}:
            state, reason = "unknown", "inventory coverage is incomplete"
        audited.append({
            "id": cid, "platform": platform, "host": host,
            "credential_type": credential_type, "owner": owner, "purpose": purpose,
            "consumers": consumers, "state": state, "reason": reason,
            "evidence_source": source, "evidence_observed_at": observed,
        })
        plan.append({
            "credential_id": cid,
            "action": "review-and-prepare-renewal",
            "consumers": consumers,
            "blocked": state != "healthy",
            "reason": reason,
        })

    states = ("healthy", "expiring", "stale", "invalid", "revoked", "unknown", "unsupported", "blocked")
    return {
        "schema_version": 1,
        "mode": "read-only-dry-run",
        "inventory_complete": complete,
        "mutation_performed": False,
        "credentials_audited": len(audited),
        "summary": {state: sum(item["state"] == state for item in audited) for state in states},
        "credentials": audited,
        "renewal_plan": plan,
        "limitations": [
            "No provider authentication or secret-store access was performed.",
            "Provider-native capabilities require adapter-specific evidence.",
            "Credential creation, secret writes, consumer updates and revocation are not implemented.",
            "Secret-like input values and credential-bearing field names are rejected.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = audit_inventory(json.loads(args.inventory.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, InventoryError) as exc:
        print(f"credential-audit: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
