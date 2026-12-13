"""Read-only evidence hash-chain checkpoint proposal; never a source of trust.

An external append-only witness MUST pin the prior (sequence, tip) independently
of this code, host and SQLite database. Hash chaining itself does not prevent
rollback if both local data and the supplied checkpoint can be overwritten.
No persistence, secrets, signing, publishing or production authority here.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

HEX64 = re.compile(r"[0-9a-f]{64}\Z")
RUN_ID = re.compile(r"[a-z0-9][a-z0-9-]{7,63}\Z")
DOMAIN = b"cyberdjs/aiming-evidence-anchor/v1\x00"
GENESIS_TIP = hashlib.sha256(DOMAIN + b"genesis").hexdigest()
MAX_SEQUENCE = 9223372036854775807


@dataclass(frozen=True)
class AnchorDecision:
    verdict: str
    reason: str
    next_sequence: int | None = None
    next_tip: str | None = None


def propose_next_anchor(*, pinned_sequence: int, pinned_tip: str,
                        receipt_bytes: bytes, signature: bytes,
                        run_id: str) -> AnchorDecision:
    """Derive a deterministic next chain tip from EXTERNALLY PINNED previous tip.

    The next tip is just a proposal for a separate, authenticated witness to
    record monotonically. Even a valid proposal returns HOLD, never PASS.
    """
    reject = lambda why: AnchorDecision("REJECT", why)
    if type(pinned_sequence) is not int or not 0 <= pinned_sequence < MAX_SEQUENCE:
        return reject("invalid_sequence")
    if type(pinned_tip) is not str or HEX64.fullmatch(pinned_tip) is None:
        return reject("invalid_tip")
    if pinned_sequence == 0 and pinned_tip != GENESIS_TIP:
        return reject("genesis_mismatch")
    if (type(run_id) is not str or RUN_ID.fullmatch(run_id) is None
            or type(receipt_bytes) is not bytes
            or not 1 <= len(receipt_bytes) <= 8192
            or type(signature) is not bytes or len(signature) != 64):
        return reject("invalid_evidence_bounds")
    payload_hash = hashlib.sha256(
        len(receipt_bytes).to_bytes(4, "big") + receipt_bytes
        + len(signature).to_bytes(4, "big") + signature
    ).digest()
    encoded_run = run_id.encode("ascii")
    next_sequence = pinned_sequence + 1
    next_tip = hashlib.sha256(
        DOMAIN + next_sequence.to_bytes(8, "big")
        + bytes.fromhex(pinned_tip) + len(encoded_run).to_bytes(2, "big")
        + encoded_run + payload_hash
    ).hexdigest()
    return AnchorDecision(
        verdict="HOLD", reason="candidate_checkpoint_requires_external_witness",
        next_sequence=next_sequence, next_tip=next_tip,
    )
