# IAM contracts v0 — specification, not running APIs

These are proposed JSON contracts. They do not authenticate identities themselves. Implementation must preserve CyberCore's existing Action Kernel authority boundaries.

## Trusted identity assertion
Created by authenticated ingress, never accepted directly from an LLM-supplied argument.
```json
{"schema":"cybercore.iam.actor.v0","issuer":"trusted-identity-broker","subject_id":"human:opaque-id","subject_type":"human","authn_context":["mfa"],"audience":"cybercore-action-kernel","issued_at":"RFC3339","expires_at":"RFC3339","request_id":"opaque","binding_digest":"sha256:..."}
```
For workload identities use subject_type=workload with verifiable issuer/audience and scoped deployment identity. Never accept a display name as proof.

## Authorization decision
```json
{"schema":"cybercore.iam.decision.v0","decision_id":"opaque","actor_ref":"human:opaque-id","resource":"vps:opaque-id","operation":"ssh-cert.issue","environment":"staging","policy_revision":"git-sha","approval_reference":"opaque-human-approval","request_digest":"sha256:...","expires_at":"RFC3339","decision":"DENY"}
```
Default DENY. Enforcement must bind the decision to exact target, operation, identity, authorization expiry and one-time request where applicable. An approval reference is not sufficient until independently authenticated and checked.

## Audit receipt
```json
{"schema":"cybercore.iam.audit.v0","event_id":"opaque","utc":"RFC3339","actor_ref":"opaque","workload_ref":"opaque-or-null","request_id":"opaque","target_ref":"opaque","operation":"policy.evaluate","decision":"DENY","policy_revision":"git-sha","evidence_digest":"sha256:...","outcome":"NO_EFFECT"}
```
Never log certificate private keys, plaintext secrets, tokens, raw credentials, cookies, or recovery material.

## Fail-closed errors
UNKNOWN_IDENTITY, EXPIRED_ASSERTION, WRONG_AUDIENCE, UNVERIFIED_APPROVAL, DENIED_SCOPE, INVALID_TARGET, POLICY_UNAVAILABLE, AUDIT_UNAVAILABLE, REPLAY_DETECTED, ROTATION_NOT_AUTHORIZED.
Every unauthorized or unavailable path must yield NO_EFFECT. Do not expose confidential actor details in error messages.

## Versioning and interoperability
- Proposed schemas use distinct version identifiers and explicit allowed fields.
- An adapter must verify the issuer's signing/authentication and trusted actor mapping, not merely parse JSON.
- Integrate with GitHub/OIDC, AIMING CI and MCP in isolated synthetic tests first.
- This document alone does not grant tool permissions or a new identity endpoint.
