"""Read-only, fail-closed migration planner for GitHub-billing-independent CI.

Does NOT access GitHub APIs, issue checks, change branch rules or approve merges.
All new contexts are intentionally distinct from existing Actions context names.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

LEGACY_REQUIRED = frozenset(
    {
        "tests (python 3.11)",
        "tests (python 3.12)",
        "tests (python 3.13)",
        "tests (python 3.14)",
        "quality",
        "package",
        "codeql",
    }
)
EXTERNAL_REQUIRED = frozenset(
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
SHA = re.compile(r"[a-f0-9]{40}\Z")
CONTEXT = re.compile(r"aiming/[a-z0-9-]{3,48}\Z")
REPOSITORY = "cyberDJs/CyberCore"
RULESET = "main-branch-protection"


@dataclass(frozen=True)
class CutoverDecision:
    verdict: str
    reasons: tuple[str, ...]
    legacy_contexts: tuple[str, ...]
    candidate_contexts: tuple[str, ...]


def inspect_cutover(
    *,
    repository: str,
    branch: str,
    ruleset_name: str,
    enforcement: str,
    current_required: set[str],
    candidate_required: set[str],
    exact_head: str,
    independently_attested: bool = False,
    reviewer_approved: bool = False,
    independent_codeql_disposition: bool = False,
    disposable_repo_e2e: bool = False,
) -> CutoverDecision:
    """Never grants mutation or automatic success even if all inputs are true.

    Evidence flags are *claims* and must be corroborated by a separate trusted
    source outside this planner; this module has no authorization capability.
    """
    failures: list[str] = []
    if repository != REPOSITORY or branch != "main":
        failures.append("wrong_repo_or_branch")
    if ruleset_name != RULESET or enforcement != "active":
        failures.append("ruleset_not_active_or_not_expected")
    if not isinstance(current_required, set) or current_required != LEGACY_REQUIRED:
        failures.append("legacy_requirements_mismatch")
    if not isinstance(candidate_required, set) or candidate_required != EXTERNAL_REQUIRED:
        failures.append("incomplete_external_requirements")
    if not isinstance(exact_head, str) or SHA.fullmatch(exact_head) is None:
        failures.append("invalid_exact_head")
    if EXTERNAL_REQUIRED & LEGACY_REQUIRED or any(
        CONTEXT.fullmatch(context) is None for context in EXTERNAL_REQUIRED
    ):
        failures.append("unsafe_external_context_names")
    for flag, reason in (
        (independently_attested, "missing_independent_attestation"),
        (reviewer_approved, "missing_independent_review"),
        (independent_codeql_disposition, "codeql_disposition_pending"),
        (disposable_repo_e2e, "disposable_repo_e2e_missing"),
    ):
        if flag is not True:
            failures.append(reason)
    # This is an offline preparation and gap detector. Never return APPROVE.
    return CutoverDecision(
        verdict="HOLD",
        reasons=tuple(failures or ["requires_separate_operator_rule_change_approval"]),
        legacy_contexts=tuple(sorted(LEGACY_REQUIRED)),
        candidate_contexts=tuple(sorted(EXTERNAL_REQUIRED)),
    )


def plan_nonpassing_check(*, head_sha: str, context: str, reason: str) -> dict:
    """Offline-only payload shape, deliberately impossible to signal success.

    Do NOT POST to GitHub: no App principal, attestations or live authorization.
    """
    if not isinstance(head_sha, str) or SHA.fullmatch(head_sha) is None:
        raise ValueError("invalid commit")
    if context not in EXTERNAL_REQUIRED:
        raise ValueError("unknown or legacy context")
    if not isinstance(reason, str) or not 1 <= len(reason) <= 180:
        raise ValueError("invalid reason")
    return {
        "name": context,
        "head_sha": head_sha,
        "status": "completed",
        "conclusion": "action_required",
        "output": {
            "title": "External CI not yet verified",
            "summary": "HOLD: " + reason,
        },
    }
