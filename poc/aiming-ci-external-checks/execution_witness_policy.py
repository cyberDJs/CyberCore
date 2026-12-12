"""Fail-closed operator observation policy for external CI (offline PoC).

Only checks consistency of OBSERVED, independently captured host facts.
This module is not a trusted controller, signer, or GitHub Check Runs issuer.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

SHA = re.compile(r"[0-9a-f]{40}\Z")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
LOG_SHA = re.compile(r"[0-9a-f]{64}\Z")
MAX_LOG = 1048576
PROFILE = "poc-unittest"


@dataclass(frozen=True)
class OperatorObservation:
    source_sha_before: str
    source_sha_after: str
    image_id_before: str
    image_id_after: str
    command_profile: str
    docker_exit_code: int
    docker_ended: bool
    reached_output_limit: bool
    timed_out: bool
    checkout_clean_before: bool
    checkout_clean_after: bool
    detached_head: bool
    no_network: bool
    no_host_credentials: bool
    nonroot: bool
    read_only_source: bool
    sandbox_container_removed: bool
    captured_log_sha256: str


@dataclass(frozen=True)
class WitnessDecision:
    verdict: str
    reasons: tuple[str, ...]


def verify_operator_observation(
    *,
    observed: OperatorObservation,
    expected_sha: str,
    expected_image_id: str,
    expected_profile: str,
    captured_log: bytes,
) -> WitnessDecision:
    """Never grants PASS, even if all caller-supplied fields appear valid.

    These booleans are not proof: future controller must measure and sign them
    outside an untrusted source tree and protect their chain of custody.
    """
    failures: list[str] = []
    if not isinstance(observed, OperatorObservation):
        return WitnessDecision("REJECT", ("invalid_observation",))
    if not isinstance(expected_sha, str) or SHA.fullmatch(expected_sha) is None:
        failures.append("invalid_expected_commit")
    if not isinstance(expected_image_id, str) or IMAGE.fullmatch(expected_image_id) is None:
        failures.append("invalid_expected_image")
    if expected_profile != PROFILE:
        failures.append("not_allowlisted_profile")
    if (
        observed.source_sha_before != expected_sha
        or observed.source_sha_after != expected_sha
        or observed.image_id_before != expected_image_id
        or observed.image_id_after != expected_image_id
        or observed.command_profile != expected_profile
    ):
        failures.append("source_image_or_profile_changed")
    if (
        type(observed.docker_exit_code) is not int
        or observed.docker_exit_code != 0
        or observed.timed_out
        or not observed.docker_ended
        or observed.reached_output_limit
    ):
        failures.append("incomplete_or_failed_execution")
    for key in (
        "checkout_clean_before",
        "checkout_clean_after",
        "detached_head",
        "no_network",
        "no_host_credentials",
        "nonroot",
        "read_only_source",
        "sandbox_container_removed",
    ):
        if getattr(observed, key) is not True:
            failures.append("sandbox_gate_failed_" + key)
    if (
        not isinstance(captured_log, bytes)
        or len(captured_log) > MAX_LOG
        or not isinstance(observed.captured_log_sha256, str)
        or LOG_SHA.fullmatch(observed.captured_log_sha256) is None
        or observed.captured_log_sha256 != hashlib.sha256(captured_log).hexdigest()
    ):
        failures.append("captured_log_incomplete_or_mismatched")
    return WitnessDecision(
        "REJECT" if failures else "HOLD",
        tuple(failures or ("consistency_only_requires_independent_witness_identity",)),
    )
