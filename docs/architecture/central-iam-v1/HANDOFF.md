# CyberCore IAM v1 — handoff for Johnny and Eimy

## Status
Documentation-only proposal in feat/cybercore-central-iam-v1; no production identity, secrets, SSH trust, access rules, VPS service, GitHub branch protections or PR #186/#187 changes.

## Decisions for joint review
1. Confirm canonical human identities and how Johnny/Eimy will authenticate with MFA without storing credentials in docs.
2. Choose independently hosted offline signer and owner of recovery material.
3. Review minimal SSH CA + SOPS/age candidate against OpenBao / Authentik / Keycloak / SPIRE, measuring resource needs.
4. Agree initial policy roles, explicit human approval boundaries, and source-of-truth ownership.
5. Approve an isolated **synthetic** PoC as the next execution phase (not a production rollout).

## Review responsibility
- Johnny: architecture, integration contracts, operational rollback, implementer.
- Eimy: independent security review and co-maintenance, separate findings on exact branch HEAD.
- AI assistants: drafting and metadata-only review; never claim or impersonate human approval.
- Keep each writer in own branch/PR if simultaneously active; re-fetch remote HEAD before writes.

## Mandatory evidence
Document observed facts vs assumptions; verify current GitHub branch SHA and drift; do not touch existing root or recovery paths; apply no IAM policy until tested rollback and explicit human approval.

## Exit criteria
Architecture/ADR accepted, threat model and access matrix reviewed, names/owners resolved, feasible resource sizing, test plan for synthetic CA and encryption, independent sign-off. Release to production is NOT in scope.
