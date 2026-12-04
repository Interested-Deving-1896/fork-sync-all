#!/usr/bin/env python3
"""FSA consumer implementation of the UAAPI transparency event contract.

Offline only: no collection, storage, publication, signing, or network access.
"""
import argparse
import hashlib
import json
import re
import sys

DISCLOSURE = {"public", "restricted", "confidential", "secret"}
IDENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
TEXT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._:/@+-]{0,255}$")
DIGEST = re.compile(r"^[a-f0-9]{64}$")


def text(value, field, required=False):
    if value is None and not required:
        return None
    if not isinstance(value, str) or not TEXT.fullmatch(value):
        raise ValueError(f"{field} must be a bounded safe text token")
    return value


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(raw).hexdigest()


def normalize(event):
    if not isinstance(event, dict):
        raise ValueError("event must be an object")
    event_id = event.get("event_id")
    if not isinstance(event_id, str) or not IDENT.fullmatch(event_id):
        raise ValueError("event_id is required and must be a stable identifier")
    disclosure = event.get("disclosure")
    if disclosure not in DISCLOSURE:
        raise ValueError("disclosure must be public, restricted, confidential, or secret")
    actor = event.get("actor", {})
    scope = event.get("scope", {})
    if not isinstance(actor, dict) or not isinstance(scope, dict):
        raise ValueError("actor and scope must be objects")
    previous = event.get("previous_digest")
    if previous is not None and (not isinstance(previous, str) or not DIGEST.fullmatch(previous)):
        raise ValueError("previous_digest must be a SHA-256 digest")
    record = {
        "schema_version": "1.0.0",
        "event_id": event_id,
        "occurred_at": text(event.get("occurred_at"), "occurred_at", True),
        "event_type": text(event.get("event_type"), "event_type", True),
        "actor_type": text(actor.get("type"), "actor.type", True),
        "actor_ref": text(actor.get("ref"), "actor.ref"),
        "actor_public_ref": text(actor.get("public_ref"), "actor.public_ref"),
        "scope": {
            "type": text(scope.get("type"), "scope.type", True),
            "ref": text(scope.get("ref"), "scope.ref", True),
        },
        "outcome": text(event.get("outcome"), "outcome", True),
        "source_ref": text(event.get("source_ref"), "source_ref"),
        "disclosure": disclosure,
        "previous_digest": previous,
    }
    allowed = {"event_id", "occurred_at", "event_type", "actor", "scope", "outcome",
               "source_ref", "disclosure", "previous_digest"}
    withheld = set(event) - allowed
    withheld.update(f"actor.{key}" for key in set(actor) - {"type", "ref", "public_ref"})
    withheld.update(f"scope.{key}" for key in set(scope) - {"type", "ref"})
    record["withheld_input_fields"] = sorted(withheld)
    record["record_digest"] = digest(record)
    record["digest_algorithm"] = "sha256"
    record["publicly_disclosable"] = disclosure == "public"
    if disclosure == "public":
        projection = {key: record[key] for key in (
            "event_id", "occurred_at", "event_type", "actor_type", "actor_public_ref",
            "scope", "outcome", "source_ref"
        ) if record.get(key) is not None}
        projection["record_digest"] = record["record_digest"]
        projection["digest_algorithm"] = "sha256"
        record["public_projection"] = projection
    else:
        record["public_projection"] = None
    return record


def expected_public_projection(record):
    if record.get("disclosure") != "public":
        return None
    projection = {key: record[key] for key in (
        "event_id", "occurred_at", "event_type", "actor_type", "actor_public_ref",
        "scope", "outcome", "source_ref"
    ) if record.get(key) is not None}
    projection["record_digest"] = record["record_digest"]
    projection["digest_algorithm"] = "sha256"
    return projection


def verify(record):
    if not isinstance(record, dict) or record.get("digest_algorithm") != "sha256":
        return False
    expected = record.get("record_digest")
    if not isinstance(expected, str) or not DIGEST.fullmatch(expected):
        return False
    payload = {k: v for k, v in record.items() if k not in {
        "record_digest", "digest_algorithm", "publicly_disclosable",
        "public_projection"
    }}
    digest_valid = digest(payload) == expected
    disclosure = record.get("disclosure")
    try:
        projection_valid = (
            record.get("publicly_disclosable") == (disclosure == "public")
            and record.get("public_projection") == expected_public_projection(record)
        )
    except (KeyError, TypeError):
        return False
    return digest_valid and projection_valid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        value = json.load(sys.stdin)
        if args.verify:
            ok = verify(value)
            print(json.dumps({"ok": ok, "verified": ok}))
            return 0 if ok else 1
        print(json.dumps({"ok": True, "data": normalize(value)}, sort_keys=True, indent=2))
        return 0
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
