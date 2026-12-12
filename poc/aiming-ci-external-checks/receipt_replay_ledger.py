"""Atomic single-use ledger for signed local receipts (experimental HOLD-only).

Verifies a detached operator-key signature and exact expected job identity,
then records its consumption in SQLite. This does NOT establish execution
provenance, authorize publishing Checks, or handle production credentials.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from signed_receipt_preflight import verify_receipt

DDL = """
CREATE TABLE IF NOT EXISTS consumed_local_receipts (
    run_id TEXT PRIMARY KEY NOT NULL,
    delivery_hash TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    signed_receipt_sha256 TEXT NOT NULL,
    log_sha256 TEXT NOT NULL,
    recorded_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    UNIQUE(delivery_hash, attempt)
);
"""


@dataclass(frozen=True)
class ReplayLedgerDecision:
    verdict: str
    reason: str


def consume_verified_local_receipt(
    *,
    database: Path,
    receipt_bytes: bytes,
    signature: bytes,
    pinned_public_key: bytes,
    log_bytes: bytes,
    expected_repository: str,
    expected_head: str,
    expected_image: str,
    expected_delivery_hash: str,
    expected_claim_token_hash: str,
    expected_attempt: int,
    expected_run_id: str,
    simulate_crash: bool = False,
) -> ReplayLedgerDecision:
    """Atomic and single-use; valid data returns HOLD, never PUBLISH_ALLOWED.

    Database and signer custody must be enforced by an external trusted
    operator. This module cannot tell whether the signer witnessed execution.
    """
    if not isinstance(database, Path) or not database.is_absolute():
        return ReplayLedgerDecision("REJECT", "invalid_database_path")
    preflight = verify_receipt(
        receipt_bytes=receipt_bytes,
        signature=signature,
        pinned_public_key=pinned_public_key,
        log_bytes=log_bytes,
        expected_repository=expected_repository,
        expected_head=expected_head,
        expected_image=expected_image,
        expected_delivery_hash=expected_delivery_hash,
        expected_claim_token_hash=expected_claim_token_hash,
        expected_attempt=expected_attempt,
        expected_run_id=expected_run_id,
    )
    if preflight.verdict != "HOLD":
        return ReplayLedgerDecision("REJECT", "signature_or_source_preflight_denied")
    try:
        # Receipt is already checked for canonical schema, but still must
        # only be parsed after signature verification.
        receipt = json.loads(receipt_bytes)
        with closing(sqlite3.connect(database, isolation_level=None, timeout=1)) as db:
            db.execute("PRAGMA busy_timeout=1000")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute(DDL)
                found = db.execute(
                    "SELECT run_id FROM consumed_local_receipts "
                    "WHERE run_id=? OR (delivery_hash=? AND attempt=?)",
                    (expected_run_id, expected_delivery_hash, expected_attempt),
                ).fetchone()
                if found is not None:
                    db.execute("ROLLBACK")
                    return ReplayLedgerDecision("REJECT", "receipt_replayed_or_attempt_reused")
                db.execute(
                    "INSERT INTO consumed_local_receipts "
                    "(run_id,delivery_hash,attempt,signed_receipt_sha256,log_sha256) "
                    "VALUES (?,?,?,?,?)",
                    (
                        expected_run_id,
                        receipt["delivery_hash"],
                        receipt["attempt"],
                        hashlib.sha256(receipt_bytes + signature).hexdigest(),
                        hashlib.sha256(log_bytes).hexdigest(),
                    ),
                )
                if simulate_crash:
                    raise RuntimeError("synthetic interrupt before commit")
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
    except (sqlite3.Error, OSError):
        return ReplayLedgerDecision("REJECT", "durable_ledger_unavailable")
    return ReplayLedgerDecision("HOLD", "signed_consistency_consumed_still_not_attested")
