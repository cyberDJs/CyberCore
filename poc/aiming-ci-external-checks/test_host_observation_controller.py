"""Negative-only tests of the trusted host observation candidate (no Docker needed)."""
from __future__ import annotations

import importlib.util
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

MODULE = pathlib.Path(__file__).with_name("host_observation_controller.py")
spec = importlib.util.spec_from_file_location("host_observation_controller", MODULE)
assert spec and spec.loader
import sys
controller = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = controller
spec.loader.exec_module(controller)


class TestPreflight(unittest.TestCase):
    def setUp(self):
        self.sha = "a" * 40
        self.image = "sha256:" + "b" * 64
        self.origin = "https://github.com/cyberDJs/CyberCore.git"

    def call(self, **overrides):
        values = dict(checkout=pathlib.Path("/nonexistent/checkout"),
                      workspace=pathlib.Path("/nonexistent"),
                      expected_sha=self.sha, expected_image=self.image,
                      expected_origin=self.origin)
        values.update(overrides)
        return controller.observe_once(**values)

    def test_bad_sha(self):
        for invalid in ("main", "A"*40, "", "a"*39, "a"*41):
            with self.subTest(value=invalid), self.assertRaisesRegex(
                controller.ControllerHold, "invalid_sha"
            ):
                self.call(expected_sha=invalid)

    def test_bad_image(self):
        for invalid in ("ubuntu:latest", "sha256:"+"z"*64, "sha256:"+"a"*63):
            with self.subTest(value=invalid), self.assertRaisesRegex(
                controller.ControllerHold, "invalid_image"
            ):
                self.call(expected_image=invalid)

    def test_bad_origin(self):
        with self.assertRaisesRegex(controller.ControllerHold, "origin_not_allowlisted"):
            self.call(expected_origin="https://github.com/attacker/repo.git")

    def test_bad_timeout(self):
        for invalid in (False, 0, 601, 1.5):
            with self.subTest(value=invalid), self.assertRaisesRegex(
                controller.ControllerHold, "invalid_timeout"
            ):
                self.call(timeout_seconds=invalid)

    def test_nonexistent_workspace(self):
        with self.assertRaisesRegex(controller.ControllerHold, "path_unavailable"):
            self.call()

    def test_checkout_outside_workspace(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            checkout = pathlib.Path(first)
            workspace = pathlib.Path(second)
            with self.assertRaisesRegex(controller.ControllerHold, "checkout_outside_workspace"):
                self.call(checkout=checkout, workspace=workspace)

    def test_no_worktree_pointer(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = pathlib.Path(directory)
            checkout = workspace / "checkout"
            checkout.mkdir()
            with self.assertRaisesRegex(controller.ControllerHold, "expected_detached_worktree"):
                self.call(checkout=checkout, workspace=workspace)

    def test_remote_docker_forbidden(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = pathlib.Path(directory)
            checkout = workspace / "checkout"
            checkout.mkdir()
            (checkout / ".git").write_text("gitdir: /tmp/synthetic\n")
            with patch.dict("os.environ", {"DOCKER_HOST": "tcp://127.0.0.1:2375"}):
                with self.assertRaisesRegex(controller.ControllerHold, "remote_docker_context_forbidden"):
                    self.call(checkout=checkout, workspace=workspace)

    def test_cleanup_daemon_failure_is_hold(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = pathlib.Path(directory)
            checkout = workspace / "checkout"
            checkout.mkdir()
            (checkout / ".git").write_text("gitdir: /tmp/synthetic\\n")
            def fake_exec(args, *, timeout):
                if args[:3] == ["docker", "container", "ls"]:
                    return controller.subprocess.CompletedProcess(args, 1, b"", b"daemon unavailable")
                if args[:3] == ["docker", "rm", "-f"]:
                    return controller.subprocess.CompletedProcess(args, 1, b"", b"already gone")
                return controller.subprocess.CompletedProcess(args, 0, b"success", b"")
            with patch.object(controller, "_git_verify"), patch.object(
                controller, "_require_output"
            ), patch.object(controller, "_exec", side_effect=fake_exec), patch.object(
                controller, "_exec_bounded", side_effect=fake_exec
            ):
                with self.assertRaisesRegex(controller.ControllerHold, "container_cleanup_unverified"):
                    self.call(checkout=checkout, workspace=workspace)

    def test_clean_success_still_hold(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = pathlib.Path(directory)
            checkout = workspace / "checkout"
            checkout.mkdir()
            (checkout / ".git").write_text("gitdir: /tmp/synthetic\\n")
            def fake_exec(args, *, timeout):
                if args[:3] == ["docker", "container", "ls"]:
                    return controller.subprocess.CompletedProcess(args, 0, b"", b"")
                if args[:3] == ["docker", "rm", "-f"]:
                    return controller.subprocess.CompletedProcess(args, 1, b"", b"already gone")
                return controller.subprocess.CompletedProcess(args, 0, b"success", b"")
            with patch.object(controller, "_git_verify"), patch.object(
                controller, "_require_output"
            ), patch.object(controller, "_exec", side_effect=fake_exec), patch.object(
                controller, "_exec_bounded", side_effect=fake_exec
            ):
                result = self.call(checkout=checkout, workspace=workspace)
                self.assertEqual(result.verdict, "HOLD")
                self.assertTrue(result.removed)

    def test_bounded_capture_rejects_large_stdout(self):
        with self.assertRaisesRegex(controller.ControllerHold, "capture_limit_exceeded"):
            controller._exec_bounded(
                [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'x'*131072)"],
                timeout=5, max_bytes=2048,
            )

    def test_bounded_capture_rejects_large_stderr(self):
        with self.assertRaisesRegex(controller.ControllerHold, "capture_limit_exceeded"):
            controller._exec_bounded(
                [sys.executable, "-c", "import sys; sys.stderr.buffer.write(b'x'*131072)"],
                timeout=5, max_bytes=1024,
            )

    def test_bounded_capture_timeout(self):
        with self.assertRaisesRegex(controller.ControllerHold, "capture_timeout"):
            controller._exec_bounded(
                [sys.executable, "-c", "import time; time.sleep(10)"],
                timeout=1, max_bytes=1024,
            )

    def test_bounded_capture_success_preserves_streams(self):
        result = controller._exec_bounded(
            [sys.executable, "-c",
             "import sys; print('ok'); print('warning', file=sys.stderr)"],
            timeout=5, max_bytes=1024,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), b"ok")
        self.assertEqual(result.stderr.strip(), b"warning")

    def test_bounded_capture_rejects_invalid_limit(self):
        with self.assertRaisesRegex(controller.ControllerHold, "invalid_capture_limit"):
            controller._exec_bounded([sys.executable, "-c", "pass"], timeout=5, max_bytes=0)

    def test_git_mismatch(self):
        result = controller.subprocess.CompletedProcess(["git"], 0, b"wrong\n", b"")
        with patch.object(controller, "_exec", return_value=result):
            with self.assertRaisesRegex(controller.ControllerHold, "preflight_mismatch"):
                controller._require_output(["git", "rev-parse", "HEAD"], b"expected")

    def test_clean_git_requires_detached_head(self):
        sha_ok = controller.subprocess.CompletedProcess(["git"], 0, (self.sha+"\n").encode(), b"")
        with patch.object(controller, "_exec", return_value=sha_ok):
            with self.assertRaisesRegex(controller.ControllerHold, "checkout_not_detached"):
                controller._git_verify(pathlib.Path("/tmp/checkout"), self.sha, self.origin)


if __name__ == "__main__":
    unittest.main()
