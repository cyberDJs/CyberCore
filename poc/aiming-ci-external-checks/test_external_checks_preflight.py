"""Synthetic-only tests for non-publishing candidate evidence validator."""

import unittest

from external_checks_preflight import ALLOWED_TOOLS, REQUIRED_CONTEXTS, inspect

HEAD = "a" * 40
REPO = "cyberDJs/CyberCore"


def records():
    return [
        {
            "schema": "aiming-ci-evidence-v1",
            "repository": REPO,
            "head_sha": HEAD,
            "context": context,
            "result": "PASS",
            "started_at": "2026-12-12T10:00:00Z",
            "completed_at": "2026-12-12T10:00:10Z",
            "runner_id": "isolated-test-runner",
            "artifact_sha256": "b" * 64,
            "tool": ALLOWED_TOOLS[context][0],
            "profile": ALLOWED_TOOLS[context][1],
        }
        for context in sorted(REQUIRED_CONTEXTS)
    ]


class EvidenceTests(unittest.TestCase):
    def assert_hold(self, altered, expected=None):
        output = inspect(altered, repo=REPO, expected_head=HEAD)
        self.assertEqual(output.decision, "HOLD")
        if expected is not None:
            self.assertTrue(any(expected in e for e in output.errors), output.errors)

    def test_candidate_not_success(self):
        self.assertEqual(
            inspect(records(), repo=REPO, expected_head=HEAD).decision,
            "REQUIRES_INDEPENDENT_ATTESTATION",
        )

    def test_missing_codeql(self):
        self.assert_hold(
            [r for r in records() if r["context"] != "codeql"],
            "missing_required_contexts",
        )

    def test_wrong_head(self):
        rows = records()
        rows[0]["head_sha"] = "c" * 40
        self.assert_hold(rows, "source_mismatch")

    def test_wrong_repository(self):
        rows = records()
        rows[0]["repository"] = "attacker/other"
        self.assert_hold(rows, "source_mismatch")

    def test_fake_codeql_tool(self):
        rows = records()
        next(r for r in rows if r["context"] == "codeql")["tool"] = "bandit"
        self.assert_hold(rows, "tool_profile_mismatch")

    def test_duplicate_check(self):
        rows = records()
        rows.append(rows[0].copy())
        self.assert_hold(rows, "duplicate_context")

    def test_failure_does_not_pass(self):
        rows = records()
        rows[0]["result"] = "SKIPPED"
        self.assert_hold(rows, "not_pass")

    def test_invalid_digest(self):
        rows = records()
        rows[0]["artifact_sha256"] = "xx"
        self.assert_hold(rows, "digest_invalid")

    def test_invalid_time(self):
        rows = records()
        rows[0]["completed_at"] = "2026-12-12T09:00:00Z"
        self.assert_hold(rows, "timestamp_invalid")

    def test_extra_field(self):
        rows = records()
        rows[0]["secret"] = "not-a-real-credential"
        self.assert_hold(rows, "unexpected_or_missing_fields")

    def test_invalid_head_input(self):
        self.assertEqual(
            inspect(records(), repo=REPO, expected_head="abc").decision, "HOLD"
        )

    def test_untrusted_string(self):
        self.assertEqual(
            inspect("PASS", repo=REPO, expected_head=HEAD).decision, "HOLD"
        )


if __name__ == "__main__":
    unittest.main()
