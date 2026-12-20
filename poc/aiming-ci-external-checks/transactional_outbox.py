"""Synthetic-only crash-consistent webhook acceptance and outbox.

No external listener, dispatch, GitHub App keys, status writes or execution.
The state database path must be trusted, private and durable in production;
filesystem hardening and authenticated worker dispatch remain out of scope.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

DELIVERY = re.compile(r"[a-f0-9-]{36}\Z")
SHA = re.compile(r"[a-f0-9]{40}\Z")
SCHEMA = """
CREATE TABLE IF NOT EXISTS ingress_outbox (
    delivery_hash TEXT PRIMARY KEY NOT NULL,
    payload_sha256 TEXT NOT NULL,
    repo_id INTEGER NOT NULL,
    installation_id INTEGER NOT NULL,
    head_sha TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending'
      CHECK(state IN ('pending', 'acknowledged')),
    received_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    acknowledged_utc TEXT
);
"""


class OutboxUnavailable(RuntimeError):
    """No trusted durable reservation outcome is known."""


@dataclass(frozen=True)
class OutboxReceipt:
    accepted: bool
    state: str


@dataclass(frozen=True)
class PendingEvent:
    delivery_hash: str
    payload_sha256: str
    repo_id: int
    installation_id: int
    head_sha: str


class TransactionalOutbox:
    """Atomic SQLite delivery reservation AND outbox insertion.

    No worker claims or leases are implemented. A pending row is deliberately
    retained after a crash and must be reviewed by a future trusted scheduler.
    """

    def __init__(self, path: Path):
        if not isinstance(path, Path) or not path.is_absolute():
            raise ValueError("outbox needs an absolute durable database path")
        self.path = path

    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=1, isolation_level=None)
        try:
            conn.execute("PRAGMA busy_timeout = 1000")
            conn.execute("PRAGMA synchronous = FULL")
        except BaseException:
            conn.close()
            raise
        return conn

    def reserve(
        self,
        *,
        delivery_id: str,
        payload: bytes,
        repo_id: int,
        installation_id: int,
        head_sha: str,
        simulate_crash_before_commit: bool = False,
    ) -> OutboxReceipt:
        """Caller MUST authenticate HMAC, source identity and PR ref first.

        A returned 'pending' is evidence of a committed candidate, not an
        authorization to execute code or issue GitHub Check Runs.
        """
        if not isinstance(delivery_id, str) or DELIVERY.fullmatch(delivery_id) is None:
            raise ValueError("invalid delivery ID")
        if not isinstance(payload, bytes) or len(payload) > 1024 * 1024:
            raise ValueError("invalid payload")
        if not isinstance(head_sha, str) or SHA.fullmatch(head_sha) is None:
            raise ValueError("invalid HEAD SHA")
        if (
            type(repo_id) is not int
            or type(installation_id) is not int
            or repo_id <= 0
            or installation_id <= 0
        ):
            raise ValueError("invalid identity")
        key = hashlib.sha256(delivery_id.encode("ascii")).hexdigest()
        payload_hash = hashlib.sha256(payload).hexdigest()
        try:
            with closing(self._connect()) as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    conn.execute(SCHEMA)
                    existing = conn.execute(
                        "SELECT state FROM ingress_outbox WHERE delivery_hash=?", (key,)
                    ).fetchone()
                    if existing:
                        conn.execute("COMMIT")
                        return OutboxReceipt(False, existing[0])
                    conn.execute(
                        "INSERT INTO ingress_outbox "
                        "(delivery_hash, payload_sha256, repo_id, installation_id, head_sha) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (key, payload_hash, repo_id, installation_id, head_sha),
                    )
                    if simulate_crash_before_commit:
                        raise RuntimeError("synthetic transaction interruption")
                    conn.execute("COMMIT")
                    return OutboxReceipt(True, "pending")
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
        except sqlite3.Error as exc:
            raise OutboxUnavailable("outbox failed closed") from exc

    def pending(self) -> tuple[PendingEvent, ...]:
        """Read-only inspection, never dispatch or authorization."""
        try:
            with closing(self._connect()) as conn:
                conn.execute(SCHEMA)
                rows = conn.execute(
                    "SELECT delivery_hash, payload_sha256, repo_id, installation_id, "
                    "head_sha FROM ingress_outbox WHERE state='pending' "
                    "ORDER BY received_utc, delivery_hash"
                ).fetchall()
                return tuple(PendingEvent(*row) for row in rows)
        except sqlite3.Error as exc:
            raise OutboxUnavailable("outbox enumeration failed closed") from exc
