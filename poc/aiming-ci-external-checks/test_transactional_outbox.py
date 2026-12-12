"""Synthetic crash and concurrent intake tests; no dispatch or GitHub calls."""

import concurrent.futures
import hashlib
import hmac
import json
import tempfile
import unittest
from pathlib import Path

from transactional_ingress import accept_to_outbox
from transactional_outbox import OutboxUnavailable, TransactionalOutbox

SECRET = b"synthetic-webhook-test-only-" + b"z" * 24
DELIVERY = "00000000-0000-4000-8000-000000000001"
HEAD = "a" * 40


def event():
    return {
        "action": "synchronize",
        "repository": {"id": 123456, "full_name": "cyberDJs/CyberCore"},
        "installation": {"id": 567890},
        "pull_request": {"head": {"sha": HEAD}, "base": {"ref": "main"}},
    }


class OutboxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "outbox.sqlite"

    def tearDown(self):
        self.temp.cleanup()

    def store(self):
        return TransactionalOutbox(self.path)

    def reserve(self, **kw):
        args = {
            "delivery_id": DELIVERY,
            "payload": b"synthetic event bytes",
            "repo_id": 123456,
            "installation_id": 567890,
            "head_sha": HEAD,
        }
        args.update(kw)
        return self.store().reserve(**args)

    def intake(self, value=None, **kw):
        payload = json.dumps(event() if value is None else value, sort_keys=True).encode()
        args = {
            "payload": payload,
            "signature": "sha256=" + hmac.new(SECRET, payload, hashlib.sha256).hexdigest(),
            "delivery_id": DELIVERY,
            "event_type": "pull_request",
            "secret": SECRET,
            "expected_repository_id": 123456,
            "expected_installation_id": 567890,
            "expected_repository_name": "cyberDJs/CyberCore",
            "outbox": self.store(),
        }
        args.update(kw)
        return accept_to_outbox(**args)

    def test_atomic_accept_and_pending(self):
        self.assertTrue(self.reserve().accepted)
        pending = self.store().pending()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].head_sha, HEAD)

    def test_no_plaintext_event_in_database(self):
        self.reserve()
        data = self.path.read_bytes()
        self.assertNotIn(b"synthetic event bytes", data)
        self.assertNotIn(DELIVERY.encode(), data)

    def test_restart_pending_survives(self):
        self.reserve()
        self.assertEqual(len(TransactionalOutbox(self.path).pending()), 1)
        self.assertFalse(
            TransactionalOutbox(self.path)
            .reserve(
                delivery_id=DELIVERY,
                payload=b"synthetic event bytes",
                repo_id=123456,
                installation_id=567890,
                head_sha=HEAD,
            )
            .accepted
        )

    def test_rollback_simulated_crash_does_not_consume_delivery(self):
        with self.assertRaises(RuntimeError):
            self.reserve(simulate_crash_before_commit=True)
        self.assertEqual(len(self.store().pending()), 0)
        self.assertTrue(self.reserve().accepted)
        self.assertEqual(len(self.store().pending()), 1)

    def test_concurrent_only_one_pending(self):
        def work(_):
            return self.reserve().accepted

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            wins = list(pool.map(work, range(8)))
        self.assertEqual(wins.count(True), 1)
        self.assertEqual(wins.count(False), 7)
        self.assertEqual(len(self.store().pending()), 1)

    def test_wrong_payload_same_delivery_no_second_task(self):
        self.reserve()
        self.assertFalse(self.reserve(payload=b"changed").accepted)
        self.assertEqual(len(self.store().pending()), 1)

    def test_corrupt_database_fails_closed(self):
        self.path.write_bytes(b"bad sqlite file")
        with self.assertRaises(OutboxUnavailable):
            self.reserve()

    def test_missing_parent_fails_closed(self):
        self.path = self.path.parent / "missing" / "db.sqlite"
        with self.assertRaises(OutboxUnavailable):
            self.reserve()

    def test_bad_head_rejected_without_database(self):
        with self.assertRaises(ValueError):
            self.reserve(head_sha="invalid")
        self.assertFalse(self.path.exists())

    def test_bad_identifiers_rejected(self):
        with self.assertRaises(ValueError):
            self.reserve(repo_id=True)
        with self.assertRaises(ValueError):
            self.reserve(installation_id=-1)

    def test_valid_signed_intake_still_hold(self):
        self.assertEqual(self.intake().verdict, "HOLD")
        self.assertEqual(len(self.store().pending()), 1)

    def test_bad_signature_does_not_enqueue(self):
        self.assertEqual(self.intake(signature="sha256=" + "0" * 64).verdict, "REJECT")
        self.assertFalse(self.path.exists())

    def test_wrong_repo_does_not_enqueue(self):
        altered = event()
        altered["repository"]["id"] = 20
        self.assertEqual(self.intake(altered).verdict, "REJECT")
        self.assertFalse(self.path.exists())

    def test_duplicate_signed_intake_rejected(self):
        self.assertEqual(self.intake().verdict, "HOLD")
        self.assertEqual(self.intake().reason, "delivery_replay")
        self.assertEqual(len(self.store().pending()), 1)

    def test_corrupt_store_signed_intake_denied(self):
        self.path.write_bytes(b"corrupted")
        self.assertEqual(self.intake().reason, "outbox_unavailable")


if __name__ == "__main__":
    unittest.main()
