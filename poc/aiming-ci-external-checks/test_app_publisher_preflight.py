"""Synthetic GitHub App capability checks; never write GitHub Checks."""

import unittest

from app_publisher_preflight import (
    CONTEXTS,
    assess_publisher,
    summarize_org_installations,
)


class AppPublisherTests(unittest.TestCase):
    def baseline(self, **kw):
        opts = {
            "target_repository": "cyberDJs/CyberCore",
            "expected_head": "a" * 40,
            "app_slug": "cyberdjs-aiming-ci",
            "installation_id": 123,
            "installation_repository_ids": frozenset({456}),
            "target_repository_id": 456,
            "checks_permission": "write",
            "has_app_installation_token": True,
            "has_disposable_repo_write_proof": True,
            "has_independent_result_attestation": True,
            "has_explicit_policy_approval": True,
            "proposed_contexts": CONTEXTS,
        }
        opts.update(kw)
        return assess_publisher(**opts)

    def test_even_all_claimed_proofs_hold(self):
        result = self.baseline()
        self.assertEqual(result.verdict, "HOLD")
        self.assertEqual(result.reasons, ("separate_release_gate_required",))

    def test_actual_installed_apps_not_mistaken_for_aiming(self):
        for slug in ("chatgpt-codex-connector", "opencode-agent"):
            self.assertIn("unverified_app_identity", self.baseline(app_slug=slug).reasons)

    def test_wrong_repository_denied(self):
        self.assertIn(
            "wrong_target_repository", self.baseline(target_repository="other/repo").reasons
        )

    def test_malformed_sha_denied(self):
        self.assertIn("invalid_exact_head", self.baseline(expected_head="main").reasons)

    def test_no_installation_denied(self):
        self.assertIn("unverified_installation_id", self.baseline(installation_id=None).reasons)

    def test_repository_not_in_installation_denied(self):
        self.assertIn(
            "repository_not_scoped_to_app",
            self.baseline(installation_repository_ids=frozenset({999})).reasons,
        )

    def test_wrong_target_repo_id_denied(self):
        self.assertIn("invalid_target_repository_id", self.baseline(target_repository_id=0).reasons)

    def test_readonly_checks_permission_denied(self):
        self.assertIn("missing_checks_write", self.baseline(checks_permission="read").reasons)

    def test_user_token_not_app_token_denied(self):
        self.assertIn(
            "app_token_not_verified", self.baseline(has_app_installation_token=False).reasons
        )

    def test_billing_locked_endpoint_not_assumed(self):
        self.assertIn(
            "billing_lock_checks_api_unverified",
            self.baseline(has_disposable_repo_write_proof=False).reasons,
        )

    def test_untrusted_local_hash_not_attested(self):
        self.assertIn(
            "independent_evidence_missing",
            self.baseline(has_independent_result_attestation=False).reasons,
        )

    def test_missing_policy_approval_denied(self):
        self.assertIn(
            "policy_approval_missing", self.baseline(has_explicit_policy_approval=False).reasons
        )

    def test_fewer_contexts_denied(self):
        self.assertIn(
            "contexts_not_exact",
            self.baseline(proposed_contexts=frozenset({"aiming/quality"})).reasons,
        )

    def test_legacy_contexts_denied(self):
        self.assertIn(
            "contexts_not_exact", self.baseline(proposed_contexts=frozenset({"quality"})).reasons
        )

    def test_list_existing_app_slugs_read_only(self):
        installed = (
            {"app_slug": "chatgpt-codex-connector"},
            {"app_slug": "opencode-agent"},
        )
        self.assertEqual(
            summarize_org_installations(installed),
            ("chatgpt-codex-connector", "opencode-agent"),
        )

    def test_reject_untrusted_installation_format(self):
        with self.assertRaises(ValueError):
            summarize_org_installations(({"app_slug": "../escape"},))

    def test_reject_invalid_installed_apps(self):
        with self.assertRaises(ValueError):
            summarize_org_installations((42,))

    def test_empty_organization_app_list_still_supported(self):
        self.assertEqual(summarize_org_installations(()), ())


if __name__ == "__main__":
    unittest.main()
