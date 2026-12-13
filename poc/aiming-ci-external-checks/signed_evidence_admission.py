"""HOLD-only signed evidence admission candidate; no signer or GitHub publisher.

This module connects a caller-supplied local observation to an Ed25519 receipt
and a durable replay ledger. It cannot authenticate the caller's observation.
Never run it as a privileged controller from an untrusted PR checkout.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from receipt_replay_ledger import consume_verified_local_receipt


@dataclass(frozen=True)
class AdmissionDecision:
    verdict: str
    reason: str


def admit_signed_candidate(
    *,
    observed: Any,
    database: Path,
    receipt_bytes: bytes,
    signature: bytes,
    pinned_public_key: bytes,
    log_bytes: bytes,
    expected_head: str,
    expected_image: str,
    expected_delivery_hash: str,
    expected_claim_token_hash: str,
    expected_attempt: int,
    expected_run_id: str,
) -> AdmissionDecision:
    """Never grants PASS, even for signed, single-use, matching evidence.

    Receipt signing and independent host observation MUST be implemented by
    a separately reviewed and protected trust principal outside the PR tree.
    """
    if (
        getattr(observed, "verdict", None) != "HOLD"
        or getattr(observed, "source_sha", None) != expected_head
        or getattr(observed, "image_id", None) != expected_image
        or getattr(observed, "profile", None) != "poc-unittest"
        or getattr(observed, "output_digest", None)
        != (hashlib.sha256(log_bytes).hexdigest() if isinstance(log_bytes, bytes) else None)
    ):
        return AdmissionDecision("REJECT", "observation_or_log_mismatch")
    result = consume_verified_local_receipt(
        database=database,
        receipt_bytes=receipt_bytes,
        signature=signature,
        pinned_public_key=pinned_public_key,
        log_bytes=log_bytes,
        expected_repository="cyberDJs/CyberCore",
        expected_head=expected_head,
        expected_image=expected_image,
        expected_delivery_hash=expected_delivery_hash,
        expected_claim_token_hash=expected_claim_token_hash,
        expected_attempt=expected_attempt,
        expected_run_id=expected_run_id,
    )
    if result.verdict != "HOLD":
        return AdmissionDecision("REJECT", "signature_or_replay_gate_denied")
    return AdmissionDecision(
        "HOLD", "signed_single_use_consistency_not_independent_attestation"
    )
