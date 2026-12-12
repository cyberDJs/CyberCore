"""End-to-end offline synthetic ingress to SQLite; no network or real secrets."""

import hashlib
import hmac
import json
import tempfile
import unittest
from pathlib import Path

from authenticated_ingress import accept_candidate
from durable_replay import DurableReplayStore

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


class IngressTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "delivery.sqlite"

    def tearDown(self):
        self.temp.cleanup()

    def invoke(self, value=None, **changes):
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
            "replay_store": DurableReplayStore(self.path),
        }
        args.update(changes)
        return accept_candidate(**args)

    def test_signed_new_event_only_hold(self):
        decision = self.invoke()
        self.assertEqual(decision.verdict, "HOLD")
        self.assertEqual(decision.head_sha, HEAD)

    def test_restart_replay_rejected(self):
        self.assertEqual(self.invoke().verdict, "HOLD")
        decision = self.invoke()
        self.assertEqual((decision.verdict, decision.reason), ("REJECT", "delivery_replay"))

    def test_wrong_signature_does_not_consume_delivery(self):
        self.assertEqual(self.invoke(signature="sha256=" + "0" * 64).verdict, "REJECT")
        self.assertFalse(self.path.exists())
        self.assertEqual(self.invoke().verdict, "HOLD")

    def test_wrong_repository_does_not_consume_delivery(self):
        source = event()
        source["repository"]["id"] = 42
        self.assertEqual(self.invoke(source).reason, "source_identity")
        self.assertFalse(self.path.exists())
        self.assertEqual(self.invoke().verdict, "HOLD")

    def test_wrong_installation_does_not_consume_delivery(self):
        source = event()
        source["installation"]["id"] = 42
        self.assertEqual(self.invoke(source).reason, "source_identity")
        self.assertFalse(self.path.exists())

    def test_bad_head_does_not_consume_delivery(self):
        source = event()
        source["pull_request"]["head"]["sha"] = "bad"
        self.assertEqual(self.invoke(source).reason, "head_invalid")
        self.assertFalse(self.path.exists())

    def test_missing_database_parent_rejects(self):
        store = DurableReplayStore(self.path.parent / "missing" / "state.sqlite")
        decision = self.invoke(replay_store=store)
        self.assertEqual(
            (decision.verdict, decision.reason), ("REJECT", "replay_store_unavailable")
        )

    def test_corrupted_database_rejects(self):
        self.path.write_bytes(b"corrupted db")
        decision = self.invoke()
        self.assertEqual(
            (decision.verdict, decision.reason), ("REJECT", "replay_store_unavailable")
        )

    def test_payload_modified_under_same_delivery_rejects_replay(self):
        self.assertEqual(self.invoke().verdict, "HOLD")
        source = event()
        source["action"] = "reopened"
        self.assertEqual(self.invoke(source).reason, "delivery_replay")


if __name__ == "__main__":
    unittest.main()
