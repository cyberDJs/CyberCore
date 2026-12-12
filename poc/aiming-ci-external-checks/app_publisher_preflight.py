"""Read-only GitHub App publisher capability gate.

This module never POSTs, installs an app, handles tokens or returns an
authorization to emit success. Runtime API observations must be separately
verified on a disposable repo before production use.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

EXPECTED_REPOSITORY = "cyberDJs/CyberCore"
EXPECTED_APP_SLUG = "cyberdjs-aiming-ci"
SHA = re.compile(r"[a-f0-9]{40}\Z")
CONTEXTS = frozenset(
    {
        "aiming/tests-py311",
        "aiming/tests-py312",
        "aiming/tests-py313",
        "aiming/tests-py314",
        "aiming/quality",
        "aiming/package",
        "aiming/codeql",
    }
)


@dataclass(frozen=True)
class PublisherPreflight:
    verdict: str
    reasons: tuple[str, ...]


def assess_publisher(
    *,
    target_repository: str,
    expected_head: str,
    app_slug: str | None,
    installation_id: int | None,
    installation_repository_ids: frozenset[int] | None,
    target_repository_id: int,
    checks_permission: str | None,
    has_app_installation_token: bool,
    has_disposable_repo_write_proof: bool,
    has_independent_result_attestation: bool,
    has_explicit_policy_approval: bool,
    proposed_contexts: frozenset[str],
) -> PublisherPreflight:
    """Fail closed on identity/permission mismatches and evidence gaps.

    Even a complete proof set is NOT a license to publish. The production
    publisher requires another explicitly authorized independent release gate.
    """
    failures: list[str] = []
    if target_repository != EXPECTED_REPOSITORY:
        failures.append("wrong_target_repository")
    if not isinstance(expected_head, str) or SHA.fullmatch(expected_head) is None:
        failures.append("invalid_exact_head")
    if app_slug != EXPECTED_APP_SLUG:
        failures.append("unverified_app_identity")
    if type(installation_id) is not int or installation_id <= 0:
        failures.append("unverified_installation_id")
    if type(target_repository_id) is not int or target_repository_id <= 0:
        failures.append("invalid_target_repository_id")
    if (
        not isinstance(installation_repository_ids, frozenset)
        or type(target_repository_id) is not int
        or target_repository_id not in installation_repository_ids
    ):
        failures.append("repository_not_scoped_to_app")
    if checks_permission != "write":
        failures.append("missing_checks_write")
    if has_app_installation_token is not True:
        failures.append("app_token_not_verified")
    if has_disposable_repo_write_proof is not True:
        failures.append("billing_lock_checks_api_unverified")
    if has_independent_result_attestation is not True:
        failures.append("independent_evidence_missing")
    if has_explicit_policy_approval is not True:
        failures.append("policy_approval_missing")
    if proposed_contexts != CONTEXTS:
        failures.append("contexts_not_exact")
    return PublisherPreflight(
        "HOLD",
        tuple(failures or ["separate_release_gate_required"]),
    )


def summarize_org_installations(
    installations: tuple[dict, ...],
) -> tuple[str, ...]:
    """List only slugs; never infer installation permissions or token access."""
    if not isinstance(installations, tuple):
        raise ValueError("invalid installations")
    names = []
    for item in installations:
        if not isinstance(item, dict):
            raise ValueError("invalid installation entry")
        slug = item.get("app_slug")
        if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9-]{2,80}", slug):
            raise ValueError("invalid app slug")
        names.append(slug)
    return tuple(sorted(set(names)))
