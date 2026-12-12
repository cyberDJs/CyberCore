"""Offline orchestration of verified synthetic ingress and durable replay.

Never grants test execution or GitHub Check Runs publication. A real listener
needs externally authenticated installation identity, persistent outbox queue,
secure filesystem permissions, replay retention and deployment review.
"""

from __future__ import annotations

from dataclasses import dataclass

from durable_replay import DurableReplayStore, ReplayStoreUnavailable
from webhook_preflight import inspect_event


@dataclass(frozen=True)
class IngressDecision:
    verdict: str
    reason: str
    head_sha: str | None = None


def accept_candidate(
    *,
    payload: bytes,
    signature: str,
    delivery_id: str,
    event_type: str,
    secret: bytes,
    expected_repository_id: int,
    expected_installation_id: int,
    expected_repository_name: str,
    replay_store: DurableReplayStore,
) -> IngressDecision:
    """Fail closed for invalid authentication, replay or broken persistent DB."""
    candidate = inspect_event(
        payload,
        signature=signature,
        delivery_id=delivery_id,
        event_type=event_type,
        secret=secret,
        expected_repository_id=expected_repository_id,
        expected_installation_id=expected_installation_id,
        expected_repository_name=expected_repository_name,
        seen_delivery_ids=set(),  # Persistent ledger is authoritative.
    )
    if candidate.verdict != "HOLD":
        return IngressDecision("REJECT", candidate.reason)
    try:
        inserted = replay_store.reserve_verified(delivery_id, payload)
    except (ReplayStoreUnavailable, OSError):
        return IngressDecision("REJECT", "replay_store_unavailable")
    if not inserted:
        return IngressDecision("REJECT", "delivery_replay")
    # Scheduling is forbidden until a separately authenticated durable outbox,
    # ref fetch, trusted runner evidence and policy gates are implemented.
    return IngressDecision("HOLD", "verified_candidate_not_authorized", candidate.head_sha)
