"""Synthetic-only Ed25519 receipt tests; generated ephemeral test keys only."""

import hashlib
import json
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signed_receipt_preflight import DOMAIN, canonical_bytes, verify_receipt

HEAD = "a" * 40
IMAGE = "sha256:" + "b" * 64
DELIVERY = "c" * 64
TOKEN = "d" * 64
RUN = "operator-run-0001"
LOG = b"114 tests passed; synthetic no production job\n"


class SignedReceiptTests(unittest.TestCase):
    def setUp(self):
        self.private = Ed25519PrivateKey.generate()
        self.public = self.private.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self.receipt = {
            "domain": DOMAIN,
            "repository": "cyberDJs/CyberCore",
            "head_sha": HEAD,
            "image_id": IMAGE,
            "profile": "poc-unittest",
            "delivery_hash": DELIVERY,
            "claim_token_hash": TOKEN,
            "attempt": 1,
            "run_id": RUN,
            "log_sha256": hashlib.sha256(LOG).hexdigest(),
            "exit_code": 0,
            "local_decision": "LOCAL_SUCCESS_NOT_ATTESTED",
        }

    def check(self, data=None, **kw):
        raw = canonical_bytes(self.receipt if data is None else data)
        signature = self.private.sign(DOMAIN.encode() + b"\x00" + raw)
        args = {
            "receipt_bytes": raw,
            "signature": signature,
            "pinned_public_key": self.public,
            "log_bytes": LOG,
            "expected_repository": "cyberDJs/CyberCore",
            "expected_head": HEAD,
            "expected_image": IMAGE,
            "expected_delivery_hash": DELIVERY,
            "expected_claim_token_hash": TOKEN,
            "expected_attempt": 1,
            "expected_run_id": RUN,
        }
        args.update(kw)
        return verify_receipt(**args)

    def test_valid_signature_only_hold(self):
        res = self.check()
        self.assertEqual(res.verdict, "HOLD")
        self.assertIn("requires_independent_attestation", res.reason)

    def test_wrong_pinned_key_rejected(self):
        other = (
            Ed25519PrivateKey.generate()
            .public_key()
            .public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw,
            )
        )
        self.assertEqual(self.check(pinned_public_key=other).reason, "signature_invalid")

    def test_tampered_signature_rejected(self):
        self.assertEqual(self.check(signature=b"\x00" * 64).reason, "signature_invalid")

    def test_tampered_log_rejected(self):
        self.assertEqual(
            self.check(log_bytes=b"other log").reason, "local_result_not_pass_or_log_mismatch"
        )

    def test_wrong_source_policy_rejected(self):
        self.assertEqual(self.check(expected_head="e" * 40).reason, "source_or_lease_mismatch")

    def test_wrong_image_policy_rejected(self):
        self.assertEqual(
            self.check(expected_image="sha256:" + "e" * 64).reason,
            "source_or_lease_mismatch",
        )

    def test_wrong_delivery_policy_rejected(self):
        self.assertEqual(
            self.check(expected_delivery_hash="e" * 64).reason, "source_or_lease_mismatch"
        )

    def test_wrong_claim_binding_rejected(self):
        self.assertEqual(
            self.check(expected_claim_token_hash="e" * 64).reason,
            "source_or_lease_mismatch",
        )

    def test_wrong_run_id_rejected(self):
        self.assertEqual(
            self.check(expected_run_id="operator-run-0002").reason, "source_or_lease_mismatch"
        )

    def test_attempt_binding_rejected(self):
        self.assertEqual(self.check(expected_attempt=2).reason, "source_or_lease_mismatch")

    def test_success_forced_on_failure_rejected(self):
        d = dict(self.receipt, exit_code=1)
        self.assertEqual(self.check(d).reason, "local_result_not_pass_or_log_mismatch")

    def test_forged_decision_rejected(self):
        d = dict(self.receipt, local_decision="PASS")
        self.assertEqual(self.check(d).reason, "local_result_not_pass_or_log_mismatch")

    def test_wrong_domain_rejected(self):
        d = dict(self.receipt, domain="external-checks-v0")
        self.assertEqual(self.check(d).reason, "source_or_lease_mismatch")

    def test_extra_field_rejected(self):
        d = dict(self.receipt, github_status="success")
        self.assertEqual(self.check(d).reason, "noncanonical_or_unknown_fields")

    def test_noncanonical_rejected(self):
        raw = json.dumps(self.receipt).encode()
        sig = self.private.sign(DOMAIN.encode() + b"\x00" + raw)
        self.assertEqual(
            self.check(receipt_bytes=raw, signature=sig).reason, "noncanonical_or_unknown_fields"
        )

    def test_invalid_repo_policy_rejected(self):
        self.assertEqual(
            self.check(expected_repository="attacker/CyberCore").reason,
            "invalid_policy_expectations",
        )

    def test_empty_or_invalid_public_key_rejected(self):
        self.assertEqual(self.check(pinned_public_key=b"").reason, "invalid_input_bounds")

    def test_big_log_rejected(self):
        self.assertEqual(
            self.check(log_bytes=b"x" * (1024 * 1024 + 1)).reason, "invalid_input_bounds"
        )

    def test_bool_attempt_rejected(self):
        d = dict(self.receipt, attempt=True)
        self.assertEqual(self.check(d).reason, "source_or_lease_mismatch")

    def test_invalid_key_claim_context_denied(self):
        self.assertEqual(
            self.check(expected_claim_token_hash="zz").reason, "invalid_policy_expectations"
        )


if __name__ == "__main__":
    unittest.main()
