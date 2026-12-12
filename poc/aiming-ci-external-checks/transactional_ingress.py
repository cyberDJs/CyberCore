"""Bridge verified synthetic GitHub webhooks into atomic pending outbox.

Returns HOLD, never scheduling permission, signed attestation or Check Runs.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from transactional_outbox import OutboxUnavailable, TransactionalOutbox
from webhook_preflight import inspect_event


@dataclass(frozen=True)
class IngressResult:
    verdict: str
    reason: str


def accept_to_outbox(
    *,
    payload: bytes,
    signature: str,
    delivery_id: str,
    event_type: str,
    secret: bytes,
    expected_repository_id: int,
    expected_installation_id: int,
    expected_repository_name: str,
    outbox: TransactionalOutbox,
) -> IngressResult:
    candidate = inspect_event(
        payload,
        signature=signature,
        delivery_id=delivery_id,
        event_type=event_type,
        secret=secret,
        expected_repository_id=expected_repository_id,
        expected_installation_id=expected_installation_id,
        expected_repository_name=expected_repository_name,
        seen_delivery_ids=set(),
    )
    if candidate.verdict != "HOLD" or candidate.head_sha is None:
        return IngressResult("REJECT", candidate.reason)
    # This is an already authenticated synthetic event; no data is used as
    # authority to execute a checkout or issue external checks.
    event = json.loads(payload)
    try:
        reservation = outbox.reserve(
            delivery_id=delivery_id,
            payload=payload,
            repo_id=expected_repository_id,
            installation_id=expected_installation_id,
            head_sha=candidate.head_sha,
        )
    except (OutboxUnavailable, OSError):
        return IngressResult("REJECT", "outbox_unavailable")
    if not reservation.accepted:
        return IngressResult("REJECT", "delivery_replay")
    return IngressResult("HOLD", "persisted_pending_needs_trusted_runner")
