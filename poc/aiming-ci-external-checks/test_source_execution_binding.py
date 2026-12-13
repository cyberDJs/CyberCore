"""Synthetic sequencing regression tests: all successes remain HOLD."""
from __future__ import annotations

import importlib.util
import pathlib
import sys
import unittest
from types import SimpleNamespace as Record

p = pathlib.Path(__file__).with_name("source_execution_binding.py")
spec = importlib.util.spec_from_file_location("source_execution_binding", p)
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

SHA = "bad7cce0e1c5faacf2981025fac1ca165ac6dc87"
IMAGE = "sha256:" + "a" * 64
BASE = "feat/aiming-trusted-controller-candidate-20261213"


def source(**_):
    return Record(verdict="HOLD", head_sha=SHA, pr_number=193,
                  repository_id=1293457471, base_ref=BASE)


def local(**_):
    return Record(verdict="HOLD", source_sha=SHA, image_id=IMAGE,
                  profile="poc-unittest", exit_code=0, removed=True,
                  log_sha256="b" * 64)


class BindingTests(unittest.TestCase):
    def invoke(self, remote_gate=source, local_controller=local, **updates):
        opts = dict(pr_number=193, expected_sha=SHA, expected_base=BASE,
                    checkout=pathlib.Path("/synthetic/checkout"),
                    workspace=pathlib.Path("/synthetic"),
                    image_id=IMAGE, remote_gate=remote_gate,
                    local_controller=local_controller)
        opts.update(updates)
        return mod.run_with_source_gate(**opts)

    def test_order_and_hold(self):
        calls = []
        def gate(**args):
            calls.append("remote")
            return source(**args)
        def run(**args):
            calls.append("local")
            return local(**args)
        result = self.invoke(remote_gate=gate, local_controller=run)
        self.assertEqual(calls, ["remote", "local", "remote"])
        self.assertEqual(result.verdict, "HOLD")

    def test_wrong_expected_sha(self):
        with self.assertRaisesRegex(mod.BindingHold, "invalid_sha"):
            self.invoke(expected_sha="main")

    def test_wrong_base(self):
        with self.assertRaisesRegex(mod.BindingHold, "base_not_allowlisted"):
            self.invoke(expected_base="main")

    def test_wrong_pr(self):
        with self.assertRaisesRegex(mod.BindingHold, "invalid_pr"):
            self.invoke(pr_number=False)

    def test_failed_preflight_cannot_execute(self):
        calls = []
        def gate(**_):
            raise RuntimeError("no response")
        def run(**_):
            calls.append(True)
        with self.assertRaisesRegex(mod.BindingHold, "preflight_unavailable_or_rejected"):
            self.invoke(remote_gate=gate, local_controller=run)
        self.assertEqual(calls, [])

    def test_forged_preflight_verdict(self):
        def gate(**_):
            return Record(**{**vars(source()), "verdict": "PASS"})
        with self.assertRaisesRegex(mod.BindingHold, "preflight_claims_mismatch"):
            self.invoke(remote_gate=gate)

    def test_wrong_repository_id(self):
        def gate(**_):
            return Record(**{**vars(source()), "repository_id": 1})
        with self.assertRaisesRegex(mod.BindingHold, "preflight_claims_mismatch"):
            self.invoke(remote_gate=gate)

    def test_remote_moves_during_execution(self):
        count = [0]
        def gate(**_):
            count[0] += 1
            if count[0] == 2:
                return Record(**{**vars(source()), "head_sha": "f" * 40})
            return source()
        with self.assertRaisesRegex(mod.BindingHold, "postflight_claims_mismatch"):
            self.invoke(remote_gate=gate)
        self.assertEqual(count[0], 2)

    def test_postflight_unavailable(self):
        count = [0]
        def gate(**_):
            count[0] += 1
            if count[0] == 2:
                raise RuntimeError("rate limited")
            return source()
        with self.assertRaisesRegex(mod.BindingHold, "postflight_unavailable_or_rejected"):
            self.invoke(remote_gate=gate)

    def test_local_execution_error(self):
        def run(**_):
            raise RuntimeError("Docker unreachable")
        with self.assertRaisesRegex(mod.BindingHold, "local_execution_unavailable_or_rejected"):
            self.invoke(local_controller=run)

    def test_local_nonzero(self):
        def run(**_):
            return Record(**{**vars(local()), "exit_code": 1})
        with self.assertRaisesRegex(mod.BindingHold, "local_observation_failed"):
            self.invoke(local_controller=run)

    def test_local_wrong_image(self):
        def run(**_):
            return Record(**{**vars(local()), "image_id": "sha256:" + "f" * 64})
        with self.assertRaisesRegex(mod.BindingHold, "local_observation_failed"):
            self.invoke(local_controller=run)

    def test_local_unremoved(self):
        def run(**_):
            return Record(**{**vars(local()), "removed": False})
        with self.assertRaisesRegex(mod.BindingHold, "local_observation_failed"):
            self.invoke(local_controller=run)

    def test_forged_pass(self):
        def run(**_):
            return Record(**{**vars(local()), "verdict": "PASS"})
        with self.assertRaisesRegex(mod.BindingHold, "local_observation_failed"):
            self.invoke(local_controller=run)

    def test_invalid_log_hash(self):
        def run(**_):
            return Record(**{**vars(local()), "log_sha256": "abc"})
        with self.assertRaisesRegex(mod.BindingHold, "local_log_digest_invalid"):
            self.invoke(local_controller=run)


if __name__ == "__main__":
    unittest.main()
