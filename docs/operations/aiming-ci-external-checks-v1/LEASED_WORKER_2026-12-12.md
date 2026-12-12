# AIMING CI: leased worker prototype — isolated verification

State: **Draft/HOLD**. No real job executor, dispatcher, GitHub App publisher, network listener, secrets, production deployment, merge or ruleset change.

## Scope of the prototype
- `leased_worker.py` adds a separate `worker_claims` table to the existing SQLite ingress outbox. `BEGIN IMMEDIATE` serializes lease assignment; each job carries a fresh opaque claim token and lease expiration.
- A new worker can recover an expired lease. A stale token or an expired lease cannot acknowledge another worker's work.
- Explicit failure returns a job to `pending` until the configured attempts limit; terminal failure ends in `dead`. Expired leases reaching the attempt limit are also dead-lettered.
- Success updates the claim and ingress-outbox `acknowledged` state in a single transaction. Already-acknowledged outbox rows are excluded from worker initialization; they are never requeued.
- `counts()` is diagnostic only. The worker does **not** run subprocesses, call a model, access GitHub, sign evidence or issue a check status.

## Verification
- Tested against exact source commit `0422228f1b6090d3857dfc5bf36d827335efdc95`: **81/81 synthetic unit tests PASS**, full prototype Ruff lint/format PASS, clean read-only checkout.
- Docker test: no network, unprivileged user, read-only container and repository source, dropped capabilities, no production secrets, socket or host credentials, bounded CPU/RAM/PIDs.
- Audit log (protected VPS): `/var/lib/aiming-ci/evidence/pr189-worker-0422228f.log`.
- SHA256: `f784c09b4b98afc1709be76989573f0e2b5c07c61e9c3fbb5b7f779623ec8e5e`.

## Explicit risks and required next gates
1. The claim token is a **fencing mechanism, not authentication**. The caller must be an authenticated authorized worker; a compromised worker or exposed token can still spoof completion. Verify execution outside the untrusted runner, with cryptographic evidence binding the immutable SHA, sandbox policy, toolchain and exact profile.
2. The injected integer time is not trusted by itself. Production must establish monotonic/time-skew behavior across hosts, clock rollback handling, and lease renewal/watchdog. Current expiration is synthetic.
3. No trusted external job execution, worker identities, commands allowlist, resource isolation enforcement, live source re-fetch, content-addressed artifacts, receipt signatures, retry backoff or observability exists.
4. Database secure ownership, file modes, symlink resistance, migration/recovery, corruption/disk-full handling and tamper-evident audit are not complete. Never use an untrusted source checkout as the state directory.
5. The prototype retains dead-lettered entries for audit; no requeue authorization or retention/cleanup automation is implemented.
6. GitHub App authentication, Checks API, failed/success/skipped result authenticity, protected context association and a disposable E2E repo are unimplemented.
7. Eimy independent review must be tied to the new exact HEAD. Prior approvals cannot be automatically carried forward.
8. Two CodeQL findings against PR #190 still require explicit independent disposition. CLI exit code 0 does not override them.

**RELEASE HOLD**. No green required status must be emitted based on these 81 synthetic tests.
