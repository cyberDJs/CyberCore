# AIMING CI local CAS witness prototype — 2026-12-13

**Status: DRAFT / HOLD. Local concurrency mechanism, not independent/rollback-resistant witness.**

Stacked on PR #196 exact SHA `650f0f1e4272d6a88e55770ad340e8dfb8a97c85`.

## Functionality

- `witness_cas_candidate.py` atomically compares the expected prior checkpoint sequence and tip against the latest committed row before inserting the candidate.
- Uses SQLite `BEGIN IMMEDIATE`, unique sequence/tip/run ID, `synchronous=FULL`, and fails closed on stale/forked values or inaccessible database.
- `test_witness_cas_candidate.py` covers normal progression, replay, stale fork, wrong candidate, malformed storage, and six concurrent writes where exactly one succeeds.
- Crucial adversarial test **demonstrates rollback vulnerability**: a local actor with SQLite write access deletes the stored history and can then insert from genesis again. Therefore these test results **do not** show tamper resistance or an independently governed witness.

## Exact SHA evidence

At candidate HEAD `9e9cd9fbb04d8f2981cce9a72da9b43c711b52d4`, **275/275** complete local PoC tests PASS in offline, non-root, read-only Mac Docker container with clean detached checkout. Only a synthetic candidate ledger was used. No production service or key.

## Required future production boundary

A real witness must operate under a distinct trust principal on separately protected infrastructure; authenticate each append request, enforce atomically increasing sequence and prior tip, persist immutable checkpoints beyond backup/restore rollback, prevent forks and replay, and support independently reproducible recovery plus protected key rollover. Do not treat SQLite constraints, a chained hash, or a GitHub comment as a protected external trust anchor. Current local code emits only `HOLD` or `REJECT`, never authorization to publish required GitHub Checks.

All seven required GitHub contexts, real CodeQL, signed execution attestation, event intake, independent release review, publisher E2E and safe ruleset transition still block production. No merge, deployed listener, secret, billing action, GitHub App scope expansion, PASS status or ruleset change.
