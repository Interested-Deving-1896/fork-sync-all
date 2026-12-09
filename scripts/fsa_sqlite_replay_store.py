"""Transactional, single-host durable replay store for FSA authorization receipts.

This adapter is intentionally not wired into a production runtime. It uses
SQLite's write transaction and unique operation key to make claims atomic
across processes sharing one local database file. It is not a distributed
replay service and must not be placed on an unverified network filesystem.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3


class ReplayStoreUnavailable(RuntimeError):
    """Replay state could not be checked or committed; callers must deny."""


def _timestamp(value: datetime) -> int:
    if value.tzinfo is None:
        raise ValueError("replay timestamps must be timezone-aware")
    return int(value.astimezone(timezone.utc).timestamp() * 1_000_000)


class SQLiteReplayStore:
    """Atomic durable replay claims for a single host/local filesystem.

    The database is created lazily on first claim. The caller owns path
    provisioning, filesystem permissions, backup, monitoring, and lifecycle.
    A failed claim raises ReplayStoreUnavailable and must be treated as denial.
    """

    def __init__(self, database_path: str | Path, *, timeout: float = 5.0) -> None:
        path = Path(database_path)
        if not path.is_absolute():
            raise ValueError("replay database path must be absolute")
        # Check symlinks even when dangling: exists() follows the link and
        # returns False for a dangling target, which must not bypass this guard.
        if path.is_symlink():
            raise ValueError("replay database must not be a symlink")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self.database_path = path
        self.timeout = timeout

    def claim(self, operation_id: str, expires_at: datetime, now: datetime) -> bool:
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise ValueError("operation_id must be non-empty")
        expiry_us = _timestamp(expires_at)
        now_us = _timestamp(now)
        if expiry_us <= now_us:
            return False

        try:
            with closing(sqlite3.connect(
                str(self.database_path), timeout=self.timeout, isolation_level=None
            )) as connection:
                connection.execute(f"PRAGMA busy_timeout = {int(self.timeout * 1000)}")
                connection.execute("PRAGMA synchronous = FULL")
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS replay_claims (
                        operation_id TEXT PRIMARY KEY NOT NULL,
                        expires_at_us INTEGER NOT NULL
                    )"""
                )
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "DELETE FROM replay_claims WHERE expires_at_us <= ?", (now_us,)
                )
                cursor = connection.execute(
                    """INSERT INTO replay_claims(operation_id, expires_at_us)
                       VALUES (?, ?)
                       ON CONFLICT(operation_id) DO UPDATE
                       SET expires_at_us = excluded.expires_at_us
                       WHERE replay_claims.expires_at_us <= ?""",
                    (operation_id, expiry_us, now_us),
                )
                accepted = cursor.rowcount == 1
                connection.execute("COMMIT")
                return accepted
        except (OSError, sqlite3.Error) as exc:
            raise ReplayStoreUnavailable("durable replay store unavailable") from exc
