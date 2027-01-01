"""Offline Chargebee event validation and durable inbox primitives.

No HTTP listener or provider network access is provided by this module.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ChargebeeEventError(ValueError):
    """An event envelope is malformed or unsafe to project."""


@dataclass(frozen=True)
class NormalizedEvent:
    event_id: str
    event_type: str
    occurred_at: int
    resource_version: int
    resource_type: str
    resource_id: str
    payload: dict[str, Any]


def normalize_event(envelope: object) -> NormalizedEvent:
    """Validate a Chargebee event fixture without asserting its authenticity."""
    if not isinstance(envelope, dict):
        raise ChargebeeEventError("event envelope must be an object")
    event_id = envelope.get("id")
    event_type = envelope.get("event_type")
    occurred_at = envelope.get("occurred_at")
    resource_version = envelope.get("resource_version")
    content = envelope.get("content")
    if not isinstance(event_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", event_id):
        raise ChargebeeEventError("event id is missing or invalid")
    if not isinstance(event_type, str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,127}", event_type):
        raise ChargebeeEventError("event type is missing or invalid")
    if isinstance(occurred_at, bool) or not isinstance(occurred_at, int) or occurred_at < 0:
        raise ChargebeeEventError("occurred_at must be a non-negative integer")
    if isinstance(resource_version, bool) or not isinstance(resource_version, int) or resource_version < 0:
        raise ChargebeeEventError("resource_version must be a non-negative integer")
    if not isinstance(content, dict) or not content:
        raise ChargebeeEventError("event content must be a non-empty object")
    resource_keys = [key for key in content if key in {
        "customer", "subscription", "invoice", "item", "item_price",
        "credit_note", "transaction", "hosted_page"
    }]
    if len(resource_keys) != 1 or not isinstance(content[resource_keys[0]], dict):
        raise ChargebeeEventError("event content must contain exactly one supported resource object")
    resource_type = resource_keys[0]
    resource = content[resource_type]
    resource_id = resource.get("id")
    if not isinstance(resource_id, str) or not re.fullmatch(r"[A-Za-z0-9_:-]{1,100}", resource_id):
        raise ChargebeeEventError("event resource id is missing or invalid")
    return NormalizedEvent(
        event_id=event_id,
        event_type=event_type,
        occurred_at=occurred_at,
        resource_version=resource_version,
        resource_type=resource_type,
        resource_id=resource_id,
        payload=envelope,
    )


class SQLiteEventInbox:
    """Transactional event inbox; event IDs are unique and versions are monotonic.

    This stores untrusted event payloads for later verification/reconciliation.
    In production, authenticate/verify before applying projections, encrypt the
    database at rest, and apply explicit retention and privacy policies.
    """

    def __init__(self, database: str | Path):
        self._db = sqlite3.connect(str(database), timeout=10, isolation_level=None)
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS chargebee_events (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                occurred_at INTEGER NOT NULL,
                resource_version INTEGER NOT NULL,
                resource_type TEXT NOT NULL,
                resource_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                received_at INTEGER NOT NULL
            )
        """)
        self._db.execute("""
            CREATE INDEX IF NOT EXISTS chargebee_events_resource_order
            ON chargebee_events(resource_type, resource_id, resource_version)
        """)

    def accept(self, envelope: object) -> str:
        """Persist once; return accepted, duplicate, or stale."""
        event = normalize_event(envelope)
        payload = json.dumps(event.payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        self._db.execute("BEGIN IMMEDIATE")
        try:
            if self._db.execute(
                "SELECT 1 FROM chargebee_events WHERE event_id=?", (event.event_id,)
            ).fetchone():
                self._db.execute("COMMIT")
                return "duplicate"
            latest = self._db.execute(
                """SELECT MAX(resource_version) FROM chargebee_events
                   WHERE resource_type=? AND resource_id=?""",
                (event.resource_type, event.resource_id),
            ).fetchone()[0]
            disposition = "stale" if latest is not None and event.resource_version < latest else "accepted"
            self._db.execute(
                """INSERT INTO chargebee_events
                   (event_id,event_type,occurred_at,resource_version,resource_type,
                    resource_id,payload_json,received_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (event.event_id, event.event_type, event.occurred_at,
                 event.resource_version, event.resource_type, event.resource_id,
                 payload, int(time.time())),
            )
            self._db.execute("COMMIT")
            return disposition
        except Exception:
            self._db.execute("ROLLBACK")
            raise

    def ordered_events(self, resource_type: str, resource_id: str) -> list[dict[str, Any]]:
        rows = self._db.execute(
            """SELECT payload_json FROM chargebee_events
               WHERE resource_type=? AND resource_id=?
               ORDER BY resource_version ASC, occurred_at ASC, event_id ASC""",
            (resource_type, resource_id),
        ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def close(self) -> None:
        self._db.close()
