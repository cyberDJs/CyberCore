# IAM design and test evidence ledger — 2026-12-12

| ID | Scenario | Evidence | Status |
| --- | --- | --- | --- |
| INV-01 | GitHub branches and PRs queried read-only | CyberCore branch/PR searches on 2026-12-12 | OBSERVED |
| INV-02 | Existing #113 identity activation preflight | branch caser/113-identity-preflight-20261123 is behind main; related merged PR #177 | OBSERVED |
| INV-03 | Existing identity-freeze docs | docs/identity-freeze-v1 divergent from main | OBSERVED |
| ARCH-01 | Minimal SSH CA + SOPS/age architecture | ARCHITECTURE.md and ADR-0001 | DESIGN ONLY |
| AUTH-01 | Forged actor, expired approvals, cross-env scope | THREAT_MODEL.md / API_CONTRACTS.md | NOT RUN |
| SSH-01 | Synthetic cert principal/expiry/CA tests | SSH_CA_DESIGN.md | NOT RUN |
| SEC-01 | Synthetic SOPS/age recipient isolation | SECRETS_LIFECYCLE.md | NOT RUN |
| DR-01 | Break-glass recovery drill | RECOVERY_RUNBOOK.md | NOT RUN |
| REV-01 | Independent Eimy review | Pending | NOT DONE |
| DEP-01 | Production trust/permission changes | Forbidden under this phase | NOT PERFORMED |

## Release gates
No security-test PASS or deployment PASS may be claimed from documentation existence. Any future evidence must identify exact source SHA, environment, tool versions, test case, observed outcome, artifact digest and independent reviewer. Re-run after every code-changing commit.

## Verification to perform
Check that branch differs from main only in docs/architecture/central-iam-v1, no secret material or actual credentials are committed, all referenced documents exist, project policies remain unchanged, and no existing identity related branch was overwritten.

## External references
- GitHub PR #177: https://github.com/cyberDJs/CyberCore/pull/177
- GitHub PR #186: https://github.com/cyberDJs/CyberCore/pull/186
- GitHub PR #187: https://github.com/cyberDJs/CyberCore/pull/187
- Existing CyberCore trusted broker docs: docs/action-kernel-trusted-local-broker.md.
