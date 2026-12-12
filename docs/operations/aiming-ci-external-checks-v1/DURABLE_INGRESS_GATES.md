# AIMING CI signed webhook ingress + replay v1 — synthetic prototype

State: **DRAFT / HOLD**. No public webhook server, live event delivery, GitHub App, production credential, status publisher, ruleset change or deploy.

## Current code
- `webhook_preflight.py`: checks payload bound, HMAC-SHA256, delivery format, GitHub PR event/action, repository ID/name, installation ID, base main and 40-character head SHA. A signed payload remains an untrusted candidate until a trusted GitHub ref is independently fetched.
- `durable_replay.py`: SQLite `BEGIN IMMEDIATE` transaction reserves a SHA-256 digest of an authenticated delivery ID; duplicate/resubmitted messages do not receive a new reservation. The ledger contains only delivery/payload hashes, not the webhook secret. A broken or inaccessible store fails closed.
- `authenticated_ingress.py`: only after successful candidate signature/source validation does the program touch the durable ledger. A valid new event results in HOLD, never PUBLISH_ALLOWED.
- Tests use synthetic signatures and isolated temporary SQLite files, with restart, concurrent duplicates, same ID/new payload, corrupt/unavailable DB, bad HMAC, source spoofing and missing key negatives.

## Explicit risks and next gates
1. A reservation is **not** durable delivery. A crash after reservation but before dispatch permanently loses the task. Production must implement transactional SQLite outbox + reservation in the same commit, with retries and idempotent downstream dispatch.
2. SQLite path, ownership, permissions, symlink resistance, backups, atomic persistence and storage exhaustion need a dedicated trusted state directory and threat model. This PoC does not establish that.
3. Reserve only authenticated GitHub deliveries. Authenticate GitHub App installation and repository identities against the live API, including immutable PR/head/base info. Never execute arbitrary PR source from event data.
4. Production replay needs TTL/retention, robust monotonic behavior, schema migrations, multiple-process contention tests, recovery after disk failure, backup and tamper-evident audit logging.
5. The runner must be separate from the event collector, cannot read GitHub App private signing keys, and cannot publish its own check statuses.
6. Test the GitHub App Checks API with a throwaway repo and real identity controls, exact SHA binding, negative result reporting and independent execution attestation. Do not impersonate legacy Actions checks.
7. Actual required GitHub checks and existing `main` ruleset remain unchanged. The two CodeQL alerts reported for PR #190 still require an independent explicit disposition.
8. Eimy review must occur on the current HEAD; earlier APPROVED review predates these changes.

**No green GitHub status may be issued based on these 49 synthetic tests.**
