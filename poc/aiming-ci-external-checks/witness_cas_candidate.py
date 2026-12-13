"""Local atomic witness-store *candidate*: consistency only, NOT remote witness.

Never trust this database and its anchor on the same host for rollback
resistance. A separate immutable external witness and offline root are required.
No signing, credentials, production setup, or status publication.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from evidence_anchor_candidate import AnchorDecision, GENESIS_TIP, HEX64

DDL = """
CREATE TABLE IF NOT EXISTS candidate_anchor (
 sequence INTEGER PRIMARY KEY NOT NULL CHECK(sequence > 0),
 prior_tip TEXT NOT NULL,
 tip TEXT NOT NULL UNIQUE,
 run_id TEXT NOT NULL UNIQUE,
 created_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
"""
# DDL intentionally forbids mutation within regular API only; SQLite file itself
# is NOT tamper-proof and superuser/file owner can rewrite its history.


@dataclass(frozen=True)
class WitnessDecision:
    verdict: str
    reason: str
    sequence: int | None = None
    tip: str | None = None


def append_if_current(*, database: Path, expected_sequence: int,
                      expected_tip: str, candidate: AnchorDecision,
                      run_id: str) -> WitnessDecision:
    """Atomic compare-and-swap on previous tip and sequence.

    All outcomes remain HOLD or REJECT. Use only in trusted test environments;
    a real external append-only witness must independently enforce monotonicity.
    """
    reject = lambda why: WitnessDecision("REJECT", why)
    if not isinstance(database, Path) or not database.is_absolute():
        return reject("invalid_database_path")
    if type(expected_sequence) is not int or expected_sequence < 0:
        return reject("invalid_sequence")
    if type(expected_tip) is not str or HEX64.fullmatch(expected_tip) is None:
        return reject("invalid_tip")
    if expected_sequence == 0 and expected_tip != GENESIS_TIP:
        return reject("wrong_genesis")
    if (not isinstance(candidate, AnchorDecision)
            or candidate.verdict != "HOLD"
            or candidate.reason != "candidate_checkpoint_requires_external_witness"
            or candidate.next_sequence != expected_sequence + 1
            or type(candidate.next_tip) is not str
            or HEX64.fullmatch(candidate.next_tip) is None):
        return reject("invalid_candidate")
    if (type(run_id) is not str or len(run_id) > 64 or len(run_id) < 8
            or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in run_id)):
        return reject("invalid_run_id")

    try:
        # The parent directory must exist and be managed by the operator.
        with closing(sqlite3.connect(database, isolation_level=None, timeout=2)) as db:
            db.execute("PRAGMA busy_timeout=2000")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute(DDL)
                row = db.execute(
                    "SELECT sequence,tip FROM candidate_anchor ORDER BY sequence DESC LIMIT 1"
                ).fetchone()
                actual_sequence, actual_tip = row if row else (0, GENESIS_TIP)
                if (actual_sequence != expected_sequence or actual_tip != expected_tip):
                    db.execute("ROLLBACK")
                    return reject("stale_or_forked_anchor")
                seen = db.execute("SELECT 1 FROM candidate_anchor WHERE run_id=?", (run_id,)).fetchone()
                if seen:
                    db.execute("ROLLBACK")
                    return reject("run_id_replayed")
                db.execute(
                    "INSERT INTO candidate_anchor(sequence,prior_tip,tip,run_id) VALUES(?,?,?,?)",
                    (candidate.next_sequence, expected_tip, candidate.next_tip, run_id),
                )
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
    except (sqlite3.Error, OSError):
        return reject("witness_store_unavailable")
    return WitnessDecision(
        verdict="HOLD", reason="local_cas_committed_not_external_witness",
        sequence=candidate.next_sequence, tip=candidate.next_tip,
    )
