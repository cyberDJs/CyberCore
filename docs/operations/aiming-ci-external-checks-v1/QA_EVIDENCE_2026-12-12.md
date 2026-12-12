# AIMING CI v1 — isolated full-workflow parity investigation

Date: 2026-12-12. Host: tasks.cyberdjs.org. Source HEAD evaluated: `3c0207c944e5dc82deff5e7df857f57f44e14dde`. State: **HOLD**.

## Verified controls
- Full source `python -m ruff check src tests`: PASS.
- Full source `python -m ruff format --check src tests`: PASS (310 files).
- `bash -n scripts/caser41_preflight.sh`: PASS after adding bash to a test-only image.
- `python -m build --no-isolation`: PASS, wheel `cybercore-0.1.0-py3-none-any.whl` and sdist `cybercore-0.1.0.tar.gz`.
- Wheel installed in a synthetic temp directory and smoke-tested `cybercore --help`, `cyberdjs-room-mcp --help`, `python -m cybercore --help` through Python interpreter wrappers: PASS. Direct executable launch failed under the sandbox's /tmp execution permissions, so direct invocation parity is NOT VERIFIED.
- Full `python -m pytest -q` on Python 3.12.16 and Alpine-based isolated image: **1752 passed, 4 failed, 1 skipped, 2 cache warnings, 43.75 seconds**. Read-only checkout and no network.
- Pyright v1.1.414 encountered Node.js heap OOM under 512 MiB memory limit; whole quality job **NOT PASS**.

## Four failed tests
1. `tests/test_governed_runner.py::test_positive_policy_rejects_non_runtime_executable` — `/bin/echo` resolved to Alpine BusyBox, not independent coreutils executable; wrong expected denial reason.
2. `tests/test_governed_runner.py::test_detects_in_place_executable_replacement` — test-generated executable on noexec temporary mount unavailable.
3. `tests/test_governed_runner_security_repairs.py::test_strict_mode_rejects_absolute_python_impostor_outside_trusted_path` — same noexec temporary mount effect.
4. `tests/test_room_broker.py::test_broker_peer_uid_gate_rejects_mismatched_uid` — server returned empty response, client raised `broker returned no valid response`, but test required `failed or was rejected`. **Further investigation required; not waived**.

## Controlled environment-only retry
Created a distinct test-only Alpine derivative containing `coreutils` and remounted ONLY isolated test `/tmp` with `exec`. Retested all four tests, no application code or tests modified: **3 passed, 1 failed**. The surviving failure is the broker peer UID gate test. The changes increase test-container execution capability; they must never expose untrusted code to host mounts or production credentials.

## Remaining required checks
- True Ubuntu 24.04 or verified semantic equivalent runtime for the full Python 3.11/3.12/3.13/3.14 matrix; no results claimed for 3.11/3.13/3.14.
- Full `quality` including Pyright under adequate *isolated* memory without starving the shared VPS.
- Package executable parity (or independently approved alternate contract).
- Real CodeQL CLI Python security-extended scan and security-alert decision.
- Cryptographically authenticated runner provenance and actual GitHub App Check Runs E2E; no credentials or App configured yet.

## Governance
All test jobs used an ephemeral non-root Docker runner with no network, no host Docker socket, no production secrets, read-only source, limited CPU/RAM. One `/tmp exec` experiment was confined to its synthetic test container. No production service/SSH/secret/branch protection/billing settings changed. No actual GitHub Check Runs published. Do not mark the legacy required check contexts green. Keep PR Draft/HOLD.

## Ownership and next actions
- Implementer Johnny AI: provide exact-SHA report and request independent review.
- Eimy/eimyroot: independently examine the peer-UID behavior and source-to-evidence binding; do not treat prior PR #188 approval as approval of #189.
- Infrastructure: provision/choose a separate sufficiently isolated Ubuntu-compatible CI executor for Pyright and CodeQL, size it from actual measurement.
- Admin: separately authorize GitHub App and protected ruleset transition only after a truthful end-to-end Check Runs pilot.
