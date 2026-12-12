# Secrets lifecycle — proposed, no production rollout

## Definitions
Public-key metadata may enter the inventory. Private keys, tokens, passwords, recovery codes, decrypted documents and vault master/unseal material must **never** enter GitHub, chats, AI prompts, issue trackers, CI logs or this document.

## Workflow
1. REQUEST: owner files non-secret target, purpose, duration, privilege, affected service and recovery plan.
2. APPROVE: distinct authorized human approves bounded target, scope and expiration; agents cannot approve their own access.
3. ISSUE: prefer federated/workload short-lived credentials; next dynamic secrets; static secret as last resort.
4. STORE: SOPS/age protects encrypted configuration (recipient identities separated by environment) as an interim mechanism; signing/decryption keys remain outside repo and CI.
5. DISTRIBUTE: authenticate recipient, verify workload identity, constrain audience and file permissions; prefer in-memory delivery; never secret in command flags, stdout or event logs.
6. USE: audit metadata (actor, target, purpose, expiry, policy revision, decision, evidence digest). No value logging.
7. RENEW/ROTATE: test replacement in isolated environment; dual-key overlap when supported; verify consumer health before retiring old material.
8. REVOKE: requires scoped explicit approval and before/after evidence, except emergency incident response with separate authorization.
9. RECOVER/DESTROY: retention policy + protected backup + independently exercised offline restore. Keep rollback viable.

## Initial control policy
- CI runner gets no standing production secret and cannot access signing material.
- Encrypted files may reside in GitHub **only after** independent review confirms ciphertext, metadata privacy and recipient policy; no private age identity files.
- Inventories record key fingerprint (public), owner, purpose and expiry, not private values.
- No secret read/access through agent tools without explicit sensitive-action approval.

## Test matrix
Wrong workload identity, expired credential, wrong audience, missing approval, stale policy version, repeated one-time claim, unavailable audit writer and cross-environment consumer must fail closed; restore drill must succeed without exposing plaintext to AI.

## Gap
SOPS/age is encryption at rest, not an access broker, dynamic-leasing system, rotation daemon or audit authority. For those requirements assess OpenBao only after independent capacity, failover, backup and seal/unseal design.
