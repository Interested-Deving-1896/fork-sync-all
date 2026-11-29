#!/usr/bin/env python3
"""Offline, metadata-only credential auditor. No provider or secret-store access."""
import argparse, json, re, sys
from datetime import date, datetime, timezone
from pathlib import Path

FORBIDDEN = {"token", "token_value", "secret", "secret_value", "credential_value", "password", "private_key", "authorization"}
REQUIRED = {"id", "platform", "host", "credential_type", "owner", "purpose", "consumers", "evidence"}

class InventoryError(ValueError): pass

def reject_secrets(value, path="$"):
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = re.sub(r"[^a-z0-9_]", "", str(key).lower())
            if normalized in FORBIDDEN:
                raise InventoryError(f"secret-bearing field forbidden at {path}.{key}")
            reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value): reject_secrets(child, f"{path}[{i}]")

def iso_date(value, field):
    if not isinstance(value, str): raise InventoryError(f"{field} must be an ISO date")
    try: return date.fromisoformat(value[:10])
    except ValueError as exc: raise InventoryError(f"{field} must be an ISO date") from exc

def audit_inventory(doc, today=None):
    if not isinstance(doc, dict): raise InventoryError("inventory root must be an object")
    reject_secrets(doc)
    if doc.get("schema_version") != 1: raise InventoryError("schema_version must equal 1")
    records = doc.get("credentials")
    if not isinstance(records, list): raise InventoryError("credentials must be an array")
    today = today or datetime.now(timezone.utc).date()
    complete = doc.get("inventory_complete") is True
    seen, audited, plan = set(), [], []
    for i, rec in enumerate(records):
        if not isinstance(rec, dict): raise InventoryError(f"credentials[{i}] must be an object")
        missing = REQUIRED - rec.keys()
        if missing: raise InventoryError(f"credentials[{i}] missing: {', '.join(sorted(missing))}")
        cid = rec["id"]
        if not isinstance(cid, str) or not cid: raise InventoryError(f"credentials[{i}].id must be non-empty")
        if cid in seen: raise InventoryError(f"duplicate credential id: {cid}")
        seen.add(cid)
        if not isinstance(rec["consumers"], list) or not rec["consumers"]: raise InventoryError(f"{cid}: consumers must be non-empty")
        ev = rec["evidence"]
        if not isinstance(ev, dict): raise InventoryError(f"{cid}: evidence must be an object")
        observed, source = ev.get("observed_at"), ev.get("source")
        freshness = ev.get("freshness_days", 7)
        state, reason = "unknown", "missing evidence source or observation timestamp"
        if isinstance(source, str) and source and isinstance(observed, str):
            age = (today - iso_date(observed, f"{cid}.evidence.observed_at")).days
            if not isinstance(freshness, int) or freshness < 0: raise InventoryError(f"{cid}: freshness_days must be non-negative")
            if age < 0 or age > freshness: state, reason = "stale", f"evidence is {age} days old (limit {freshness})"
            elif ev.get("authentication") == "invalid": state, reason = "invalid", "authentication evidence reports invalid"
            elif ev.get("authentication") in {"unknown", "unsupported"}: state, reason = ev["authentication"], "authentication is inconclusive"
            elif ev.get("authentication") != "valid": state, reason = "unknown", "authentication evidence missing"
            elif ev.get("permissions") == "insufficient": state, reason = "blocked", "permissions are insufficient"
            elif ev.get("permissions") in {"unknown", "unsupported"}: state, reason = ev["permissions"], "permission evidence is inconclusive"
            elif ev.get("permissions") != "verified": state, reason = "unknown", "permission evidence missing"
            elif rec.get("expires_at") is None: state, reason = "unknown", "expiry is unknown; non-expiry is not inferred"
            else:
                days = (iso_date(rec["expires_at"], f"{cid}.expires_at") - today).days
                if days < 0: state, reason = "invalid", f"expired {abs(days)} days ago"
                elif days <= int(doc.get("warn_days", 45)): state, reason = "expiring", f"expires in {days} days"
                else: state, reason = "healthy", "available metadata checks passed"
        if not complete and state in {"healthy", "expiring"}: state, reason = "unknown", "inventory coverage is incomplete"
        audited.append({"id": cid, "platform": rec["platform"], "host": rec["host"], "credential_type": rec["credential_type"], "owner": rec["owner"], "purpose": rec["purpose"], "consumers": rec["consumers"], "state": state, "reason": reason, "evidence_source": source, "evidence_observed_at": observed})
        if state == "expiring":
            plan.append({"credential_id": cid, "action": "review-and-prepare-renewal", "consumers": rec["consumers"], "blocked": False, "reason": reason})
        elif state != "healthy":
            plan.append({"credential_id": cid, "action": "review-and-prepare-renewal", "consumers": rec["consumers"], "blocked": True, "reason": reason})
    states = ("healthy", "expiring", "stale", "invalid", "revoked", "unknown", "unsupported", "blocked")
    return {"schema_version": 1, "mode": "read-only-dry-run", "inventory_complete": complete, "mutation_performed": False, "credentials_audited": len(audited), "summary": {s: sum(x["state"] == s for x in audited) for s in states}, "credentials": audited, "renewal_plan": plan, "limitations": ["No provider authentication or secret-store access was performed.", "Provider-native capabilities require adapter-specific evidence.", "Credential creation, secret writes, consumer updates and revocation are not implemented."]}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = audit_inventory(json.loads(args.inventory.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, InventoryError) as exc:
        print(f"credential-audit: {exc}", file=sys.stderr); return 2
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output: args.output.write_text(rendered, encoding="utf-8")
    else: sys.stdout.write(rendered)
    return 0

if __name__ == "__main__": raise SystemExit(main())
