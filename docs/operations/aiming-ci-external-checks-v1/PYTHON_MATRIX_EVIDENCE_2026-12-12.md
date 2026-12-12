# External AIMING CI — Python matrix verification (2026-12-12)

## Scope and commit binding
The four full-suite executions below were against **PR #190** at exact source commit `ef2b485dac830e38320dbe6849f3f9da31ceb37a`. This branch contains a **test-only** correction for an expected Unix-socket rejection error. These results **do not** certify PR #189 at a different source SHA.

| Python | Test environment | Full pytest | compileall |
| --- | --- | --- | --- |
| 3.11.18 | Debian slim/glibc, Git and declared test dependencies | 1756 pass / 0 fail / 1 skip, 4 subtests pass | PASS |
| 3.12.16 | Alpine with GNU coreutils, bash and curated test dependencies | 1756 pass / 0 fail / 1 skip | NOT independently confirmed in the successful 3.12 run |
| 3.13.18 | Debian slim/glibc, Git and declared test dependencies | 1756 pass / 0 fail / 1 skip, 4 subtests pass | PASS |
| 3.14.11 | Debian slim/glibc, Git and declared test dependencies | 1756 pass / 0 fail / 1 skip, 4 subtests pass | PASS |

All results are isolated, offline, non-root Docker checks with no production credentials, mounted source read-only, `--network none`, `--cap-drop ALL`, `--security-opt no-new-privileges`, bounded RAM/CPU/PIDs and ephemeral writable test workspace. **Each suite still contains one skipped test; the rationale needs independent inspection**. These images do not constitute exact Ubuntu 24.04 GitHub Actions parity.

## Verified audit artifacts (protected VPS location)
- `/var/lib/aiming-ci/evidence/pr190-ef2b485d-full-py311-v3.log` SHA256 `e8125f47415f8a3371a54dd9b8a8f56a16b91f3302ea7113f860295e0dcb23a1`
- `/var/lib/aiming-ci/evidence/pr190-ef2b485d-full-py312-pids256.log` SHA256 `c729d37ae2bb923707de545ba813884ec0eabf5baeb6bcfb560f133f49e5557b`
- `/var/lib/aiming-ci/evidence/pr190-ef2b485d-full-py313.log` SHA256 `cdf2a81341ae6b409b08c05bba3c97db7afa9f6d2764c5df596b9b9cc951eb7e`
- `/var/lib/aiming-ci/evidence/pr190-ef2b485d-full-py314.log` SHA256 `5450a9ac5974f2a49c4ffc50d4fbb2681dddcfa6b0253cfb4ecd2d2dbee0f061`
- Consolidated report `/var/lib/aiming-ci/evidence/pr190-python-matrix-evidence-2026-12-12.json` SHA256 `212643389e53e3d339581279df859d15f4ea7c019e0061ba097b07c34ae64973`.

Hashes checked against `/var/lib/aiming-ci/evidence/SHA256SUMS.txt`.

## Important earlier false negatives and environment fixes
- Early 3.11 container was missing Git, MCP and LangGraph dependencies: 168 tests failed because `git` was absent. Not a source-code verdict.
- Read-only mount blocked bytecode output until `PYTHONPYCACHEPREFIX=/tmp/pycache` was used.
- Too-low container PIDs blocked temporary local Git fixture repositories.
- Pyright on earlier isolated 512 MiB Alpine runtime aborted with a Node.js heap OOM. **Quality profile remains BLOCKED**.
- `package` wheel/sdist and three Python-interpreter-wrapped CLI smoke checks passed in an earlier test, but direct executable parity was not achieved under the restricted temporary mount. Do not silently replace the required workflow without a reviewed contract.
- **Real CodeQL CLI security-extended was not run**; no alternate SAST is to be presented as CodeQL PASS.
- No GitHub App, signature-backed test provenance or Checks API end-to-end status publishing exists yet.

## Infrastructure and risk
As of the last read-only measurement, shared `tasks.cyberdjs.org` has 1.7 GiB RAM and ~5.0 GiB free disk (87% used) after building version-specific images. **Stop further large images on this host** until capacity, build-cache retention and independent runner placement are approved. Do not delete other running-service images or shared evidence to gain space.

## Governance and next gate
1. Independent Eimy review of PR #190 and this evidence, plus skipped-test rationale.
2. Use a stronger *separate* Linux executor for full Pyright and actual CodeQL before CI status publication.
3. Prove trusted event ingestion, signed evidence and Github App check publishing in a disposable test repository, not in protected CyberCore `main`.
4. Only then seek separate authorization for ruleset transition with tested rollback, never status shadowing or waived checks.

**Decision: HOLD / NO MERGE / NO DEPLOY / NO RULESET EDIT / NO SUCCESS CHECK STATUS ISSUED.**
