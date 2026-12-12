"""Synthetic negative tests for the operator-controlled Docker profile executor."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from isolated_profile_runner import RunnerBlocked, run_profile

HEAD = "a" * 40
IMAGE = "sha256:" + "b" * 64


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp.name)
        self.checkout = self.workspace / "checkout"
        self.checkout.mkdir()
        (self.checkout / ".git").mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def call(self, **kw):
        args = {
            "checkout": self.checkout,
            "approved_workspace": self.workspace,
            "expected_sha": HEAD,
            "image_id": IMAGE,
            "profile": "poc-unittest",
        }
        args.update(kw)
        return run_profile(**args)

    def test_bad_sha(self):
        with self.assertRaises(RunnerBlocked):
            self.call(expected_sha="not-a-sha")

    def test_bad_image(self):
        with self.assertRaises(RunnerBlocked):
            self.call(image_id="latest")

    def test_unknown_profile(self):
        with self.assertRaises(RunnerBlocked):
            self.call(profile="bash")

    def test_bad_timeout(self):
        with self.assertRaises(RunnerBlocked):
            self.call(timeout_seconds=0)

    def test_checkout_not_under_approved_workspace(self):
        with self.assertRaises(RunnerBlocked):
            self.call(approved_workspace=self.checkout)

    def test_missing_git_directory(self):
        (self.checkout / ".git").rmdir()
        with self.assertRaises(RunnerBlocked):
            self.call()

    def test_dirty_git_checkout_rejected_before_docker(self):
        def fake(args, timeout):
            if "rev-parse" in args:
                return result(0, HEAD.encode() + b"\n")
            return result(0, b" M tracked.txt")

        with patch("isolated_profile_runner._call", side_effect=fake) as called:
            with self.assertRaises(RunnerBlocked):
                self.call()
            self.assertEqual(called.call_count, 2)

    def test_wrong_head_rejected_before_docker(self):
        def fake(args, timeout):
            if "rev-parse" in args:
                return result(0, ("c" * 40).encode())
            return result(0, b"")

        with patch("isolated_profile_runner._call", side_effect=fake) as called:
            with self.assertRaises(RunnerBlocked):
                self.call()
            self.assertEqual(called.call_count, 2)

    def test_image_mismatch_rejected(self):
        outputs = [
            result(0, HEAD.encode()),
            result(0, b""),
            result(0, ("sha256:" + "c" * 64).encode()),
        ]
        with patch("isolated_profile_runner._call", side_effect=outputs):
            with self.assertRaises(RunnerBlocked):
                self.call()

    def test_success_is_not_attested_or_check_run(self):
        outputs = [
            result(0, HEAD.encode()),
            result(0, b""),
            result(0, IMAGE.encode()),
            result(0, b"all tests passed"),
            result(0, b""),
        ]
        with patch("isolated_profile_runner._call", side_effect=outputs) as called:
            outcome = self.call()
            self.assertEqual(outcome.decision, "LOCAL_SUCCESS_NOT_ATTESTED")
            self.assertEqual(outcome.exit_code, 0)
            cmd = called.call_args_list[3].args[0]
            self.assertEqual(cmd[:2], ["docker", "run"])
            self.assertIn("--network", cmd)
            self.assertIn("none", cmd)
            self.assertIn("--read-only", cmd)
            self.assertNotIn("/var/run/docker.sock", " ".join(cmd))
            self.assertIn("readonly", " ".join(cmd))

    def test_failure_does_not_get_success(self):
        outputs = [
            result(0, HEAD.encode()),
            result(0, b""),
            result(0, IMAGE.encode()),
            result(1, b"", b"tests failed"),
            result(0, b""),
        ]
        with patch("isolated_profile_runner._call", side_effect=outputs):
            outcome = self.call()
            self.assertEqual(outcome.decision, "LOCAL_FAILURE_NOT_ATTESTED")

    def test_post_run_source_change_blocks_result(self):
        outputs = [
            result(0, HEAD.encode()),
            result(0, b""),
            result(0, IMAGE.encode()),
            result(0, b"passed"),
            result(0, b" M source.py"),
        ]
        with patch("isolated_profile_runner._call", side_effect=outputs):
            with self.assertRaises(RunnerBlocked):
                self.call()


def result(code, stdout=b"", stderr=b""):
    import subprocess

    return subprocess.CompletedProcess(args=[], returncode=code, stdout=stdout, stderr=stderr)


if __name__ == "__main__":
    unittest.main()
