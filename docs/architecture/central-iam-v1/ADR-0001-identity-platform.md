# ADR-0001 — Minimal IAM before heavyweight provider
Date: 2026-12-12. Status: PROPOSED.

## Context
Two administrators and multiple agent/workload systems need distinct identities, auditability and recoverable access. Current shared VPS has limited spare RAM (~800 MB in previous live check); do not treat this as reserved capacity. Existing CyberCore trusted-ingress policy is authoritative for operations.

## Decision
Start with an identity inventory and policy-as-data schema, OpenSSH user certificates with an offline test CA, and SOPS/age encrypted configuration with separated recipients. Keep actual signing keys off GitHub, CI runners and MCP worker. No production trust or migration under this ADR.

## Options and tradeoffs
| Technology | Function | Licensing / operations | Decision |
| --- | --- | --- | --- |
| OpenSSH CA | Short-lived SSH access | Typically OS-provided; minimal extra daemon; CA trust rollout/recovery sensitive | MVP candidate |
| SOPS + age | Encrypted config at rest | SOPS MPL-2.0; age BSD-3-Clause; no lease, automatic rotation or central read audit | MVP candidate |
| OpenBao | Audited dynamic secrets, SSH CA, leases | Open-source, stateful seal/unseal/recovery operations; host sizing to benchmark | Phase 2 candidate |
| Authentik | Human OIDC/SSO/MFA | Official Compose docs require >=2 CPU and >=2 GB RAM; database/backup overhead | Defer |
| Keycloak | Human OIDC/federation | JVM and database; Keycloak recommends ~2 GB small production container memory | Defer |
| SPIFFE/SPIRE | Attested machine identities | Server+agents, registration/trust-domain and recovery complexity | Defer |
| Managed IdP/vault | Availability outsourced | Recurring costs/vendor dependency; evaluate only with concrete funding | Not selected |

## Consequences
Reduced operating cost/complexity, but initial manual approvals and no true dynamic-secret lifecycle until vault phase. Human SSO cannot be promised by SOPS or OpenSSH certificates. A compromised CA key remains high impact; require offline backup, signer access controls, expiries, issued-cert logs, break-glass and witnessed recovery.

## Gates
Architecture review -> isolated synthetic PoC -> independent Eimy review -> verified rollback -> separate approval for every production trust, account, key or secret migration. No branch protection bypass.
