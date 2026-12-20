"""Synthetic isolated tests: leases, recovery, fencing, retries, dead letters."""

import concurrent.futures
import tempfile
import unittest
from pathlib import Path

from leased_worker import LeasedOutboxWorker, WorkerStoreUnavailable
from transactional_outbox import TransactionalOutbox

DELIVERY = "00000000-0000-4000-8000-000000000001"
HEAD = "a" * 40


class LeasedWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "outbox.sqlite"
        self.outbox = TransactionalOutbox(self.path)
        self.worker = LeasedOutboxWorker(self.path, max_attempts=3)

    def tearDown(self):
        self.temp.cleanup()

    def enqueue(self, delivery=DELIVERY):
        receipt = self.outbox.reserve(
            delivery_id=delivery,
            payload=b"synthetic authenticated event",
            repo_id=123456,
            installation_id=567890,
            head_sha=HEAD,
        )
        self.assertTrue(receipt.accepted)

    def test_empty_queue(self):
        self.assertIsNone(self.worker.claim(now_seconds=100))

    def test_claim_has_source_identity_but_not_approval(self):
        self.enqueue()
        job = self.worker.claim(now_seconds=100)
        self.assertEqual((job.repo_id, job.installation_id), (123456, 567890))
        self.assertEqual(job.head_sha, HEAD)
        self.assertEqual(job.attempt, 1)
        self.assertNotIn("success", job.__dict__)

    def test_no_duplicate_during_active_lease(self):
        self.enqueue()
        job = self.worker.claim(now_seconds=100)
        self.assertIsNone(self.worker.claim(now_seconds=101))
        self.assertEqual(self.worker.counts()["leased"], 1)
        self.assertTrue(job.claim_token)

    def test_success_acknowledges_delivery_atomically(self):
        self.enqueue()
        job = self.worker.claim(now_seconds=100)
        self.assertTrue(
            self.worker.complete(
                delivery_hash=job.delivery_hash,
                claim_token=job.claim_token,
                now_seconds=101,
                success=True,
            )
        )
        self.assertEqual(self.worker.counts()["done"], 1)
        self.assertEqual(len(self.outbox.pending()), 0)
        self.assertIsNone(self.worker.claim(now_seconds=200))

    def test_wrong_token_fails_closed(self):
        self.enqueue()
        job = self.worker.claim(now_seconds=100)
        self.assertFalse(
            self.worker.complete(
                delivery_hash=job.delivery_hash,
                claim_token="0" * 64,
                now_seconds=101,
                success=True,
            )
        )
        self.assertEqual(len(self.outbox.pending()), 1)

    def test_expired_lease_recovered_after_restart(self):
        self.enqueue()
        old = self.worker.claim(now_seconds=100, lease_seconds=5)
        recovered = LeasedOutboxWorker(self.path).claim(now_seconds=105, lease_seconds=10)
        self.assertEqual(recovered.delivery_hash, old.delivery_hash)
        self.assertEqual(recovered.attempt, 2)
        self.assertNotEqual(recovered.claim_token, old.claim_token)
        self.assertFalse(
            self.worker.complete(
                delivery_hash=old.delivery_hash,
                claim_token=old.claim_token,
                now_seconds=106,
                success=True,
            )
        )
        self.assertTrue(
            self.worker.complete(
                delivery_hash=recovered.delivery_hash,
                claim_token=recovered.claim_token,
                now_seconds=106,
                success=True,
            )
        )

    def test_expired_token_cannot_ack_without_reclaim(self):
        self.enqueue()
        job = self.worker.claim(now_seconds=100, lease_seconds=3)
        self.assertFalse(
            self.worker.complete(
                delivery_hash=job.delivery_hash,
                claim_token=job.claim_token,
                now_seconds=103,
                success=True,
            )
        )
        self.assertEqual(len(self.outbox.pending()), 1)

    def test_failure_returns_pending_retry(self):
        self.enqueue()
        job = self.worker.claim(now_seconds=100)
        self.assertTrue(
            self.worker.complete(
                delivery_hash=job.delivery_hash,
                claim_token=job.claim_token,
                now_seconds=101,
                success=False,
            )
        )
        self.assertEqual(self.worker.counts()["pending"], 1)
        next_job = self.worker.claim(now_seconds=102)
        self.assertEqual(next_job.attempt, 2)

    def test_three_failures_dead_letter(self):
        self.enqueue()
        for attempt in (1, 2, 3):
            job = self.worker.claim(now_seconds=attempt * 100)
            self.assertEqual(job.attempt, attempt)
            self.assertTrue(
                self.worker.complete(
                    delivery_hash=job.delivery_hash,
                    claim_token=job.claim_token,
                    now_seconds=attempt * 100 + 1,
                    success=False,
                )
            )
        self.assertEqual(self.worker.counts()["dead"], 1)
        self.assertIsNone(self.worker.claim(now_seconds=1000))
        self.assertEqual(len(self.outbox.pending()), 1)

    def test_three_expired_leases_dead_letter(self):
        self.enqueue()
        for attempt in (1, 2, 3):
            job = self.worker.claim(now_seconds=attempt * 100, lease_seconds=10)
            self.assertEqual(job.attempt, attempt)
        self.assertIsNone(self.worker.claim(now_seconds=310))
        self.assertEqual(self.worker.counts()["dead"], 1)

    def test_concurrent_claim_only_one_wins(self):
        self.enqueue()

        def work(_):
            return self.worker.claim(now_seconds=100)

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            jobs = list(pool.map(work, range(8)))
        self.assertEqual(sum(j is not None for j in jobs), 1)
        self.assertEqual(self.worker.counts()["leased"], 1)

    def test_no_cross_job_ack(self):
        self.enqueue()
        self.enqueue("00000000-0000-4000-8000-000000000002")
        first = self.worker.claim(now_seconds=100)
        second = self.worker.claim(now_seconds=101)
        self.assertFalse(
            self.worker.complete(
                delivery_hash=second.delivery_hash,
                claim_token=first.claim_token,
                now_seconds=102,
                success=True,
            )
        )
        self.assertEqual(self.worker.counts()["leased"], 2)

    def test_corrupt_database_fails_closed(self):
        self.path.write_bytes(b"broken")
        with self.assertRaises(WorkerStoreUnavailable):
            self.worker.claim(now_seconds=100)

    def test_invalid_claim_input(self):
        with self.assertRaises(ValueError):
            self.worker.claim(now_seconds=-1)
        with self.assertRaises(ValueError):
            self.worker.claim(now_seconds=100, lease_seconds=0)
        with self.assertRaises(ValueError):
            self.worker.claim(now_seconds=100.5)

    def test_invalid_completion_input(self):
        with self.assertRaises(ValueError):
            self.worker.complete(
                delivery_hash="bad",
                claim_token="0" * 64,
                now_seconds=100,
                success=True,
            )
        with self.assertRaises(ValueError):
            self.worker.complete(
                delivery_hash="a" * 64,
                claim_token="bad",
                now_seconds=100,
                success=True,
            )

    def test_acknowledged_outbox_never_requeued_if_worker_ledger_missing(self):
        self.enqueue()
        # Simulate legacy acknowledgement or restoration with no claims table.
        import sqlite3
        from contextlib import closing

        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE ingress_outbox SET state='acknowledged' WHERE state='pending'")
        self.assertIsNone(self.worker.claim(now_seconds=100))
        self.assertEqual(self.worker.counts(), {})

    def test_reservation_survives_without_worker(self):
        self.enqueue()
        self.assertEqual(len(self.outbox.pending()), 1)
        self.assertEqual(self.worker.counts()["pending"], 1)


if __name__ == "__main__":
    unittest.main()
