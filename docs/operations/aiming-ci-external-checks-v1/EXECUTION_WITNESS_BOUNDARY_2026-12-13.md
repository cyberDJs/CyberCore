# AIMING CI: operator-observed execution contract (2026-12-13)

**Status: offline validation contract only / HOLD.** No production witness identity or source attestation is claimed.

## Added

- `poc/aiming-ci-external-checks/execution_witness_policy.py` introduces a strict allowlisted, bounded local observation consistency contract. It requires exact pre- and post-run commit SHA, exact pre- and post-run immutable image ID, fixed profile `poc-unittest`, real integer zero exit, completed process, no timeout/truncation, clean detached checkout, no network/credentials, non-root sandbox, read-only source, container removal and a complete <=1MiB captured log SHA256.
- `test_execution_witness_policy.py` covers altered SHA/image/profile, failed/boolean exit, aborted/timed-out process, log truncation/tampering, overflow and every missing sandbox guard.
- Even an entirely consistent set of self-reported claims returns **`HOLD: consistency_only_requires_independent_witness_identity`**. A compromised worker could claim any boolean; these fields are NOT trusted until a distinct host controller independently witnesses them and records verifiable provenance.

## Distinct safety boundaries for future operation

1. **Untrusted pull request source** is mounted read-only into a nonroot Docker container. Never execute PR-authored operator code, Git hooks or scripts directly on the shared Mac/VPS host. The host controller must be installed and reviewed from an immutable trusted build outside the PR checkout.
2. **Trusted operator controller** must independently obtain current remote HEAD, compare clean detached checkout before/after, verify image digest and policy, invoke Docker with bounded output/timeout and mandatory sandbox cleanup; it must capture stdout/stderr and the true process exit independently. Never accept a `LocalResult` or booleans from the untrusted runner as evidence.
3. **Independent signer and ledger** must only attest verified host observations, with signing key in a separately protected principal, exact run/lease/source/image/log bindings, anti-replay ledger and secure durable evidence transfer. Current Ed25519 verifier and SQLite ledger remain PoCs and always HOLD.
4. **Separate GitHub App publisher** has been verified capable of creating one negative-only Check Run on the disposable sandbox despite billing lock, but is currently installed only there. It must not be copied to an untrusted runner or enabled for CyberCore until the external controller, signer, seven real profiles, CodeQL and release gates are independently reviewed.
5. The existing `main` ruleset's seven required checks remain active and cannot be bypassed. Branch ruleset migration, merge and deploy require separate explicit approved final gate.

**No payments, no merge, no deployment, no status emissions on CyberCore and no branch-protection change.**
