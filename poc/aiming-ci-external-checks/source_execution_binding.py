"""Fail-closed source-to-execution sequencing candidate, never a CI attestation.

This is REVIEW-ONLY orchestration. The operator must install a separately
reviewed immutable controller package OUTSIDE PR code. Do not execute this
module directly from an untrusted pull request checkout on a privileged host.
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys
from dataclasses import dataclass
from typing import Callable, Any


class BindingHold(RuntimeError):
    """The provenance/execution relationship could not be established."""


@dataclass(frozen=True)
class BoundLocalObservation:
    verdict: str
    pr_number: int
    source_sha: str
    image_id: str
    profile: str
    output_digest: str
    reason: str


def run_with_source_gate(
    *,
    pr_number: int,
    expected_sha: str,
    expected_base: str,
    checkout: pathlib.Path,
    workspace: pathlib.Path,
    image_id: str,
    remote_gate: Callable[..., Any],
    local_controller: Callable[..., Any],
) -> BoundLocalObservation:
    """Check authoritative PR identity both before and after local execution.

    Both dependencies MUST be independently trusted functions installed outside
    the PR checkout. These checks do not prove GitHub webhook authenticity,
    signed build provenance, secure host environment or remote attestation.
    """
    if type(pr_number) is not int or pr_number <= 0:
        raise BindingHold("invalid_pr")
    if type(expected_sha) is not str or len(expected_sha) != 40 or any(
        c not in "0123456789abcdef" for c in expected_sha
    ):
        raise BindingHold("invalid_sha")
    if expected_base != "feat/aiming-trusted-controller-candidate-20261213":
        raise BindingHold("base_not_allowlisted")
    if not callable(remote_gate) or not callable(local_controller):
        raise BindingHold("untrusted_dependency")
    kwargs = {"pr_number": pr_number, "expected_sha": expected_sha,
              "expected_base": expected_base}
    try:
        before = remote_gate(**kwargs)
    except Exception as exc:
        raise BindingHold("preflight_unavailable_or_rejected") from exc
    if (
        getattr(before, "verdict", None) != "HOLD"
        or getattr(before, "head_sha", None) != expected_sha
        or getattr(before, "pr_number", None) != pr_number
        or getattr(before, "repository_id", None) != 1293457471
        or getattr(before, "base_ref", None) != expected_base
    ):
        raise BindingHold("preflight_claims_mismatch")
    try:
        local = local_controller(
            checkout=checkout, workspace=workspace, expected_sha=expected_sha,
            expected_image=image_id,
            expected_origin="https://github.com/cyberDJs/CyberCore.git",
        )
    except Exception as exc:
        raise BindingHold("local_execution_unavailable_or_rejected") from exc
    try:
        after = remote_gate(**kwargs)
    except Exception as exc:
        raise BindingHold("postflight_unavailable_or_rejected") from exc
    if (
        getattr(after, "verdict", None) != "HOLD"
        or getattr(after, "head_sha", None) != expected_sha
        or getattr(after, "pr_number", None) != pr_number
        or getattr(after, "repository_id", None) != 1293457471
        or getattr(after, "base_ref", None) != expected_base
    ):
        raise BindingHold("postflight_claims_mismatch")
    if (
        getattr(local, "verdict", None) != "HOLD"
        or getattr(local, "source_sha", None) != expected_sha
        or getattr(local, "image_id", None) != image_id
        or getattr(local, "profile", None) != "poc-unittest"
        or getattr(local, "exit_code", None) != 0
        or getattr(local, "removed", None) is not True
    ):
        raise BindingHold("local_observation_failed")
    digest = getattr(local, "log_sha256", None)
    if type(digest) is not str or len(digest) != 64 or any(
        c not in "0123456789abcdef" for c in digest
    ):
        raise BindingHold("local_log_digest_invalid")
    return BoundLocalObservation(
        verdict="HOLD", pr_number=pr_number, source_sha=expected_sha,
        image_id=image_id, profile="poc-unittest", output_digest=digest,
        reason="source_consistency_only_requires_independent_attestation",
    )
