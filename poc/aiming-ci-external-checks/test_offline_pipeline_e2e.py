"""Synthetic-only integration of HMAC intake -> outbox -> lease -> local receipt.

There is deliberately NO subprocess execution, GitHub App, production identity,
network access, source fetch, trusted attestation or Check Runs publisher.
"""
import hashlib
import hmac
import json
import tempfile
import unittest
from pathlib import Path

from isolated_profile_runner import LocalResult
from leased_worker import LeasedOutboxWorker
from local_receipts import ReceiptRejected, finish_local_job
from transactional_ingress import accept_to_outbox
from transactional_outbox import TransactionalOutbox

SECRET = b"synthetic-webhook-test-only-" + b"z" * 24
DELIVERY = "00000000-0000-4000-8000-000000000001"
HEAD = "a" * 40
IMAGE = "sha256:" + "b" * 64


def signed_event():
    payload = json.dumps(
        {
            "action": "synchronize",
            "repository": {"id": 123456, "full_name": "cyberDJs/CyberCore"},
            "installation": {"id": 567890},
            "pull_request": {"head": {"sha": HEAD}, "base": {"ref": "main"}},
        },
        sort_keys=True,
    ).encode()
    return payload, "sha256=" + hmac.new(SECRET, payload, hashlib.sha256).hexdigest()


def synthetic_result(code=0, head=HEAD):
    return LocalResult(
        profile="poc-unittest",
        source_sha=head,
        image_id=IMAGE,
        exit_code=code,
        output_sha256=hashlib.sha256(b"synthetic stdout").hexdigest(),
        decision=(
            "LOCAL_SUCCESS_NOT_ATTESTED" if code == 0
            else "LOCAL_FAILURE_NOT_ATTESTED"
        ),
    )


class OfflinePipelineIntegration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "pipeline.sqlite"
        self.worker = LeasedOutboxWorker(self.path, max_attempts=3)

    def tearDown(self):
        self.temp.cleanup()

    def intake(self, signature=None):
        payload, valid_signature = signed_event()
        return accept_to_outbox(
            payload=payload,
            signature=valid_signature if signature is None else signature,
            delivery_id=DELIVERY,
            event_type="pull_request",
            secret=SECRET,
            expected_repository_id=123456,
            expected_installation_id=567890,
            expected_repository_name="cyberDJs/CyberCore",
            outbox=TransactionalOutbox(self.path),
        )

    def settle(self, job, code=0, head=HEAD, **kwargs):
        return finish_local_job(
            database=self.path,
            job=job,
            result=synthetic_result(code, head),
            expected_image_id=IMAGE,
            now_seconds=101 if job.attempt == 1 else 112,
            **kwargs,
        )

    def test_signed_intake_through_local_success_remains_hold(self):
        self.assertEqual(self.intake().verdict, "HOLD")
        job = self.worker.claim(now_seconds=100, lease_seconds=20)
        self.assertEqual(job.head_sha, HEAD)
        self.assertEqual(self.settle(job).verdict, "HOLD")
        self.assertEqual(self.worker.counts()["done"], 1)
        self.assertEqual(TransactionalOutbox(self.path).pending(), ())
        self.assertIsNone(self.worker.claim(now_seconds=200))

    def test_duplicate_delivery_cannot_enqueue_second_job(self):
        self.assertEqual(self.intake().verdict, "HOLD")
        self.assertEqual(self.intake().verdict, "REJECT")
        self.assertEqual(self.worker.counts()["pending"], 1)

    def test_bad_hmac_cannot_enqueue_or_claim(self):
        self.assertEqual(self.intake("sha256=" + "0" * 64).verdict, "REJECT")
        self.assertIsNone(self.worker.claim(now_seconds=100))
        self.assertEqual(self.worker.counts(), {})

    def test_failed_execution_remains_pending_then_retries(self):
        self.assertEqual(self.intake().verdict, "HOLD")
        job = self.worker.claim(now_seconds=100, lease_seconds=20)
        self.assertEqual(self.settle(job, code=1).verdict, "HOLD")
        self.assertEqual(self.worker.counts()["pending"], 1)
        retry = self.worker.claim(now_seconds=110, lease_seconds=20)
        self.assertEqual(retry.attempt, 2)
        self.assertEqual(self.settle(retry).verdict, "HOLD")
        self.assertEqual(self.worker.counts()["done"], 1)

    def test_crash_between_receipt_and_ack_rolls_back(self):
        self.intake()
        job = self.worker.claim(now_seconds=100, lease_seconds=20)
        with self.assertRaises(RuntimeError):
            self.settle(job, interrupt_before_commit=True)
        self.assertEqual(self.worker.counts()["leased"], 1)
        self.assertEqual(len(TransactionalOutbox(self.path).pending()), 1)
        self.assertEqual(self.settle(job).verdict, "HOLD")

    def test_source_spoof_cannot_ack(self):
        self.intake()
        job = self.worker.claim(now_seconds=100, lease_seconds=20)
        with self.assertRaises(ReceiptRejected):
            self.settle(job, head="d" * 40)
        self.assertEqual(self.worker.counts()["leased"], 1)

    def test_stale_worker_after_reclaim_cannot_set_success(self):
        self.intake()
        old = self.worker.claim(now_seconds=100, lease_seconds=5)
        new = self.worker.claim(now_seconds=105, lease_seconds=20)
        self.assertEqual(new.attempt, 2)
        self.assertEqual(
            finish_local_job(
                database=self.path,
                job=old,
                result=synthetic_result(),
                expected_image_id=IMAGE,
                now_seconds=106,
            ).verdict,
            "REJECT",
        )
        self.assertEqual(
            finish_local_job(
                database=self.path,
                job=new,
                result=synthetic_result(),
                expected_image_id=IMAGE,
                now_seconds=106,
            ).verdict,
            "HOLD",
        )
        self.assertEqual(self.worker.counts()["done"], 1)


if __name__ == "__main__":
    unittest.main()
