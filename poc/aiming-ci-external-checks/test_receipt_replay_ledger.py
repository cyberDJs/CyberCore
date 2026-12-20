"""Synthetic-only replay ledger tests using ephemeral Ed25519 keys."""

import hashlib
import sqlite3
from contextlib import closing
import tempfile
import threading
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from receipt_replay_ledger import consume_verified_local_receipt
from signed_receipt_preflight import DOMAIN, canonical_bytes

SHA = "a" * 40
IMAGE = "sha256:" + "b" * 64
DELIVERY = "c" * 64
TOKEN = "d" * 64
LOG = b"synthetic stdout only; no real runner\n"


class ReplayLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "singleuse.db"
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )

    def tearDown(self):
        self.temp.cleanup()

    def args(self, run_id="operator-run-0001", attempt=1, **overrides):
        receipt = {
            "domain": DOMAIN,
            "repository": "cyberDJs/CyberCore",
            "head_sha": SHA,
            "image_id": IMAGE,
            "profile": "poc-unittest",
            "delivery_hash": DELIVERY,
            "claim_token_hash": TOKEN,
            "attempt": attempt,
            "run_id": run_id,
            "log_sha256": hashlib.sha256(LOG).hexdigest(),
            "exit_code": 0,
            "local_decision": "LOCAL_SUCCESS_NOT_ATTESTED",
        }
        raw = canonical_bytes(receipt)
        sign = self.key.sign(DOMAIN.encode() + b"\x00" + raw)
        args = {
            "database": self.path,
            "receipt_bytes": raw,
            "signature": sign,
            "pinned_public_key": self.public,
            "log_bytes": LOG,
            "expected_repository": "cyberDJs/CyberCore",
            "expected_head": SHA,
            "expected_image": IMAGE,
            "expected_delivery_hash": DELIVERY,
            "expected_claim_token_hash": TOKEN,
            "expected_attempt": attempt,
            "expected_run_id": run_id,
        }
        args.update(overrides)
        return args

    def test_valid_first_use_is_still_hold(self):
        result = consume_verified_local_receipt(**self.args())
        self.assertEqual(result.verdict, "HOLD")
        self.assertEqual(result.reason, "signed_consistency_consumed_still_not_attested")
        with closing(sqlite3.connect(self.path)) as db, db:
            row = db.execute(
                "SELECT run_id,delivery_hash,attempt FROM consumed_local_receipts"
            ).fetchone()
        self.assertEqual(row, ("operator-run-0001", DELIVERY, 1))

    def test_replay_exact_signature_rejected(self):
        arguments = self.args()
        self.assertEqual(consume_verified_local_receipt(**arguments).verdict, "HOLD")
        self.assertEqual(
            consume_verified_local_receipt(**arguments).reason,
            "receipt_replayed_or_attempt_reused",
        )

    def test_reuse_same_delivery_attempt_new_run_rejected(self):
        self.assertEqual(consume_verified_local_receipt(**self.args()).verdict, "HOLD")
        result = consume_verified_local_receipt(**self.args(run_id="operator-run-0002"))
        self.assertEqual(result.verdict, "REJECT")

    def test_reuse_run_id_with_different_attempt_rejected(self):
        self.assertEqual(consume_verified_local_receipt(**self.args()).verdict, "HOLD")
        result = consume_verified_local_receipt(**self.args(attempt=2))
        self.assertEqual(result.verdict, "REJECT")

    def test_different_attempt_and_run_accepted_only_as_hold(self):
        self.assertEqual(consume_verified_local_receipt(**self.args()).verdict, "HOLD")
        result = consume_verified_local_receipt(**self.args(run_id="operator-run-0002", attempt=2))
        self.assertEqual(result.verdict, "HOLD")
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM consumed_local_receipts").fetchone()[0], 2
            )

    def test_wrong_public_key_denied_without_row(self):
        wrong = (
            Ed25519PrivateKey.generate()
            .public_key()
            .public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw,
            )
        )
        self.assertEqual(
            consume_verified_local_receipt(**self.args(pinned_public_key=wrong)).verdict,
            "REJECT",
        )
        self.assertFalse(self.path.exists())

    def test_tampered_log_denied_without_row(self):
        self.assertEqual(
            consume_verified_local_receipt(**self.args(log_bytes=b"evil")).verdict,
            "REJECT",
        )
        self.assertFalse(self.path.exists())

    def test_wrong_sha_denied_without_row(self):
        self.assertEqual(
            consume_verified_local_receipt(**self.args(expected_head="e" * 40)).verdict,
            "REJECT",
        )
        self.assertFalse(self.path.exists())

    def test_wrong_lease_hash_denied_without_row(self):
        self.assertEqual(
            consume_verified_local_receipt(**self.args(expected_claim_token_hash="e" * 64)).verdict,
            "REJECT",
        )
        self.assertFalse(self.path.exists())

    def test_simulated_crash_does_not_consume(self):
        with self.assertRaises(RuntimeError):
            consume_verified_local_receipt(**self.args(simulate_crash=True))
        self.assertEqual(consume_verified_local_receipt(**self.args()).verdict, "HOLD")
        self.assertEqual(consume_verified_local_receipt(**self.args()).verdict, "REJECT")

    def test_corrupted_database_fail_closed(self):
        self.path.write_bytes(b"not sqlite database")
        self.assertEqual(consume_verified_local_receipt(**self.args()).verdict, "REJECT")

    def test_non_absolute_database_rejected(self):
        self.assertEqual(
            consume_verified_local_receipt(**self.args(database=Path("relative.db"))).verdict,
            "REJECT",
        )

    def test_concurrent_exact_same_run_consumed_at_most_once(self):
        outcomes = []
        gate = threading.Barrier(6)
        args = self.args()

        def run_one():
            gate.wait()
            outcomes.append(consume_verified_local_receipt(**args).verdict)

        threads = [threading.Thread(target=run_one) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)
        self.assertEqual(outcomes.count("HOLD"), 1)
        self.assertEqual(outcomes.count("REJECT"), 5)


if __name__ == "__main__":
    unittest.main()
