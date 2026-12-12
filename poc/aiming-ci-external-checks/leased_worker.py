"""Offline-only transactional outbox worker lease state machine.

No subprocess, shell, network, GitHub credentials, CI execution, or check publishing.
The lease is a concurrency fence, NOT authentication or signed execution evidence.
"""

from __future__ import annotations

import secrets
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from transactional_outbox import SCHEMA

WORKER_SCHEMA = """
CREATE TABLE IF NOT EXISTS worker_claims (
    delivery_hash TEXT PRIMARY KEY NOT NULL
      REFERENCES ingress_outbox(delivery_hash),
    state TEXT NOT NULL DEFAULT 'pending'
      CHECK(state IN ('pending', 'leased', 'done', 'dead')),
    attempt INTEGER NOT NULL DEFAULT 0 CHECK(attempt >= 0),
    claim_token TEXT,
    lease_until INTEGER,
    completed_utc INTEGER,
    last_failure TEXT
);
"""


class WorkerStoreUnavailable(RuntimeError):
    """The durable worker ledger cannot be trusted or accessed."""


@dataclass(frozen=True)
class LeasedJob:
    delivery_hash: str
    repo_id: int
    installation_id: int
    head_sha: str
    attempt: int
    claim_token: str
    lease_until: int


class LeasedOutboxWorker:
    """Atomic lease, retry and completion of already persisted candidate events.

    now_seconds must come from an authoritative trusted clock supplied by the
    trusted scheduler. Clock rollback, multi-host drift and forged worker tokens
    require additional controls before production.
    """

    def __init__(self, path: Path, *, max_attempts: int = 3):
        if not isinstance(path, Path) or not path.is_absolute():
            raise ValueError("absolute durable outbox path required")
        if type(max_attempts) is not int or not 1 <= max_attempts <= 20:
            raise ValueError("max_attempts must be between 1 and 20")
        self.path = path
        self.max_attempts = max_attempts

    def _conn(self):
        c = sqlite3.connect(self.path, timeout=1.0, isolation_level=None)
        try:
            c.execute("PRAGMA busy_timeout=1000")
            c.execute("PRAGMA synchronous=FULL")
            c.execute("PRAGMA foreign_keys=ON")
        except BaseException:
            c.close()
            raise
        return c

    @staticmethod
    def _now(now_seconds: int) -> None:
        if type(now_seconds) is not int or not 0 <= now_seconds < 10**12:
            raise ValueError("invalid trusted timestamp")

    def _initialize(self, conn: sqlite3.Connection) -> None:
        conn.execute(SCHEMA)
        conn.execute(WORKER_SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO worker_claims(delivery_hash) "
            "SELECT delivery_hash FROM ingress_outbox WHERE state='pending'"
        )

    def claim(self, *, now_seconds: int, lease_seconds: int = 60) -> LeasedJob | None:
        """Reserve at most one candidate; never execute it."""
        self._now(now_seconds)
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
            raise ValueError("invalid lease duration")
        try:
            with closing(self._conn()) as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    self._initialize(conn)
                    conn.execute(
                        "UPDATE worker_claims SET state='dead', claim_token=NULL, "
                        "lease_until=NULL, last_failure='lease_expired_max_attempts' "
                        "WHERE state='leased' AND lease_until <= ? AND attempt >= ?",
                        (now_seconds, self.max_attempts),
                    )
                    row = conn.execute(
                        "SELECT c.delivery_hash, e.repo_id, e.installation_id, "
                        "e.head_sha, c.attempt FROM worker_claims c "
                        "JOIN ingress_outbox e ON e.delivery_hash=c.delivery_hash "
                        "WHERE (c.state='pending' OR "
                        "(c.state='leased' AND c.lease_until <= ?)) "
                        "AND c.attempt < ? "
                        "ORDER BY e.received_utc, c.delivery_hash LIMIT 1",
                        (now_seconds, self.max_attempts),
                    ).fetchone()
                    if row is None:
                        conn.execute("COMMIT")
                        return None
                    token = secrets.token_hex(32)
                    until = now_seconds + lease_seconds
                    conn.execute(
                        "UPDATE worker_claims SET state='leased', attempt=attempt+1, "
                        "claim_token=?, lease_until=?, last_failure=NULL "
                        "WHERE delivery_hash=?",
                        (token, until, row[0]),
                    )
                    conn.execute("COMMIT")
                    return LeasedJob(row[0], row[1], row[2], row[3], row[4] + 1, token, until)
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
        except sqlite3.Error as exc:
            raise WorkerStoreUnavailable("worker claim failed closed") from exc

    def complete(
        self,
        *,
        delivery_hash: str,
        claim_token: str,
        now_seconds: int,
        success: bool,
    ) -> bool:
        """Acknowledge ONLY the current unexpired token; reject stale workers."""
        self._now(now_seconds)
        if (
            not isinstance(delivery_hash, str)
            or len(delivery_hash) != 64
            or not all(c in "0123456789abcdef" for c in delivery_hash)
            or not isinstance(claim_token, str)
            or len(claim_token) != 64
            or not all(c in "0123456789abcdef" for c in claim_token)
            or type(success) is not bool
        ):
            raise ValueError("invalid completion request")
        try:
            with closing(self._conn()) as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    self._initialize(conn)
                    row = conn.execute(
                        "SELECT attempt FROM worker_claims WHERE delivery_hash=? "
                        "AND claim_token=? AND state='leased' AND lease_until > ?",
                        (delivery_hash, claim_token, now_seconds),
                    ).fetchone()
                    if row is None:
                        conn.execute("COMMIT")
                        return False
                    state = (
                        "done"
                        if success
                        else ("dead" if row[0] >= self.max_attempts else "pending")
                    )
                    conn.execute(
                        "UPDATE worker_claims SET state=?, claim_token=NULL, "
                        "lease_until=NULL, completed_utc=?, last_failure=? "
                        "WHERE delivery_hash=?",
                        (
                            state,
                            now_seconds if success else None,
                            None if success else "worker_reported_failure",
                            delivery_hash,
                        ),
                    )
                    if success:
                        conn.execute(
                            "UPDATE ingress_outbox SET state='acknowledged', "
                            "acknowledged_utc=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                            "WHERE delivery_hash=? AND state='pending'",
                            (delivery_hash,),
                        )
                    conn.execute("COMMIT")
                    return True
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
        except sqlite3.Error as exc:
            raise WorkerStoreUnavailable("worker completion failed closed") from exc

    def counts(self) -> dict[str, int]:
        """Diagnostic-only counts; not trusted evidence or Check Runs status."""
        try:
            with closing(self._conn()) as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    self._initialize(conn)
                    rows = conn.execute(
                        "SELECT state, COUNT(*) FROM worker_claims GROUP BY state"
                    ).fetchall()
                    conn.execute("COMMIT")
                    return dict(rows)
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
        except sqlite3.Error as exc:
            raise WorkerStoreUnavailable("worker inspection failed closed") from exc
