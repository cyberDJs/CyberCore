# AIMING CI: atomic webhook ingress outbox — isolated proof

Status: **POC ONLY / PR #189 Draft HOLD**.

## Implemented and exercised
- `transactional_outbox.py` atomically commits the delivery hash, payload hash, installation ID, repository ID, immutable candidate HEAD and `pending` outbox row with one SQLite transaction (`BEGIN IMMEDIATE`, `synchronous=FULL`). A rollback on simulated interruption does not consume an event.
- `transactional_ingress.py` calls the existing HMAC-SHA256 and GitHub source validator before reservation. A valid event is persisted as `pending` and returns **HOLD**, never authorization to run a build or publish a check.
- Synthetic restart/concurrent duplicate, bad HMAC, source spoof, corrupt database, missing directory and wrong SHA tests are included.
- No raw payload, delivery string, webhook key or GitHub token is stored in the ledger. Only hashed delivery/payload identifiers and candidate metadata are persisted.
- The standalone SQLite event ledger is an alternate prototype to earlier `durable_replay.py`; a real deployment must select/migrate a **single** authoritative store. Running both as separate authorities is unsupported.

## Explicit non-goals and remaining attack surfaces
1. The pending queue has no trusted worker claim, lease, retry/backoff, idempotent acknowledgment, cancellation or dispatch protocol. A record is *durably retained*, **not automatically delivered or executed**.
2. SQLite database owner/mode, path traversal/symlink resistance, secure filesystem boundary, disk-full handling, migration, corruption recovery and backup/retention require additional design and independent test. Do not locate the database inside a PR checkout.
3. An authenticated webhook is not a trusted HEAD attestation. Independently re-fetch GitHub repo, PR and exact commit, verify commit/merge semantics and authorization before any execution.
4. App private key and webhook secret must be isolated from runner containers. Use verified event authentication, then trusted scheduler, then independent results attestations.
5. GitHub App Check Runs publisher and negative E2E tests on a throwaway repo remain unimplemented.
6. GitHub billing lock leaves required checks blocked. Existing protected ruleset remains untouched; zero-gap transition needs separate explicit review and approval.
7. PR #190 CodeQL security-extended alerts remain pending explicit independent disposition. Do not convert mere CodeQL exit 0 into security clearance.

## Verification
- Tested against exact HEAD `8bf5684d78c5c090e3d916b159469935c61827e6`, clean detached checkout, unprivileged ephemeral Docker with no network or production mounts.
- **64/64 synthetic tests passed**; Ruff lint and project-format checks passed.
- Protected operator evidence: `/var/lib/aiming-ci/evidence/pr189-outbox-8bf5684d.log`
- SHA256: `8ec75f27ef0d1f348919d050d7133c22040ca15a5dd40806d3c7a0f2fb8c2e69`

**No deployment, Check Runs emission, merge, or branch protection change.** Any new commit after this evidence requires fresh exact-HEAD verification and independent Eimy review.
