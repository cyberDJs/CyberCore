"""Negative-only hash-chain checkpoint candidate tests; no signer/witness."""
import importlib.util
import pathlib
import sys
import unittest

p = pathlib.Path(__file__).with_name("evidence_anchor_candidate.py")
spec = importlib.util.spec_from_file_location("evidence_anchor_candidate", p)
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

RECEIPT = b'{"synthetic":true}'
SIGNATURE = b"\x01" * 64
RUN = "operator-run-0001"


class AnchorCandidateTests(unittest.TestCase):
    def invoke(self, **overrides):
        params = dict(pinned_sequence=0, pinned_tip=mod.GENESIS_TIP,
                      receipt_bytes=RECEIPT, signature=SIGNATURE, run_id=RUN)
        params.update(overrides)
        return mod.propose_next_anchor(**params)

    def test_first_candidate_is_hold(self):
        value = self.invoke()
        self.assertEqual(value.verdict, "HOLD")
        self.assertEqual(value.next_sequence, 1)
        self.assertRegex(value.next_tip, "^[0-9a-f]{64}$")

    def test_chain_second_step_is_hold(self):
        first = self.invoke()
        second = self.invoke(pinned_sequence=first.next_sequence,
                             pinned_tip=first.next_tip, run_id="operator-run-0002")
        self.assertEqual(second.verdict, "HOLD")
        self.assertEqual(second.next_sequence, 2)
        self.assertNotEqual(second.next_tip, first.next_tip)

    def test_deterministic_proposal(self):
        self.assertEqual(self.invoke(), self.invoke())

    def test_different_signatures_change_tip(self):
        self.assertNotEqual(self.invoke().next_tip,
                            self.invoke(signature=b"\x02" * 64).next_tip)

    def test_different_receipts_change_tip(self):
        self.assertNotEqual(self.invoke().next_tip,
                            self.invoke(receipt_bytes=b"changed").next_tip)

    def test_different_run_id_changes_tip(self):
        self.assertNotEqual(self.invoke().next_tip,
                            self.invoke(run_id="operator-run-0002").next_tip)

    def test_wrong_genesis_rejected(self):
        self.assertEqual(self.invoke(pinned_tip="a"*64).reason, "genesis_mismatch")

    def test_invalid_sequence_rejected(self):
        for value in (True, -1, mod.MAX_SEQUENCE, 0.1):
            with self.subTest(value=value):
                self.assertEqual(self.invoke(pinned_sequence=value).verdict, "REJECT")

    def test_invalid_tip_rejected(self):
        for value in (None, "z"*64, "a"*63, "A"*64):
            with self.subTest(value=value):
                self.assertEqual(self.invoke(pinned_tip=value).verdict, "REJECT")

    def test_invalid_signature_rejected(self):
        for value in (b"", b"x"*63, b"x"*65):
            with self.subTest(length=len(value)):
                self.assertEqual(self.invoke(signature=value).verdict, "REJECT")

    def test_invalid_receipt_rejected(self):
        for value in (b"", b"x"*8193, "not bytes"):
            with self.subTest(value=str(value)[:15]):
                self.assertEqual(self.invoke(receipt_bytes=value).verdict, "REJECT")

    def test_invalid_run_id_rejected(self):
        for value in ("", "A"*10, "a"*7, "a"*64+"b", None):
            with self.subTest(value=value):
                self.assertEqual(self.invoke(run_id=value).verdict, "REJECT")


if __name__ == "__main__":
    unittest.main()
