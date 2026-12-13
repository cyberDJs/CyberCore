# Trusted host observation controller candidate (2026-12-13)

Status: **DRAFT / HOLD**. This branch is based on PR #189 at `943c5ced9e478fddae21cdf8e55b72b64bbde969`, not main. Its controller and negative tests must be independently reviewed. There has been no production installation or external check status.

## Trust boundaries

- Install the controller **from independently reviewed immutable source outside the untrusted PR checkout** onto a dedicated ephemeral Docker host. Docker daemon access is privileged. Do not execute this operator controller from a pull-request worktree in production.
- The controller checks detached exact SHA, clean worktree and exact origin string; it does **not** authenticate a remote GitHub event or independently fetch the authoritative branch SHA. External trusted event ingestion and immutable provenance binding are still missing.
- Container is nonroot, network-disabled, source mounted read-only and resource-limited. Host-side parent path, Docker daemon, OCI image origin and runtime kernel must be separately trusted. Avoid shared production hosts, Docker sockets, SSH agents and secrets.
- Logs are limited to 1 MiB and hashed. The tool does not store a durable log, prove full stream integrity, attest the run, issue signed receipts, or publish GitHub checks.
- Every observation returns **HOLD** even when process exit is zero; execution errors throw ControllerHold. Do not reinterpret a successful unit test as trusted CI PASS.

## Review and test gates

1. Independently validate the current PR head and inspect shell/Docker arguments, inherited environment restrictions and Git provenance.
2. Run `python -m unittest discover -s poc/aiming-ci-external-checks -p test_host_observation_controller.py -v` in an approved isolated checkout, then complete full prototype regression suite.
3. Exercise real isolated Docker success, nonzero exit, timeout, log overflow, dirty checkout, daemon failure, orphan cleanup and changed image. Verify absence of container and no host secrets or writable mounts.
4. Implement a separate trusted out-of-repo event controller, verified upstream SHA and source provenance, bounded output capture, atomic durable evidence, signer separation and anti-replay.
5. Obtain independent Eimy technical/security review bound to exact HEAD. No rule migration, status publication or merge without a separate gate.

**Explicit limitations:** this is a code candidate, not an installed service. The initial local clone attempt in the ChatGPT execution container could not reach github.com (DNS); test success is **not claimed**. No secrets, production deployment, merge or ruleset modification performed.

## Bounded output amendment (2026-12-13)

- Docker CLI output now drains stdout and stderr concurrently with nonblocking selectors, max 1 MiB aggregate retained, and a monotonic timeout.
- At overflow or timeout the Docker CLI process group is killed; the named container must independently be removed and its absence confirmed. If cleanup cannot be verified, execution stays HOLD.
- Added regression cases for oversized stdout/stderr, sleeping CLI, valid dual-stream output, and invalid limits.
- **No tests have been executed for this amended HEAD on an authorized sandbox.** This is a security candidate, not an E2E result or attestation. The source/origin check only compares strings; a trusted remote SHA check and immutable controller provenance still need implementation.
