# AIMING CI canonical PR provenance preflight — review candidate

**Status: Draft / HOLD, no production deployment or GitHub Check Runs.**

## Scope and evidence

Stacked on approved PR #192 commit `b297dfdc05bbd960751fe0e149783faa88218d16`. Adds `remote_pr_provenance.py` and offline negative tests; the preflight is intentionally separate from the existing host-controller entrypoint. In the approved isolated Mac Docker checkout, exact SHA `87874869d3ca19448b95c920b83a0363a738fbd2` passed **232/232** prototype tests with zero failures and clean source checkout.

## Trust boundaries and limitations

- Read-only HTTPS GitHub REST API request pinned to `api.github.com`, fixed repository name and numeric repository ID, exact PR number, expected 40-character commit SHA, both source/target repo IDs and exact base branch. Rejects redirects, unexpected URL, non-200, malformed JSON, oversized response and closed PR.
- TLS authenticates the API endpoint under the trusted OS CA chain. It does **not** authenticate webhook delivery, verify signed GitHub events, guarantee upstream Git signatures or independently attest the CI execution.
- A malicious local process or credentialed proxy, compromised system trust store or changed GitHub PR after the preflight can undermine the result. The host controller must re-check the authoritative SHA immediately before and after the execution and pin remote event identity plus immutable checkout provenance.
- Public repository only; the unauthenticated GitHub API may rate-limit. On any failure hold execution, never downgrade to local origin evidence.
- The verifier returns `HOLD` even with matching source. No success status can be emitted until an independently reviewed signing and publisher release gate is established.

## Outstanding gates before release

1. Independent Eimy security review on the *new* exact HEAD.
2. Safe trusted host integration (not executed from an untrusted PR tree), no credentials mounted, true immutable remote checkout and image provenance.
3. Run real TLS-positive, GitHub PR move and MITM/redirect/error negative integration tests with safe fixtures; validate off-box signer and anti-replay ledger.
4. Execute seven mandated required contexts including real CodeQL against exact heads and verify GitHub App publishing end-to-end in disposable sandbox.
5. Separate review of no-gap ruleset changes and rollback, with no bypass.

No merge, production deploy, billing adjustment, new credentials, branch-protection change or CyberCore success statuses.
