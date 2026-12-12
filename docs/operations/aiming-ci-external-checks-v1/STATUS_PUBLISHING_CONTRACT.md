# Fail-closed publishing contract

## Prototype scope
poc/aiming-ci-external-checks/external_checks_preflight.py validates untrusted candidate evidence shape and names. It is not an issuer, signature verifier, authorization authority, or GitHub Check Run client. Even syntactically complete records result in REQUIRES_INDEPENDENT_ATTESTATION, never automatic PASS.

## State machine (future)
NEW -> SOURCE_VERIFIED -> ISOLATED_EXECUTED -> EVIDENCE_AUTHENTICATED -> INDEPENDENTLY_VERIFIED -> PUBLISH_ALLOWED -> PUBLISHED. Any missing source, wrong SHA, failed test, replay, incomplete matrix, missing CodeQL, invalid toolchain digest, expired approval, missing audit or revoked App access leads to HOLD/FAIL with NO SUCCESS check emitted.

## Seven required profiles
Python versions require full pytest and compileall, not targeted tests. Quality must run shell syntax, Ruff lint, Ruff formatting and Pyright. Package builds both artifacts and smoke tests installed wheel. CodeQL requires actual CodeQL CLI, Python security-extended queries, SARIF and alert policy. A report produced by a different SAST tool must be reported separately and never as CodeQL PASS.

## Future publisher security
Install dedicated GitHub App by authorized administrator. Limit Checks write to this repository; keep App private key out of CI containers and GitHub source. Verify signature and trusted event payload. Bind results to immutable SHA, exact app identity, toolchain digest, all required commands, and immutable externally stored evidence. Avoid public logs or disclosure of credentials. Test negative cases, tampering, skips, wrong SHA, concurrent ref updates and replay. No token stored in shell history.

## Safe transition
Independent review by Eimy and Johnny plus separately scoped admin approval BEFORE any ruleset changes. Introduce verified new contexts, prove enforcement, then replace old billing-blocked contexts in a reviewed transaction with tested rollback, no period with relaxed protection. Never silently remove required checks.

## Not implemented
No Github App installed, no Check Run written, no automated events, no branch policy mutations, no production secrets, no merge.
