# AIMING CI — source/execution binding candidate (2026-12-13)

**Status: REVIEW ONLY / HOLD.** Stacked on PR #193 (SHA `bad7cce0e1c5faacf2981025fac1ca165ac6dc87`).

## What was implemented

- Separate fail-closed sequencing module `source_execution_binding.py`, dependency-injected for trusted operator use.
- Requires matching canonical GitHub PR source identity before running a local controller and again after its completion.
- Rejects source updates, missing or mismatched repo/PR/branch, failed execution, invalid log digest, container cleanup failure, unexpected `PASS` values, or postflight API errors.
- Returns `HOLD` even on success. **No trusted attestation, cryptographic signature, deployment or status publication.**
- 15 synthetic test cases. On SHA `0a0769acbbabab2e9271940956604ae136c18fc6`, full PoC suite **247/247 PASS**, in network-disabled, non-root, read-only Mac Docker container with a clean checkout. This is not the seven-context protected CI suite.

## Trust boundaries and missing safeguards

1. The source-gate and local-controller callables are trusted dependencies **only if installed and verified outside the PR checkout**; dependency injection does not authenticate them. Never execute PR-authored operator code as a privileged controller.
2. The current GitHub API gate authenticates TLS and checks API fields but does not authenticate events, certify Git commit signatures, or provide an independently signed provenance chain. A compromised CA, proxy, host or GitHub credential can undermine this candidate.
3. Before/after remote checks still leave an execution-time window, and a GitHub branch can move and move back during the run. Future trusted scheduler must bind a specific immutable event ID, delivery ID, repository ID, exact commit and checkout object lineage, plus replay protection.
4. Controller's log digest is a consistency claim. No independently protected signer, durable append-only evidence store or trustworthy remote attestation has yet been integrated.
5. The Docker host must be dedicated and isolated; Docker socket/daemon access grants host-level privilege. Current Mac runs are lab evidence only.
6. GitHub App presently only has sandbox scope. Never publish `success` check runs for CyberCore based on these local tests.
7. Full Python 3.11–3.14, quality, package, real CodeQL, independent current-HEAD security review, protected ruleset cutover and rollback tests all remain required.

## Executed evidence

- Live read-only GitHub REST provenance check against PR #193 exact HEAD `bad7cce0e1c5faacf2981025fac1ca165ac6dc87` returned `VerifiedSource(... verdict='HOLD')`.
- Isolated offline full PoC tests on `0a0769acbbabab2e9271940956604ae136c18fc6`: **247/247 PASS**.
- Previous real Mac Docker controller E2E on PR #192 `b297dfdc...`: exit 0, correct `HOLD`, container cleanup confirmed. This is historical evidence from a different SHA, not full E2E for this new stacked branch.

## Release gate

Require independent Eimy technical/security review bound to the latest SHA; trusted, immutable controller build and verified signer's separate identity; authenticated event-to-run binding and replay ledger; real multi-profile CI/CodeQL; safe GitHub App checks publishing and verified protection migration with rollback. **No merge or production rollout authorized by this draft.**
