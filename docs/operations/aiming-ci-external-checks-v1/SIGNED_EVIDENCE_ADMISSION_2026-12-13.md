# AIMING CI signed evidence admission candidate — 2026-12-13

**Status: DRAFT / HOLD, no production authority.**

This stage builds on PR #194 exact HEAD `a39dd4a904d4ae9996c07a0dbc1afb31f91ef595` and adds a small adapter between a locally observed source-bound HOLD result, existing Ed25519 receipt verification, and the atomic SQLite single-use replay ledger.

## Implementation and evidence

- `signed_evidence_admission.py`: require matching source SHA, immutable image ID, profile, observed HOLD verdict and SHA256 of bounded log bytes before delegating to the existing signed receipt + replay ledger.
- `test_signed_evidence_admission.py`: synthetic signed receipt accepted only as HOLD, exact replay rejection, wrong source, tampered log, wrong public key and forged PASS rejection.
- Exact candidate SHA `f4263a4ac66930f3c4e1121904729d4394355d8b` passed **253/253 prototype tests** in the Mac's isolated nonroot offline Docker container, read-only clean checkout. Tests use synthetic ephemeral signing keys only.

## Security limitations and unresolved release gates

1. **This adapter does not generate, hold or authenticate a real signing key.** Its caller-supplied observed result could be forged without independently witnessed host measurements.
2. The public verification key MUST be supplied from a separate protected policy registry; it cannot be trusted if provided by an untrusted PR runner. No production key generated or copied.
3. SQLite single-use durability depends on separate protection of the filesystem, concurrent access and backup/restore policy. Anti-replay in one ledger does not prevent rollback of a compromised ledger or cross-host replay.
4. Production requires externally controlled immutable operator build, authenticated event intake and pinned identities, independently observed complete logs and container exit, separated signer privilege, durable append-only evidence store, no-gap recovery runbook and independent review.
5. Existing seven required GitHub contexts (Python 3.11–3.14, quality, package, CodeQL) remain unchanged. No check run PASS, deployment, merge or ruleset change is authorized by this prototype.

**HOLD is deliberate even on a valid signature and a never-before-seen receipt.**
