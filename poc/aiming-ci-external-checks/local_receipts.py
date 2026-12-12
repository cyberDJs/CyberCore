"""Atomic local execution receipt + worker acknowledgment (simulation only).

This only stores *untrusted local evidence*. It cannot attest sandbox execution,
authorize a job, contact GitHub, or publish a green CI result.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from isolated_profile_runner import LocalResult
from leased_worker import LeasedJob

HEX64 = re.compile(r"[a-f0-9]{64}\Z")
IMAGE = re.compile(r"sha256:[a-f0-9]{64}\Z")
PROFILE = "poc-unittest"
RECEIPTS = """
CREATE TABLE IF NOT EXISTS local_execution_receipts (
    delivery_hash TEXT PRIMARY KEY NOT NULL,
    attempt INTEGER NOT NULL,
    source_sha TEXT NOT NULL,
    image_id TEXT NOT NULL,
    profile TEXT NOT NULL,
    exit_code INTEGER NOT NULL,
    output_sha256 TEXT NOT NULL,
    local_decision TEXT NOT NULL,
    stored_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
"""


class ReceiptRejected(RuntimeError):
    """No authoritative local processing receipt was committed."""


@dataclass(frozen=True)
class LocalReceiptDecision:
    verdict: str
    reason: str


def finish_local_job(
    *,
    database: Path,
    job: LeasedJob,
    result: LocalResult,
    expected_image_id: str,
    now_seconds: int,
    max_attempts: int = 3,
    interrupt_before_commit: bool = False,
) -> LocalReceiptDecision:
    """Atomically store local result and settle queue; NEVER authorize CI status.

    Only called by a separately trusted operator/controller in the future.
    A malicious runner can forge LocalResult; authentication/attestation is
    explicitly not provided here.
    """
    if not isinstance(database, Path) or not database.is_absolute():
        raise ReceiptRejected("invalid durable database")
    if type(now_seconds) is not int or now_seconds < 0:
        raise ReceiptRejected("invalid clock")
    if type(max_attempts) is not int or not 1 <= max_attempts <= 20:
        raise ReceiptRejected("invalid retry policy")
    if not isinstance(job, LeasedJob) or not isinstance(result, LocalResult):
        raise ReceiptRejected("invalid receipt types")
    if (
        HEX64.fullmatch(job.delivery_hash) is None
        or HEX64.fullmatch(job.claim_token) is None
        or IMAGE.fullmatch(expected_image_id) is None
        or result.image_id != expected_image_id
        or result.source_sha != job.head_sha
        or result.profile != PROFILE
        or HEX64.fullmatch(result.output_sha256) is None
        or type(result.exit_code) is not int
        or not -255 <= result.exit_code <= 255
        or result.decision != (
            "LOCAL_SUCCESS_NOT_ATTESTED"
            if result.exit_code == 0
            else "LOCAL_FAILURE_NOT_ATTESTED"
        )
    ):
        raise ReceiptRejected("result does not match leased source and profile")
    try:
        with closing(sqlite3.connect(database, isolation_level=None, timeout=1)) as conn:
            conn.execute("PRAGMA busy_timeout=1000")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("BEGIN IMMEDIATE")
            try:
                # The worker must have initialized the claims table and
                # authenticated itself; do not generate or repair claims here.
                lease = conn.execute(
                    "SELECT attempt FROM worker_claims WHERE delivery_hash=? "
                    "AND claim_token=? AND state='leased' AND lease_until > ?",
                    (job.delivery_hash, job.claim_token, now_seconds),
                ).fetchone()
                source = conn.execute(
                    "SELECT head_sha, state FROM ingress_outbox "
                    "WHERE delivery_hash=?",
                    (job.delivery_hash,),
                ).fetchone()
                if (
                    lease is None
                    or lease[0] != job.attempt
                    or source is None
                    or source != (job.head_sha, "pending")
                ):
                    conn.execute("ROLLBACK")
                    return LocalReceiptDecision("REJECT", "stale_or_wrong_lease")
                conn.execute(RECEIPTS)
                # A failed attempt can be retried, but preserve each attempt
                # independently in future versions; v1 stores only final local
                # outcome on success. Never call this signed provenance.
                success = result.exit_code == 0
                if success:
                    conn.execute(
                        "INSERT INTO local_execution_receipts "
                        "(delivery_hash, attempt, source_sha, image_id, profile, "
                        "exit_code, output_sha256, local_decision) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            job.delivery_hash,
                            job.attempt,
                            result.source_sha,
                            result.image_id,
                            result.profile,
                            result.exit_code,
                            result.output_sha256,
                            result.decision,
                        ),
                    )
                state = "done" if success else (
                    "dead" if job.attempt >= max_attempts else "pending"
                )
                conn.execute(
                    "UPDATE worker_claims SET state=?, claim_token=NULL, "
                    "lease_until=NULL, completed_utc=?, last_failure=? "
                    "WHERE delivery_hash=?",
                    (
                        state,
                        now_seconds if success else None,
                        None if success else "local_runner_nonzero",
                        job.delivery_hash,
                    ),
                )
                if success:
                    conn.execute(
                        "UPDATE ingress_outbox SET state='acknowledged', "
                        "acknowledged_utc=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                        "WHERE delivery_hash=?",
                        (job.delivery_hash,),
                    )
                if interrupt_before_commit:
                    raise RuntimeError("synthetic crash before receipt commit")
                conn.execute("COMMIT")
                return LocalReceiptDecision(
                    "HOLD", "locally_processed_without_trusted_attestation"
                )
            except BaseException:
                conn.execute("ROLLBACK")
                raise
    except sqlite3.Error as exc:
        raise ReceiptRejected("receipt database failed closed") from exc
