# AIMING CI: allowlisted isolated test runner prototype

Status: **POC ONLY / PR #189 HOLD**. No production service/port, GitHub App, check publisher, main branch ruleset change or merge.

## Scope of current code
`poc/aiming-ci-external-checks/isolated_profile_runner.py` is an **operator-controlled** Docker invoker, not an autonomous CI daemon. It checks:
- exact 40-character expected Git SHA in an operator-approved checked-out directory, and clean `git status` before and after;
- checkout must be below an operator-approved absolute workspace;
- immutable local Docker image ID `sha256:<64 hex>` matches Docker inspect; image tags and floating tags refused;
- profile is fixed allowlisted `poc-unittest`. No event-supplied arbitrary commands, shell expansion or generic profile execution;
- sandbox uses no network, read-only root and source, unprivileged user, `cap-drop ALL`, `no-new-privileges`, bounded RAM, CPU and PIDs, ephemeral noexec tmpfs, no host Docker socket or production credential mount.

On completion, the local result contains source SHA, image ID, exit code and combined-output SHA-256. Even exit code 0 is labeled **LOCAL_SUCCESS_NOT_ATTESTED**, never `success` or `PUBLISH_ALLOWED`.

## Isolated verification
- Twelve new synthetic negative/positive tests for invalid SHA/image ID, unapproved profile, wrong/dirty checkout, invalid image, post-run mutation and failed test exit.
- On exact commit `a6d0ef578ea25156284e034721ee3648f059b8f7` the real equivalent Docker invocation on MacBookPro.home completed **93/93 prototype tests PASS**, exit 0, clean checkout.
- Mac operator used immutable image ID `sha256:89cc3e0c3a1991e6d018eaf0000fe23d540550940ccaca5af074a600192657c3`, locally verified with Docker inspect.
- Evidence log `ci-executor-e2e-a6d0ef57.log` SHA256 `444595c8456d3c49eb66e4921781f892b6568fbfd827cfacdaa814f3fd8195b2`.

## Important limitations
1. The real Docker E2E was invoked by trusted operator shell using the same options; the **Python wrapper itself** has only synthetic/mocked runner tests. It has not yet been granted host controller execution authority. Do not execute arbitrary PR code on the trusted operator host.
2. Docker CLI and daemon integrity, malicious local Git configuration, image provenance/signing, image package integrity, transient file leak, output-volume limits, timeout/orphan cleanup and path edge cases require a separate adversarial review before any unattended use.
3. No trusted external GitHub PR/HEAD re-fetch before scheduling; the SHA is asserted by the operator's prior checkout process.
4. No signed evidence/provenance outside the worker. Result hashes alone do not authenticate the result producer; a compromised runner can forge outputs.
5. The leased SQLite worker state machine is not connected to this Docker runner; it cannot yet issue or acknowledge a real execution.
6. No trustworthy GitHub App Checks writer or E2E check publication; no test repo App approval, no transition of existing required status contexts.
7. PR #190 CodeQL security-extended alerts need explicit independent security disposition; no alert should be waived by the runner's green exit code.
8. Eimy independent code/security review is required on the exact new HEAD; prior approval does not carry forward.

**Release gate: HOLD, no merge, no deployment, no status emission, no branch protection edits.**
