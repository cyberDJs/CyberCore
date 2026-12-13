"""Synthetic Ed25519 evidence/ledger admission: never publishes success."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from dataclasses import replace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signed_evidence_admission import admit_signed_candidate
from signed_receipt_preflight import DOMAIN, canonical_bytes

SHA = "a" * 40
IMAGE = "sha256:" + "b" * 64
DELIVERY = "c" * 64
CLAIM = "d" * 64
LOG = b"synthetic bounded log, no real Docker execution\n"


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.database = Path(self.temp.name) / "ledger.sqlite"
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )

    def args(self):
        receipt = {
            "domain": DOMAIN,
            "repository": "cyberDJs/CyberCore",
            "head_sha": SHA,
            "image_id": IMAGE,
            "profile": "poc-unittest",
            "delivery_hash": DELIVERY,
            "claim_token_hash": CLAIM,
            "attempt": 1,
            "run_id": "operator-run-0001",
            "log_sha256": hashlib.sha256(LOG).hexdigest(),
            "exit_code": 0,
            "local_decision": "LOCAL_SUCCESS_NOT_ATTESTED",
        }
        raw = canonical_bytes(receipt)
        return {
            "observed": SimpleNamespace(
                verdict="HOLD", source_sha=SHA, image_id=IMAGE,
                profile="poc-unittest", output_digest=hashlib.sha256(LOG).hexdigest()
            ),
            "database": self.database,
            "receipt_bytes": raw,
            "signature": self.key.sign(DOMAIN.encode() + b"\x00" + raw),
            "pinned_public_key": self.public,
            "log_bytes": LOG,
            "expected_head": SHA,
            "expected_image": IMAGE,
            "expected_delivery_hash": DELIVERY,
            "expected_claim_token_hash": CLAIM,
            "expected_attempt": 1,
            "expected_run_id": "operator-run-0001",
        }

    def test_signed_consistency_is_hold_not_pass(self):
        result = admit_signed_candidate(**self.args())
        self.assertEqual(result.verdict, "HOLD")
        self.assertTrue(self.database.exists())

    def test_exact_replay_rejected(self):
        args = self.args()
        self.assertEqual(admit_signed_candidate(**args).verdict, "HOLD")
        self.assertEqual(admit_signed_candidate(**args).verdict, "REJECT")

    def test_observation_sha_mismatch_denied_before_ledger(self):
        args = self.args()
        args["observed"].source_sha = "e" * 40
        self.assertEqual(admit_signed_candidate(**args).verdict, "REJECT")
        self.assertFalse(self.database.exists())

    def test_tampered_log_denied(self):
        args = self.args()
        args["log_bytes"] = b"modified log"
        self.assertEqual(admit_signed_candidate(**args).verdict, "REJECT")
        self.assertFalse(self.database.exists())

    def test_wrong_signer_denied(self):
        args = self.args()
        args["pinned_public_key"] = Ed25519PrivateKey.generate().public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self.assertEqual(admit_signed_candidate(**args).verdict, "REJECT")
        self.assertFalse(self.database.exists())

    def test_claimed_pass_denied(self):
        args = self.args()
        args["observed"].verdict = "PASS"
        self.assertEqual(admit_signed_candidate(**args).verdict, "REJECT")
        self.assertFalse(self.database.exists())


if __name__ == "__main__":
    unittest.main()
