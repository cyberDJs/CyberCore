"""Synthetic-only signed GitHub event negatives. No external calls."""

import hashlib
import hmac
import json
import unittest

from webhook_preflight import inspect_event

SECRET = b"synthetic-webhook-test-only-" + b"z" * 24
REPO_ID = 123456
INSTALL_ID = 567890
DELIVERY = "00000000-0000-4000-8000-000000000001"
HEAD = "a" * 40


def body():
    return {
        "action": "synchronize",
        "repository": {"id": REPO_ID, "full_name": "cyberDJs/CyberCore"},
        "installation": {"id": INSTALL_ID},
        "pull_request": {
            "head": {"sha": HEAD},
            "base": {"ref": "main"},
        },
    }


def signed(payload):
    return "sha256=" + hmac.new(SECRET, payload, hashlib.sha256).hexdigest()


def inspect(value=None, **changes):
    payload = json.dumps(body() if value is None else value, sort_keys=True).encode()
    args = {
        "payload": payload,
        "signature": signed(payload),
        "delivery_id": DELIVERY,
        "event_type": "pull_request",
        "secret": SECRET,
        "expected_repository_id": REPO_ID,
        "expected_installation_id": INSTALL_ID,
        "expected_repository_name": "cyberDJs/CyberCore",
        "seen_delivery_ids": set(),
    }
    args.update(changes)
    return inspect_event(**args)


class WebhookTests(unittest.TestCase):
    def assert_reject(self, value=None, reason=None, **changes):
        decision = inspect(value, **changes)
        self.assertEqual(decision.verdict, "REJECT")
        if reason:
            self.assertEqual(decision.reason, reason)

    def test_synthetic_valid_signed_event_never_grants_publish(self):
        decision = inspect()
        self.assertEqual(decision.verdict, "HOLD")
        self.assertEqual(decision.head_sha, HEAD)

    def test_invalid_mac(self):
        self.assert_reject(signature="sha256=" + "0" * 64, reason="signature_invalid")

    def test_invalid_signature_format(self):
        self.assert_reject(signature="sha1=" + "0" * 40, reason="signature_format")

    def test_wrong_event(self):
        self.assert_reject(event_type="push", reason="event_type")

    def test_wrong_repo_id(self):
        value = body()
        value["repository"]["id"] = 42
        self.assert_reject(value, reason="source_identity")

    def test_wrong_repository_name(self):
        value = body()
        value["repository"]["full_name"] = "attacker/CyberCore"
        self.assert_reject(value, reason="source_identity")

    def test_wrong_installation(self):
        value = body()
        value["installation"]["id"] = 123
        self.assert_reject(value, reason="source_identity")

    def test_invalid_head(self):
        value = body()
        value["pull_request"]["head"]["sha"] = "not-a-sha"
        self.assert_reject(value, reason="head_invalid")

    def test_wrong_base(self):
        value = body()
        value["pull_request"]["base"]["ref"] = "unstable"
        self.assert_reject(value, reason="base_denied")

    def test_action_denied(self):
        value = body()
        value["action"] = "closed"
        self.assert_reject(value, reason="action_denied")

    def test_short_secret_rejected(self):
        self.assert_reject(secret=b"too-short", reason="missing_webhook_key")

    def test_oversized_payload(self):
        self.assert_reject(payload=b"x" * (1024 * 1024 + 1), reason="payload_size")

    def test_replay_denied(self):
        seen = set()
        self.assertEqual(inspect(seen_delivery_ids=seen).verdict, "HOLD")
        self.assert_reject(seen_delivery_ids=seen, reason="delivery_replay")

    def test_invalid_delivery_id(self):
        self.assert_reject(delivery_id="bad/\n", reason="delivery_invalid")

    def test_unauthenticated_json_never_parsed_as_grant(self):
        value = body()
        value["action"] = "opened"
        self.assert_reject(value, signature="sha256=" + "1" * 64, reason="signature_invalid")


if __name__ == "__main__":
    unittest.main()
