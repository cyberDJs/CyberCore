"""Synthetic-only IAM decision model. Never connect this PoC to production access."""
from dataclasses import dataclass
from datetime import datetime, timezone

@dataclass(frozen=True)
class Assertion:
    subject: str
    issuer: str
    audience: str
    kind: str
    mfa: bool
    expires_at: datetime
    ingress_verified: bool

@dataclass(frozen=True)
class Request:
    actor: Assertion
    operation: str
    environment: str
    target: str
    policy_revision: str
    independent_human_approval: bool

POLICY = {
    "human:johnny-test": {"staging": {"ssh-cert.issue"}},
    "human:eimy-test": {"staging": {"ssh-cert.issue"}},
    "workload:aiming-ci-test": {"sandbox": {"test.execute"}},
}

def evaluate(req: Request, now: datetime | None = None) -> str:
    """Fail closed. Ingress verification is SIMULATED: never trust a caller Boolean in production."""
    now = now or datetime.now(timezone.utc)
    a = req.actor
    if not a.ingress_verified:
        return "DENY_UNVERIFIED"
    if a.issuer != "synthetic-trusted-ingress" or a.audience != "iam-test":
        return "DENY_ASSERTION"
    if a.expires_at.tzinfo is None or now.tzinfo is None or a.expires_at <= now:
        return "DENY_EXPIRED"
    if a.kind == "human" and not a.mfa:
        return "DENY_MFA"
    if not req.target.startswith("sandbox:") or not req.policy_revision:
        return "DENY_TARGET"
    if req.operation not in POLICY.get(a.subject, {}).get(req.environment, set()):
        return "DENY_SCOPE"
    if req.operation == "ssh-cert.issue" and (a.kind != "human" or not req.independent_human_approval):
        return "DENY_APPROVAL"
    if req.operation == "test.execute" and a.kind != "workload":
        return "DENY_KIND"
    return "ALLOW_SYNTHETIC_ONLY"
