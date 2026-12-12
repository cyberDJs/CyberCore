# CyberCore Central IAM v1 — Architecture (PROPOSAL)
Date: 2026-12-12. State: DESIGN ONLY; no production identity, SSH, secret, or service changes.

## Scope and evidence
- Humans: Johnny and Eimy; separate real-user accounts, MFA and recovery, neither represented by an AI agent.
- Workloads: CyberCore, CyberSKILLS, CyberHIVE, AIMING CI, CyberDJs Room, Zulip integrations, MCP workers, GitHub integrations, VPS, MacBooks and home lab. These are candidate integrations, not verified configured consumers.
- Existing CyberCore Action Kernel/trusted broker binds authenticated identity and authorizations at trusted ingress; never trust identity fields supplied by LLM/model arguments.
- Existing issue #113 and branch caser/113-identity-preflight-20261123 already cover read-only activation-account checks; do not duplicate this code.
- PR #186 / #187 are Draft; do not alter their service accounts or endpoints as part of this proposal.
- Prior docs/identity-freeze-v1 branch is substantially behind and divergent: review historical policy, do not merge wholesale.

## Trust boundaries
1. Identity source authenticates people; separate machine credentials identify services. An agent's model output is not an identity assertion.
2. Policy decision point (PDP) evaluates signed/attested identity, target, operation, environment, approval/evidence and expiry; policy enforcement point (PEP) sits at trusted CyberCore ingress before any side effect.
3. SSH user certificates authorize short-lived machine entry; signing key is offline/isolated and never on a shared production CI runner. Verified host keys remain required.
4. Secrets distribution is independently authorized. Initial phase SOPS+age protects configuration at rest but does NOT provide dynamic credentials, session revocation or runtime audit by itself.
5. Authenticated audit record binds event_id, actor_id, workload_id, subject, target, operation, decision, policy revision, request correlation, evidence hash and UTC timestamp. Never log tokens, private keys or decrypted secrets.
6. Emergency access is separated from routine sign-in and survives IAM or VPS failure.

## Phases
- P0: metadata-only asset/identity/access inventory; identify unknowns; no actual secret values or private-key reads.
- P1: policy-as-data contracts and simulated decisions; independent negative tests.
- P2: offline SSH certificate authority test with synthetic identities, expiry, principals and denial; no TrustedUserCAKeys edits.
- P3: encrypted synthetic fixtures using SOPS/age, separated per-human recipients and offline recovery drill.
- P4: assess OpenBao for dynamically issued secrets and audited SSH cert signing; separate production approval.
- P5: optional OIDC provider and SPIFFE/SPIRE after demonstrated application need, capacity and recovery.

## Deploy topology
No always-on IAM component on tasks.cyberdjs.org at MVP. Keep public-facing SSO outside current scope. Prefer a trusted standalone signing/admin machine and offline recovery copy, with explicit escrow and multi-person change approval. Never make a single VPS the sole recovery path.

## Testable acceptance
Same actor different roles cannot cross tenant/environment boundary; missing policy/evidence -> DENY; AI cannot self-promote; expired certificate -> DENY; unavailable CA does not revoke existing tested break-glass; all events have non-secret audit receipts. External penetration testing and independent co-maintainer review before promotion.

## Sources
- https://www.keycloak.org/server/containers
- https://docs.goauthentik.io/install-config/install/docker-compose/
- https://getsops.io/docs/
- https://openbao.org/docs/secrets/ssh/
- https://spiffe.io/docs/latest/spire-about/spire-concepts/
