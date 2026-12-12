# AIMING CI External Checks v1 — proposal (2026-12-12)

## Verified required checks
Active CyberCore main ruleset main-branch-protection (ID 22291749) requires tests (python 3.11), tests (python 3.12), tests (python 3.13), tests (python 3.14), quality, package, codeql. Existing ci.yml runs pytest and compileall on all four interpreters. Quality uses shell syntax, Ruff check/format and Pyright. Package builds wheel/sdist and smoke-tests installed entrypoints. CodeQL workflow runs Python security-extended queries.

## Trust boundaries (all future work, no production deployment)
1. Authenticated webhook collector: verify HMAC, installation/repository identity, immutable HEAD SHA, delivery replay protection.
2. Allowlisted scheduler: bounded queue, per-target quotas, job TTL and explicit refusal of unauthenticated runs.
3. Ephemeral isolated worker: no host Docker socket, host credentials or production mounts; no network by default; unprivileged user, read-only source, resource limits.
4. Actual full matrix: Python 3.11–3.14, quality, packaging, **real** CodeQL CLI Python security-extended analysis. Alternative scanners do not satisfy CodeQL semantics.
5. Trusted evidence collector: independently verify exact SHA and unchanged checkout, tool versions, exit status, individual test coverage, SHA256 artifacts and encrypted/off-host evidence.
6. Independent verifier: must authenticate attestation outside untrusted test worker and re-check GitHub ref, policy and CodeQL provenance.
7. Narrow GitHub App publisher: Checks write only on chosen repo, short-lived installation tokens, distinct source identity, no status from unverified JSON.

## GitHub ruleset transition
Prefer new source-distinct AIMING check contexts, never counterfeit existing GitHub Actions checks or publish success before tests execute. Maintain existing required checks until an explicit, independently reviewed atomic transition with rollback. No ruleset modification in this PR.

## Capacity / safety
Shared tasks.cyberdjs.org VPS has approx 1.7 GiB total RAM and 7.4 GiB free disk at prior check. Never run multiple full CI jobs or CodeQL concurrently without verified budget. A full matrix may require another isolated execution host.

## Blockers
No App credentials, webhook, queue, real CodeQL CLI, full Python matrix, authenticated evidence signatures, Check Runs E2E or independent approval. Design-only. No branch protection, secrets, payment, merge or deployment touched.

## Sources
https://docs.github.com/en/rest/checks/runs
https://codeql.github.com/docs/codeql-cli/
https://github.com/cyberDJs/CyberCore/blob/main/.github/workflows/ci.yml
https://github.com/cyberDJs/CyberCore/blob/main/.github/workflows/codeql.yml
