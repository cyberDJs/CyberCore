# AIMING CI: single-use signed receipt replay ledger — 2026-12-13

**Status: POC / HOLD. Never emit a GitHub `success` check from this module.**

## Scope and implementation

`poc/aiming-ci-external-checks/receipt_replay_ledger.py` combines the existing `signed_receipt_preflight.verify_receipt` offline Ed25519 canonical consistency verifier with a SQLite `BEGIN IMMEDIATE` single-use receipt ledger.

The caller supplies externally pinned operator public key, raw signed receipt, signature, raw log and policy-bound exact repo/source SHA/immutable image ID/hashed delivery/hashed claim/attempt/run ID. On a signature or source mismatch the ledger rejects **without creating a new record**.

On a valid signed local result, the ledger atomically records SHA-256 digests of the signed receipt and log, with unique `run_id` and unique `(delivery_hash,attempt)`. Replays, concurrent duplicate deliveries or reused run IDs are rejected. A synthetic exception before commit rolls back the transaction. **Successful local consumption always returns `HOLD: signed_consistency_consumed_still_not_attested`.**

## Negative tests

`test_receipt_replay_ledger.py` uses ephemeral test keys only and includes: first valid local receipt remains HOLD; same signature replay; reused run/attempt; distinct retry attempt; wrong public key; altered stdout; wrong exact SHA; wrong claim token; synthetic crash/rollback; corrupt database; relative DB path; six concurrent consumers with exactly one successful one-time HOLD and five REJECT.

No real credential or GitHub Check Run is generated. This is a separate PoC from the earlier successful **negative-only** GitHub App Checks API sandbox probe.

## Remaining trust gaps

1. **Independent witnessing:** an Ed25519 signature proves signing, not actual Docker execution. A signer that copies a malicious worker's result is not independent. Protect the signing authority and require a trusted controller to observe enforced runtime isolation and capture the process exit and complete bounded logs. The PR source code itself must never be treated as the trusted host controller.
2. **Replay policy durability:** SQLite DB filesystem ownership, backups, rollback/fork detection, clock/lease authorization, atomic consistency with the primary worker outbox and crash recovery across hosts are NOT solved here. A copied or restored old database might enable stale replay.
3. **Provenance:** exact branch HEAD must be fetched from the trusted GitHub API and pinned to the snapshot before dispatch and re-verified before any future status publication. Image integrity, source remote and builder chain need independent verification.
4. **App principal:** GitHub App installed to the disposable sandbox only. The first live negative Check Run `aiming/negative-api-probe` ID `150841420443` succeeded and was independently read back. No permission currently authorizes the App to publish checks in `cyberDJs/CyberCore`.
5. **Status gating:** no component here may output `PUBLISH_ALLOWED` or `PASS`. All seven future `aiming/*` checks, complete isolated matrix and CodeQL independent disposition require proof before any separately approved branch ruleset change.

**No billing payment, merge, production deployment, credential provisioning, status emission in CyberCore or ruleset modification. Release HOLD.**
