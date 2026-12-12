"""Negative/positive synthetic tests only."""
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from policy import Assertion, Request, evaluate

NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)

def fixture(actor="human:johnny-test"):
    a = Assertion(actor, "synthetic-trusted-ingress", "iam-test", "human", True,
                  NOW + timedelta(minutes=10), True)
    return Request(a, "ssh-cert.issue", "staging", "sandbox:local", "test-revision", True)

class PolicyTests(unittest.TestCase):
    def test_johnny(self):
        self.assertEqual(evaluate(fixture(), NOW), "ALLOW_SYNTHETIC_ONLY")
    def test_eimy(self):
        self.assertEqual(evaluate(fixture("human:eimy-test"), NOW), "ALLOW_SYNTHETIC_ONLY")
    def test_unknown_actor(self):
        self.assertEqual(evaluate(fixture("human:unknown"), NOW), "DENY_SCOPE")
    def test_forged_actor(self):
        r = fixture()
        self.assertEqual(evaluate(replace(r, actor=replace(r.actor, ingress_verified=False)), NOW), "DENY_UNVERIFIED")
    def test_expired(self):
        r = fixture()
        self.assertEqual(evaluate(replace(r, actor=replace(r.actor, expires_at=NOW)), NOW), "DENY_EXPIRED")
    def test_wrong_audience(self):
        r = fixture()
        self.assertEqual(evaluate(replace(r, actor=replace(r.actor, audience="other")), NOW), "DENY_ASSERTION")
    def test_missing_mfa(self):
        r = fixture()
        self.assertEqual(evaluate(replace(r, actor=replace(r.actor, mfa=False)), NOW), "DENY_MFA")
    def test_missing_approval(self):
        self.assertEqual(evaluate(replace(fixture(), independent_human_approval=False), NOW), "DENY_APPROVAL")
    def test_production_denied(self):
        self.assertEqual(evaluate(replace(fixture(), environment="production"), NOW), "DENY_SCOPE")
    def test_non_sandbox_denied(self):
        self.assertEqual(evaluate(replace(fixture(), target="vps:production"), NOW), "DENY_TARGET")
    def test_workload_not_human(self):
        r = fixture()
        a = replace(r.actor, subject="workload:aiming-ci-test", kind="workload", mfa=False)
        self.assertEqual(evaluate(replace(r, actor=a), NOW), "DENY_SCOPE")
        self.assertEqual(evaluate(replace(r, actor=a, operation="test.execute", environment="sandbox"), NOW), "ALLOW_SYNTHETIC_ONLY")

if __name__ == "__main__":
    unittest.main()
