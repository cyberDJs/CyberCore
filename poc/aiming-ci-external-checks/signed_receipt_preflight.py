"""Fail-closed Ed25519 signed local receipt verifier; offline PoC only.

Trusted operator must create/sign a receipt OUTSIDE the untrusted runner,
independently observe Docker exit and hash the captured log. A valid signature
alone never proves execution or permits a GitHub status. No secrets here.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

SHA = re.compile(r"[a-f0-9]{40}\Z")
HEX64 = re.compile(r"[a-f0-9]{64}\Z")
IMAGE = re.compile(r"sha256:[a-f0-9]{64}\Z")
RUN_ID = re.compile(r"[a-z0-9][a-z0-9-]{7,63}\Z")
DOMAIN = "cyberdjs/aiming-local-receipt/v1"
KEYS = frozenset(
    {
        "domain",
        "repository",
        "head_sha",
        "image_id",
        "profile",
        "delivery_hash",
        "claim_token_hash",
        "attempt",
        "run_id",
        "log_sha256",
        "exit_code",
        "local_decision",
    }
)


@dataclass(frozen=True)
class SignaturePreflight:
    verdict: str
    reason: str


def canonical_bytes(receipt: dict) -> bytes:
    """One deterministic JSON encoding, no floats or extra fields."""
    return json.dumps(
        receipt,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("ascii")


def verify_receipt(
    *,
    receipt_bytes: bytes,
    signature: bytes,
    pinned_public_key: bytes,
    log_bytes: bytes,
    expected_repository: str,
    expected_head: str,
    expected_image: str,
    expected_delivery_hash: str,
    expected_claim_token_hash: str,
    expected_attempt: int,
    expected_run_id: str,
) -> SignaturePreflight:
    """Valid signatures -> HOLD, never PUBLISH_ALLOWED or runner attestation.

    Public key MUST come from a trusted out-of-band policy registry and must
    represent the operator/verifier, never the isolated runner itself.
    """

    def reject(why):
        return SignaturePreflight("REJECT", why)

    if (
        not isinstance(receipt_bytes, bytes)
        or len(receipt_bytes) > 8192
        or not isinstance(signature, bytes)
        or len(signature) != 64
        or not isinstance(pinned_public_key, bytes)
        or len(pinned_public_key) != 32
        or not isinstance(log_bytes, bytes)
        or len(log_bytes) > 1024 * 1024
    ):
        return reject("invalid_input_bounds")
    if (
        expected_repository != "cyberDJs/CyberCore"
        or not isinstance(expected_head, str)
        or SHA.fullmatch(expected_head) is None
        or not isinstance(expected_image, str)
        or IMAGE.fullmatch(expected_image) is None
        or not isinstance(expected_delivery_hash, str)
        or HEX64.fullmatch(expected_delivery_hash) is None
        or not isinstance(expected_claim_token_hash, str)
        or HEX64.fullmatch(expected_claim_token_hash) is None
        or type(expected_attempt) is not int
        or not 1 <= expected_attempt <= 20
        or not isinstance(expected_run_id, str)
        or RUN_ID.fullmatch(expected_run_id) is None
    ):
        return reject("invalid_policy_expectations")
    try:
        # Reject untrusted duplicated JSON keys by requiring canonical re-encode.
        receipt = json.loads(receipt_bytes)
        if (
            not isinstance(receipt, dict)
            or receipt.keys() != KEYS
            or canonical_bytes(receipt) != receipt_bytes
        ):
            return reject("noncanonical_or_unknown_fields")
    except (UnicodeDecodeError, ValueError, TypeError):
        return reject("invalid_receipt_encoding")
    try:
        Ed25519PublicKey.from_public_bytes(pinned_public_key).verify(
            signature, DOMAIN.encode("ascii") + b"\x00" + receipt_bytes
        )
    except (ValueError, InvalidSignature):
        return reject("signature_invalid")
    if (
        receipt["domain"] != DOMAIN
        or receipt["repository"] != expected_repository
        or receipt["head_sha"] != expected_head
        or receipt["image_id"] != expected_image
        or receipt["profile"] != "poc-unittest"
        or receipt["delivery_hash"] != expected_delivery_hash
        or receipt["claim_token_hash"] != expected_claim_token_hash
        or type(receipt["attempt"]) is not int
        or receipt["attempt"] != expected_attempt
        or receipt["run_id"] != expected_run_id
    ):
        return reject("source_or_lease_mismatch")
    if (
        type(receipt["exit_code"]) is not int
        or receipt["exit_code"] != 0
        or receipt["local_decision"] != "LOCAL_SUCCESS_NOT_ATTESTED"
        or not isinstance(receipt["log_sha256"], str)
        or HEX64.fullmatch(receipt["log_sha256"]) is None
        or receipt["log_sha256"] != hashlib.sha256(log_bytes).hexdigest()
    ):
        return reject("local_result_not_pass_or_log_mismatch")
    # Signature is only proof that the holder of a PINNED operator key signed
    # these bytes. It does NOT prove the runner really executed them.
    return SignaturePreflight("HOLD", "signed_consistency_only_requires_independent_attestation")
