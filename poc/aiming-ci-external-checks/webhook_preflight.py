"""Synthetic-only GitHub event authentication preflight, not a webhook service.

There are no listeners, networking, credentials, permissions or Check Runs writes.
In-memory replay tracking is NOT durable and MUST NOT be deployed as-is.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from typing import Any

SHA = re.compile(r"[a-f0-9]{40}\Z")
SIGNATURE = re.compile(r"sha256=([a-f0-9]{64})\Z")
MAX_BYTES = 1024 * 1024
ALLOWED_ACTIONS = frozenset({"opened", "synchronize", "reopened"})
DELIVERY = re.compile(r"[a-f0-9-]{36}\Z")


@dataclass(frozen=True)
class EventDecision:
    verdict: str
    reason: str
    head_sha: str | None = None


def inspect_event(
    payload: bytes,
    *,
    signature: str,
    delivery_id: str,
    event_type: str,
    secret: bytes,
    expected_repository_id: int,
    expected_installation_id: int,
    expected_repository_name: str,
    seen_delivery_ids: set[str],
) -> EventDecision:
    """Authenticate candidate payload and return HOLD, never PUBLISH_ALLOWED.

    Uses an explicitly supplied synthetic secret in unit tests. Do not retain
    secrets in any evidence or error. Do not use in-memory replay protection
    in production: atomically persist delivery IDs before scheduling.
    """
    if not isinstance(payload, bytes) or len(payload) > MAX_BYTES:
        return EventDecision("REJECT", "payload_size")
    if not isinstance(secret, bytes) or len(secret) < 32:
        return EventDecision("REJECT", "missing_webhook_key")
    if not isinstance(signature, str) or SIGNATURE.fullmatch(signature) is None:
        return EventDecision("REJECT", "signature_format")
    digest = "sha256=" + hmac.new(secret, payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, digest):
        return EventDecision("REJECT", "signature_invalid")
    if event_type != "pull_request":
        return EventDecision("REJECT", "event_type")
    if not isinstance(delivery_id, str) or DELIVERY.fullmatch(delivery_id) is None:
        return EventDecision("REJECT", "delivery_invalid")
    if delivery_id in seen_delivery_ids:
        return EventDecision("REJECT", "delivery_replay")
    try:
        body: Any = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return EventDecision("REJECT", "json_invalid")
    if not isinstance(body, dict) or body.get("action") not in ALLOWED_ACTIONS:
        return EventDecision("REJECT", "action_denied")
    repository = body.get("repository")
    installation = body.get("installation")
    pull_request = body.get("pull_request")
    if not all(isinstance(item, dict) for item in (repository, installation, pull_request)):
        return EventDecision("REJECT", "event_structure")
    if (
        repository.get("id") != expected_repository_id
        or repository.get("full_name") != expected_repository_name
        or installation.get("id") != expected_installation_id
    ):
        return EventDecision("REJECT", "source_identity")
    head = pull_request.get("head")
    base = pull_request.get("base")
    if not isinstance(head, dict) or not isinstance(base, dict):
        return EventDecision("REJECT", "refs_invalid")
    sha = head.get("sha")
    if not isinstance(sha, str) or SHA.fullmatch(sha) is None:
        return EventDecision("REJECT", "head_invalid")
    if base.get("ref") != "main":
        return EventDecision("REJECT", "base_denied")
    # Only a synthetic in-memory replay check: return HOLD, never approval.
    seen_delivery_ids.add(delivery_id)
    return EventDecision("HOLD", "requires_trusted_checkout_and_attestation", sha)
