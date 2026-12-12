"""Offline prototype for durable, atomic GitHub webhook delivery deduplication.

This is NOT a webhook listener, signer, trusted scheduler, or release approval.
Its database must be on persistent local storage, never untrusted PR workspace.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from contextlib import closing
from pathlib import Path

DELIVERY = re.compile(r"[a-f0-9-]{36}\Z")
SCHEMA = """
CREATE TABLE IF NOT EXISTS deliveries (
    delivery_hash TEXT PRIMARY KEY NOT NULL,
    payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256) = 64),
    recorded_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
"""


class ReplayStoreUnavailable(RuntimeError):
    """No safe reservation decision possible."""


class DurableReplayStore:
    """Single-file SQLite reservation ledger with atomic uniqueness.

    Caller must independently verify webhook HMAC and source identity first.
    A reservation only prevents replay; it NEVER grants Check Runs publishing.
    """

    def __init__(self, path: Path):
        if not isinstance(path, Path):
            raise TypeError("path must be Path")
        if str(path) == ":memory:" or not path.is_absolute():
            raise ValueError("durable store requires absolute filesystem path")
        self.path = path

    def reserve_verified(self, delivery_id: str, payload: bytes) -> bool:
        """Return True only for a newly committed reservation; fail closed.

        A crash after reservation can lose a dispatch, so production requires
        a durable queue/outbox in the same transaction before scheduling.
        """
        if not isinstance(delivery_id, str) or DELIVERY.fullmatch(delivery_id) is None:
            raise ValueError("invalid delivery ID")
        if not isinstance(payload, bytes) or len(payload) > 1024 * 1024:
            raise ValueError("invalid payload")
        delivery_hash = hashlib.sha256(delivery_id.encode("ascii")).hexdigest()
        payload_hash = hashlib.sha256(payload).hexdigest()
        try:
            # Connections are per attempt; avoid shared mutable cursor state.
            with closing(sqlite3.connect(self.path, timeout=1.0, isolation_level=None)) as conn:
                conn.execute("PRAGMA busy_timeout = 1000")
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(SCHEMA)
                existing = conn.execute(
                    "SELECT payload_sha256 FROM deliveries WHERE delivery_hash = ?",
                    (delivery_hash,),
                ).fetchone()
                if existing is not None:
                    conn.execute("COMMIT")
                    return False
                conn.execute(
                    "INSERT INTO deliveries(delivery_hash, payload_sha256) VALUES (?, ?)",
                    (delivery_hash, payload_hash),
                )
                conn.execute("COMMIT")
                return True
        except sqlite3.Error as exc:
            raise ReplayStoreUnavailable("durable reservation failed closed") from exc
