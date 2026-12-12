# AIMING CI: Ed25519 signed local receipt verification (PoC)

**Status: HOLD. No signed execution attestation or external GitHub status issuer exists.**

## Scope and trust boundary

`poc/aiming-ci-external-checks/signed_receipt_preflight.py` validates a signed canonical JSON receipt using the Ed25519 public key supplied by trusted operator policy **outside** the untrusted runner.

The receipt is bound to:
- explicit `cyberdjs/aiming-local-receipt/v1` signature domain separator;
- exact repository `cyberDJs/CyberCore`, immutable 40-hex source commit and immutable 64-hex Docker image ID;
- exact `poc-unittest` profile, SHA-256 delivery ID hash, SHA-256 claim-token hash, attempt and unique run ID;
- observed local exit code zero, a restricted `LOCAL_SUCCESS_NOT_ATTESTED` decision and the SHA-256 of provided raw log bytes.

Inputs are strictly size-bounded; noncanonical JSON, unknown fields, wrong public key, wrong signature, wrong log, wrong source/lease/image/run identity or nonzero result fail closed.

A **valid** signature returns `HOLD: signed_consistency_only_requires_independent_attestation`, never `PASS`, `success` or `PUBLISH_ALLOWED`. This is a consistency verifier, not authority to mark GitHub checks green.

## Tests

`test_signed_receipt_preflight.py` generates ephemeral Ed25519 test keys in-process and exercises valid signatures, key spoofing, log tampering, source/image/lease/run binding, altered outcomes, noncanonical JSON, extra fields and bound violations. No production keys are generated, requested or stored.

## Missing security and release gates

1. **Key custody:** only a separately authorized trusted controller may sign; the untrusted Docker runner must never hold a private signing key. Public-key policy, rotation/revocation, issuer identity and key-ID pinning are not implemented.
2. **Authenticity of execution:** a signed value attests only that the signer signed those bytes; the verifier cannot infer that the sender actually executed a genuine sandbox or that the logs represent all output. The trusted signer must independently observe Docker exit, enforce isolation and hash captured evidence.
3. **Anti-replay:** the run ID/lease binding is checked against externally supplied expected values but no durable receipt nonce registry is in this module. Enforce replay protection and authorization in a separate trusted controller.
4. **Artifact custody:** no immutable, append-only evidence store or signature-verified cross-host transfer. Current audit hashes are not protected by an independent signing authority.
5. **No production plumbing:** no authenticated live webhook, verified GitHub re-fetch/authorization, worker-to-Docker daemon/host-isolated controller, trusted remote agent identity, GitHub App or Check Runs publisher.
6. **No ruleset bypass:** the billing-blocked Actions required checks remain failing. CodeQL PR #190 alerts require independent disposition. Independent Eimy security review is required for every new PR #189 HEAD.

**Release verdict: HOLD; no merge, deployment, Check Runs/status publishing, real key creation, ruleset change or paid infrastructure.**
