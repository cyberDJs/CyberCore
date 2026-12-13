# AIMING CI evidence anchor proposal — 2026-12-13

**Status: REVIEW CANDIDATE / HOLD.** Stacked on PR #195 exact head `c3722768fbb70d3eebd652b98bcaa5a962be8b8d`.

## Implemented

`evidence_anchor_candidate.py` is a read-only deterministic SHA256 chain-tip proposal calculator. Inputs are an **externally pinned** sequence and tip, bounded receipt bytes, signature bytes and run ID. It uses a versioned domain separator and length-delimited fields. The only possible positive verdict is **HOLD**, with a proposed next sequence and digest. Nothing is signed, written, uploaded, published or promoted.

`test_evidence_anchor_candidate.py` covers deterministic chain continuity, changes in signature/receipt/run ID, rejected invalid genesis/sequence/tip/signature/receipt/run ID, and HOLD-only outcome. At exact SHA `9e452cffe735821b3f8c5b4108e24285ed4cb47c`, the full PoC suite passed **265/265** in isolated non-root offline Mac Docker, read-only clean checkout.

## Explicit non-guarantees

- The chain is **not tamper-evident across restores or attackers controlling both the local ledger and its anchor**. A separately managed, authenticated, rollback-resistant witness must enforce a compare-and-swap on the exact sequence and previous digest, and durably retain immutable history.
- A malicious caller can replay the same prior checkpoint and produce the same next candidate; only a genuine external witness can reject duplicate advancement or fork.
- The module does **not verify Ed25519 signatures**, operator custody, GitHub event delivery, Docker host isolation, actual execution, or completeness of evidence. Its input receipt/signature MUST be validated with existing independent gates before the candidate is submitted to a witness.
- No production signer or externally anchored witness exists as a result of this change. A trusted public key must be pinned out-of-band and never accepted from an untrusted runner.
- No authority to convert HOLD into a GitHub Checks API success or satisfy required check contexts. Full seven-context matrix/CodeQL, independent review, hardened publisher, secure handoff and rollback remain separate release gates.

## Security work required before any production usage

1. Deploy an independently governed append-only witness with protected signing/verifying identities, atomic monotonic sequence/CAS, independent durable backup and safe disaster-recovery behavior.
2. Prove adversarial tests for concurrent proposals, ledger rollback, simulated disk corruption, witness unavailability, mismatched key rotation and compromise, recovery and replay after restore.
3. Bind authenticated GitHub event delivery and immutable per-run source/image provenance to independently witnessed operator exit/log, and separately review no-bypass publisher and required checks.
4. Preserve all currently active GitHub branch rules. No bypass, merges, deployment, app permission changes or billing changes as part of this Draft.

**Positive local consistency is not independently attested execution. Release HOLD.**
