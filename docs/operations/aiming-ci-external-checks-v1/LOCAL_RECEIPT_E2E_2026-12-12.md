# AIMING CI: synthetic local result settlement and E2E — 2026-12-12

**Stage: POC / HOLD. NOT a GitHub Checks attestation or production CI executor.**

## What now exists

- `local_receipts.py`: a local source-bound, immutable-image-bound *result consistency validator* that stores a local success result and marks its leased outbox job acknowledged within **one SQLite transaction**. Nonzero exit returns the job to pending or dead-letter according to attempts; it does not create a success receipt. On a synthetic crash before commit, both the local result and the job acknowledgment roll back.
- `test_local_receipts.py`: negative tests for wrong source SHA, image, profile, exit/result disagreement, stale/expired lease, corrupt state, rollback, retry and dead letter.
- `test_offline_pipeline_e2e.py`: synthetic HMAC-signed event → atomic outbox → one worker lease → simulated local result → atomic receipt/ack. Includes wrong HMAC, duplicate, nonzero result, source spoof, stale worker and crash/recovery.
- A successful local result is explicitly labeled `LOCAL_SUCCESS_NOT_ATTESTED`, and the coordinator returns `HOLD` even after completion.
- The allowlisted Docker profile runner in `isolated_profile_runner.py` was independently run using an equivalent Docker CLI on Mac. Its *Python host wrapper* still requires a trusted operator implementation review before real host execution.

## Limitations that block real Check Runs

1. **The integration E2E uses synthetic runner results; it did NOT invoke Docker through the worker.** The actual isolated Docker test invocation and the synthetic pipeline are two separately verified components, not yet a trusted end-to-end execution.
2. Storing a hash of stdout/stderr does not authenticate execution. A compromised/untrusted runner can forge all `LocalResult` fields. The receipt is *not* an independent attestation or signed evidence.
3. No trusted external re-fetch of the exact PR head/base, GitHub App authentication, published Checks API statuses, reviewer-approved security disposition or authorization for main branch required checks.
4. The record contains one final successful local receipt per delivery, not full historical failed attempt evidence. No signed append-only audit log or durable artifact retention exists.
5. The local worker token is a lease fencing token, not an authenticated principal. Secure worker identity, key isolation, origin trust, tamper-proof storage and replay/clock drift protection are required.
6. No real listener, production scheduler, production daemon, network call, or external runner control is active. Zero status writes and zero changes to branch protection.

## Verification method

Run all synthetic tests on clean detached exact HEAD in an unprivileged no-network read-only Docker container; Ruff lint/format must pass. Preserve a hashed full log on the protected evidence host. Re-review on every new HEAD.

**Release gates:** Independent Eimy security review of current HEAD; authenticated operator → executor isolation proof; independently signed/external-provenance receipt; disposable-repo GitHub App negative E2E; explicit CodeQL finding disposition; exact checks/ruleset transition approved separately.

**Verdict: HOLD, not a bypass for GitHub billing lock.**
