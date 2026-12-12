"""Synthetic no-cost transition tests: never bypass required checks."""

import unittest

from free_ci_cutover_contract import (
    EXTERNAL_REQUIRED,
    LEGACY_REQUIRED,
    inspect_cutover,
    plan_nonpassing_check,
)

HEAD = "a" * 40


class FreeCICutoverTests(unittest.TestCase):
    def inspect(self, **changes):
        args = {
            "repository": "cyberDJs/CyberCore",
            "branch": "main",
            "ruleset_name": "main-branch-protection",
            "enforcement": "active",
            "current_required": set(LEGACY_REQUIRED),
            "candidate_required": set(EXTERNAL_REQUIRED),
            "exact_head": HEAD,
        }
        args.update(changes)
        return inspect_cutover(**args)

    def test_baseline_never_authorizes_change(self):
        outcome = self.inspect()
        self.assertEqual(outcome.verdict, "HOLD")
        self.assertIn("missing_independent_attestation", outcome.reasons)
        self.assertEqual(len(outcome.candidate_contexts), 7)

    def test_even_claimed_all_gates_still_requires_separate_approval(self):
        outcome = self.inspect(
            independently_attested=True,
            reviewer_approved=True,
            independent_codeql_disposition=True,
            disposable_repo_e2e=True,
        )
        self.assertEqual(outcome.verdict, "HOLD")
        self.assertEqual(outcome.reasons, ("requires_separate_operator_rule_change_approval",))

    def test_legacy_and_candidate_context_names_never_overlap(self):
        self.assertFalse(LEGACY_REQUIRED & EXTERNAL_REQUIRED)

    def test_all_python_versions_represented(self):
        self.assertTrue(
            {
                "aiming/tests-py311",
                "aiming/tests-py312",
                "aiming/tests-py313",
                "aiming/tests-py314",
            }
            <= EXTERNAL_REQUIRED
        )

    def test_wrong_repository_denied(self):
        self.assertIn("wrong_repo_or_branch", self.inspect(repository="attacker/CyberCore").reasons)

    def test_wrong_branch_denied(self):
        self.assertIn("wrong_repo_or_branch", self.inspect(branch="dev").reasons)

    def test_relaxed_ruleset_denied(self):
        self.assertIn(
            "ruleset_not_active_or_not_expected", self.inspect(enforcement="disabled").reasons
        )

    def test_wrong_ruleset_denied(self):
        self.assertIn(
            "ruleset_not_active_or_not_expected", self.inspect(ruleset_name="temporary").reasons
        )

    def test_missing_legacy_required_context_denied(self):
        previous = set(LEGACY_REQUIRED)
        previous.remove("codeql")
        self.assertIn(
            "legacy_requirements_mismatch", self.inspect(current_required=previous).reasons
        )

    def test_extra_legacy_check_denied_pending_reconciliation(self):
        previous = set(LEGACY_REQUIRED)
        previous.add("unplanned")
        self.assertIn(
            "legacy_requirements_mismatch", self.inspect(current_required=previous).reasons
        )

    def test_candidate_missing_quality_denied(self):
        candidate = set(EXTERNAL_REQUIRED)
        candidate.remove("aiming/quality")
        self.assertIn(
            "incomplete_external_requirements", self.inspect(candidate_required=candidate).reasons
        )

    def test_candidates_cannot_pretend_to_be_old_contexts(self):
        self.assertIn(
            "incomplete_external_requirements",
            self.inspect(candidate_required=set(LEGACY_REQUIRED)).reasons,
        )

    def test_bad_head_denied(self):
        self.assertIn("invalid_exact_head", self.inspect(exact_head="123").reasons)

    def test_neither_approval_claim_can_override_missing_codeql(self):
        result = self.inspect(
            reviewer_approved=True,
            independently_attested=True,
            disposable_repo_e2e=True,
        )
        self.assertIn("codeql_disposition_pending", result.reasons)

    def test_dryrun_check_is_explicitly_nonpassing(self):
        body = plan_nonpassing_check(
            head_sha=HEAD, context="aiming/quality", reason="no trusted verifier"
        )
        self.assertEqual(body["conclusion"], "action_required")
        self.assertEqual(body["status"], "completed")
        self.assertNotEqual(body["conclusion"], "success")

    def test_dryrun_check_refuses_legacy_name(self):
        with self.assertRaises(ValueError):
            plan_nonpassing_check(head_sha=HEAD, context="quality", reason="deny")

    def test_dryrun_check_refuses_unknown_context(self):
        with self.assertRaises(ValueError):
            plan_nonpassing_check(head_sha=HEAD, context="aiming/new", reason="deny")

    def test_dryrun_check_refuses_bad_commit(self):
        with self.assertRaises(ValueError):
            plan_nonpassing_check(head_sha="latest", context="aiming/quality", reason="deny")

    def test_dryrun_check_refuses_empty_reason(self):
        with self.assertRaises(ValueError):
            plan_nonpassing_check(head_sha=HEAD, context="aiming/quality", reason="")


if __name__ == "__main__":
    unittest.main()
