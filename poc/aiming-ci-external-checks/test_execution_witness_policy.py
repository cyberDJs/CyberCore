"""Negative-only observation-contract tests, no host execution."""
import hashlib
import unittest
from dataclasses import replace

from execution_witness_policy import OperatorObservation, verify_operator_observation

SHA = "a" * 40
IMAGE = "sha256:" + "b" * 64
LOG = b"synthetic stdout; not evidence of executing a container\n"


class OperatorWitnessTests(unittest.TestCase):
    def setUp(self):
        self.observed = OperatorObservation(
            source_sha_before=SHA,
            source_sha_after=SHA,
            image_id_before=IMAGE,
            image_id_after=IMAGE,
            command_profile="poc-unittest",
            docker_exit_code=0,
            docker_ended=True,
            reached_output_limit=False,
            timed_out=False,
            checkout_clean_before=True,
            checkout_clean_after=True,
            detached_head=True,
            no_network=True,
            no_host_credentials=True,
            nonroot=True,
            read_only_source=True,
            sandbox_container_removed=True,
            captured_log_sha256=hashlib.sha256(LOG).hexdigest(),
        )

    def decide(self, observation=None, **kw):
        args = {
            "observed": self.observed if observation is None else observation,
            "expected_sha": SHA,
            "expected_image_id": IMAGE,
            "expected_profile": "poc-unittest",
            "captured_log": LOG,
        }
        args.update(kw)
        return verify_operator_observation(**args)

    def test_perfect_claim_is_only_hold(self):
        r = self.decide()
        self.assertEqual(r.verdict, "HOLD")
        self.assertIn("requires_independent_witness_identity", r.reasons)

    def test_bad_expected_commit_rejected(self):
        self.assertEqual(self.decide(expected_sha="main").verdict, "REJECT")

    def test_bad_image_id_rejected(self):
        self.assertEqual(self.decide(expected_image_id="latest").verdict, "REJECT")

    def test_unallowlisted_profile_rejected(self):
        self.assertEqual(self.decide(expected_profile="shell").verdict, "REJECT")

    def test_source_before_changed_rejected(self):
        self.assertEqual(
            self.decide(replace(self.observed, source_sha_before="c" * 40)).verdict,
            "REJECT",
        )

    def test_source_after_changed_rejected(self):
        self.assertEqual(
            self.decide(replace(self.observed, source_sha_after="c" * 40)).verdict,
            "REJECT",
        )

    def test_image_after_changed_rejected(self):
        self.assertEqual(
            self.decide(replace(self.observed, image_id_after="sha256:" + "c" * 64)).verdict,
            "REJECT",
        )

    def test_image_before_changed_rejected(self):
        self.assertEqual(
            self.decide(replace(self.observed, image_id_before="sha256:" + "c" * 64)).verdict,
            "REJECT",
        )

    def test_failed_execution_rejected(self):
        self.assertEqual(
            self.decide(replace(self.observed, docker_exit_code=1)).verdict,
            "REJECT",
        )

    def test_forged_bool_exit_code_rejected(self):
        self.assertEqual(
            self.decide(replace(self.observed, docker_exit_code=False)).verdict,
            "REJECT",
        )

    def test_timeout_rejected(self):
        self.assertEqual(self.decide(replace(self.observed, timed_out=True)).verdict, "REJECT")

    def test_aborted_execution_rejected(self):
        self.assertEqual(
            self.decide(replace(self.observed, docker_ended=False)).verdict, "REJECT"
        )

    def test_output_truncation_rejected(self):
        self.assertEqual(
            self.decide(replace(self.observed, reached_output_limit=True)).verdict,
            "REJECT",
        )

    def test_changed_log_rejected(self):
        self.assertEqual(self.decide(captured_log=b"forged").verdict, "REJECT")

    def test_oversize_log_rejected(self):
        self.assertEqual(self.decide(captured_log=b"x" * (1048576 + 1)).verdict, "REJECT")

    def test_mismatch_digest_rejected(self):
        self.assertEqual(
            self.decide(replace(self.observed, captured_log_sha256="c" * 64)).verdict,
            "REJECT",
        )

    def test_incomplete_sandbox_guards_rejected(self):
        guards = [
            "checkout_clean_before",
            "checkout_clean_after",
            "detached_head",
            "no_network",
            "no_host_credentials",
            "nonroot",
            "read_only_source",
            "sandbox_container_removed",
        ]
        for guard in guards:
            with self.subTest(guard=guard):
                bad = replace(self.observed, **{guard: False})
                self.assertEqual(self.decide(bad).verdict, "REJECT")
                self.assertIn("sandbox_gate_failed_" + guard, self.decide(bad).reasons)

    def test_wrong_profile_observation_rejected(self):
        self.assertEqual(
            self.decide(replace(self.observed, command_profile="arbitrary-code")).verdict,
            "REJECT",
        )


if __name__ == "__main__":
    unittest.main()
