# AIMING CI — operator-managed real Docker E2E (2026-12-12)

Status: **LOCAL EXPERIMENT / NO TRUSTED ATTESTATION / HOLD**.

## Exact source and sandbox
- Source: `cyberDJs/CyberCore`, PR #189, exact commit `69a19a0c70bd066930a291e6b78147bfd2c5cc1a`. Clean detached checkout verified before and after the test.
- Executor host: an authorized Mac operator with separate Docker Linux VM. Tested Docker image is pinned to immutable local image ID `sha256:89cc3e0c3a1991e6d018eaf0000fe23d540550940ccaca5af074a600192657c3`.
- Test sandbox: non-root `65534:65534`, `--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, bounded RAM (256 MiB), CPU (0.75) and PIDs (96), read-only source checkout, ephemeral tmpfs. No host SSH keys, Docker socket, production credentials or network.
- Synthetic SQLite queue was created on a dedicated test-only Docker volume, mounted only in coordinator stages. The test executor did **not** have access to the queue volume.

## Observed end-to-end sequence
1. An **artificial HMAC-signed** GitHub PR event for exact commit `69a19a0c...` was validated by the prototype `transactional_ingress`; the outbox atomically persisted one pending item, and `leased_worker` leased one item.
2. The operator executed the actual isolated Docker test profile on the clean checkout. **114/114 prototype tests PASS, exit 0**. SHA-256 of stdout/stderr log: `de012977e5ea41538b50508c4ffc4633707ff850e7732d9192f0dfc19ae3a68c`.
3. A separate offline coordinator container consumed the test output hash and simulated local result. Forged source SHA was rejected. A deliberate exception before the result/ack commit rolled back the entire transaction. A subsequent valid local result was written atomically with the outbox acknowledgement. Verified state: **worker `done=1`; outbox `acknowledged=1`; one local receipt with `LOCAL_SUCCESS_NOT_ATTESTED`**.
4. The source checkout remained clean. Neither experiment contacted GitHub APIs nor published a status.

## Evidence (protected operator VPS)
- `/var/lib/aiming-ci/evidence/pr189-operator-e2e-69a19a0c-real-docker-unittest.log` SHA-256 `de012977e5ea41538b50508c4ffc4633707ff850e7732d9192f0dfc19ae3a68c`.
- `/var/lib/aiming-ci/evidence/pr189-operator-e2e-69a19a0c-operator-managed-e2e.json` SHA-256 `264abdfc828dee35c8399d5a55bebdf26043837701b5f3f65ac167b531426560`.
- Hashes checked against `/var/lib/aiming-ci/evidence/SHA256SUMS.txt`.

## Release blockers
- This was a **manually orchestrated operator sequence**, not an unattended worker-to-executor implementation. The signed webhook was synthetic and no live GitHub event was accepted.
- The local result was conveyed from operator-controlled test log via environment variables. A forged `LocalResult` can still be submitted by a compromised component. **Hash equality is not provenance or independent signature-based attestation.** No result may be represented as GitHub required-check success.
- Future trusted controller must have narrow authentic worker credentials, independent PR ref re-fetch, clean exact-SHA checkout authorization, sandbox enforcement with timeout/orphan cleanup and bounded output, external attestation, secure key custody, verifiable receipt chain, explicit failure status and isolated publisher.
- The two PR #190 CodeQL findings still require explicit independent review; GitHub Actions remain blocked by provider billing lock.

**NO MERGE. NO DEPLOY. NO CHECK RUNS PUBLISHED. NO RULESET EDIT. Eimy independent review requested on the new PR #189 HEAD.**
