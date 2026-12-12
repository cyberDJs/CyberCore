# Synthetic PoC evidence — 2026-12-12

## Confirmed local reference tests
- 14 policy tests passed: Johnny/Eimy synthetic identities, no MFA, wrong issuer/audience, expiry, unverified identity, unknown identity, cross environment, target scope, agent cannot self-promote.
- 6 in-memory synthetic OpenSSH user certificate tests passed: signing, matching principals, wrong principal, wrong CA, expiry, future validity.
- SOPS/age test **SKIPPED** because local `sops`/`age-keygen` executables are not available. No encryption round-trip has been verified.
- Local source bundle (not an exact-byte reproduction of GitHub branch source) is available separately. The GitHub-committed PoC must undergo independent exact-HEAD verification; no false PASS for it.

## Execution boundaries
Only synthetic ephemeral keys and fixtures; no production SSH services, cert trust anchors, private keys, secrets, human account grants, root access, MCP or CI services were modified. No automated rollout or merge was performed.

## Follow-up verification
1. Fetch exact branch SHA and run `python -m unittest discover -p 'test_*.py' -v` on those exact bytes.
2. Run SOPS/age round-trip in isolated reproducible environment, ensure no plaintext leaks to logs.
3. Independently validate security model against existing CyberCore trusted-ingress contract.
4. Obtain Eimy independent review and required CI/CodeQL gates, or keep Draft/HOLD.
5. Before any production planning, document out-of-band recovery, CA trust distribution and per-host rollback.
