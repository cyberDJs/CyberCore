"""Synthetic transactional receipt tests; no host Docker or GitHub access."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from isolated_profile_runner import LocalResult
from leased_worker import LeasedOutboxWorker
from local_receipts import ReceiptRejected, finish_local_job
from transactional_outbox import TransactionalOutbox

DELIVERY = "00000000-0000-4000-8000-000000000001"
HEAD = "a" * 40
IMAGE = "sha256:" + "b" * 64
OUTPUT = "c" * 64


class LocalReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "db.sqlite"
        self.store = TransactionalOutbox(self.path)
        self.worker = LeasedOutboxWorker(self.path, max_attempts=3)
        self.store.reserve(
            delivery_id=DELIVERY,
            payload=b"synthetic authenticated event",
            repo_id=123456,
            installation_id=567890,
            head_sha=HEAD,
        )
        self.job = self.worker.claim(now_seconds=100, lease_seconds=20)

    def tearDown(self):
        self.temp.cleanup()

    def result(self, *, code=0, head=HEAD, image=IMAGE, profile="poc-unittest"):
        return LocalResult(
            profile=profile,
            source_sha=head,
            image_id=image,
            exit_code=code,
            output_sha256=OUTPUT,
            decision=(
                "LOCAL_SUCCESS_NOT_ATTESTED"
                if code == 0
                else "LOCAL_FAILURE_NOT_ATTESTED"
            ),
        )

    def finish(self, result=None, **kw):
        args = {
            "database": self.path,
            "job": self.job,
            "result": self.result() if result is None else result,
            "expected_image_id": IMAGE,
            "now_seconds": 101,
        }
        args.update(kw)
        return finish_local_job(**args)

    def test_local_success_still_hold(self):
        self.assertEqual(self.finish().verdict, "HOLD")
        self.assertEqual(self.worker.counts()["done"], 1)
        self.assertEqual(len(self.store.pending()), 0)
        with sqlite3.connect(self.path) as conn:
            receipt = conn.execute(
                "SELECT source_sha, image_id, local_decision "
                "FROM local_execution_receipts"
            ).fetchone()
        self.assertEqual(receipt, (HEAD, IMAGE, "LOCAL_SUCCESS_NOT_ATTESTED"))

    def test_same_token_replay_cannot_ack_twice(self):
        self.assertEqual(self.finish().verdict, "HOLD")
        self.assertEqual(self.finish().verdict, "REJECT")
        self.assertEqual(self.worker.counts()["done"], 1)

    def test_expired_token_cannot_ack(self):
        self.assertEqual(self.finish(now_seconds=120).verdict, "REJECT")
        self.assertEqual(self.worker.counts()["leased"], 1)
        self.assertEqual(len(self.store.pending()), 1)

    def test_wrong_head_refused_without_mutation(self):
        with self.assertRaises(ReceiptRejected):
            self.finish(self.result(head="d" * 40))
        self.assertEqual(self.worker.counts()["leased"], 1)

    def test_wrong_image_refused_without_mutation(self):
        with self.assertRaises(ReceiptRejected):
            self.finish(self.result(image="sha256:" + "d" * 64))
        self.assertEqual(self.worker.counts()["leased"], 1)

    def test_wrong_profile_refused(self):
        with self.assertRaises(ReceiptRejected):
            self.finish(self.result(profile="quality"))
        self.assertEqual(len(self.store.pending()), 1)

    def test_failure_does_not_store_success_or_ack(self):
        self.assertEqual(self.finish(self.result(code=1)).verdict, "HOLD")
        self.assertEqual(self.worker.counts()["pending"], 1)
        self.assertEqual(len(self.store.pending()), 1)
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM local_execution_receipts").fetchone()[0],
                0,
            )

    def test_retry_after_nonzero_then_success(self):
        self.finish(self.result(code=1))
        next_job = self.worker.claim(now_seconds=102, lease_seconds=20)
        self.assertEqual(next_job.attempt, 2)
        self.assertEqual(self.finish(job=next_job, now_seconds=103).verdict, "HOLD")
        self.assertEqual(self.worker.counts()["done"], 1)

    def test_max_attempts_dead_letter_no_ack(self):
        for attempt in range(1, 4):
            job = self.job if attempt == 1 else self.worker.claim(
                now_seconds=100 + attempt * 5, lease_seconds=20
            )
            self.finish(self.result(code=2), job=job, now_seconds=101 + attempt * 5)
        self.assertEqual(self.worker.counts()["dead"], 1)
        self.assertEqual(len(self.store.pending()), 1)

    def test_simulated_crash_rolls_back_both(self):
        with self.assertRaises(RuntimeError):
            self.finish(interrupt_before_commit=True)
        self.assertEqual(self.worker.counts()["leased"], 1)
        self.assertEqual(len(self.store.pending()), 1)
        with sqlite3.connect(self.path) as conn:
            exists = conn.execute(
                "SELECT name FROM sqlite_master WHERE name='local_execution_receipts'"
            ).fetchone()
            self.assertIsNone(exists)
        self.assertEqual(self.finish().verdict, "HOLD")

    def test_result_claiming_pass_on_nonzero_denied(self):
        invalid = LocalResult(
            profile="poc-unittest",
            source_sha=HEAD,
            image_id=IMAGE,
            exit_code=1,
            output_sha256=OUTPUT,
            decision="LOCAL_SUCCESS_NOT_ATTESTED",
        )
        with self.assertRaises(ReceiptRejected):
            self.finish(invalid)

    def test_corrupt_database_fail_closed(self):
        self.path.write_bytes(b"corrupted")
        with self.assertRaises(ReceiptRejected):
            self.finish()

    def test_refuse_nonhex_output_digest(self):
        res = self.result()
        invalid = LocalResult(
            profile=res.profile,
            source_sha=res.source_sha,
            image_id=res.image_id,
            exit_code=res.exit_code,
            output_sha256="bogus",
            decision=res.decision,
        )
        with self.assertRaises(ReceiptRejected):
            self.finish(invalid)

    def test_no_trust_attestation_or_github_credentials_in_receipt(self):
        self.finish()
        with sqlite3.connect(self.path) as conn:
            columns = {
                x[1]
                for x in conn.execute(
                    "PRAGMA table_info(local_execution_receipts)"
                ).fetchall()
            }
        self.assertNotIn("signed_attestation", columns)
        self.assertNotIn("github_token", columns)
        self.assertNotIn("check_status", columns)


if __name__ == "__main__":
    unittest.main()
