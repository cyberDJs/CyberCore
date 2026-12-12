# AIMING CI v1 release gates — HOLD

| Gate | State |
| --- | --- |
| Exact PR SHA verified in trusted checkout | Per run only |
| Sandbox / source and output isolation | Partial prior targeted runs |
| Full Python 3.11–3.14 suites | NOT VERIFIED |
| Full quality and package checks | NOT VERIFIED |
| Actual CodeQL CLI security-extended | NOT VERIFIED |
| Authenticated tamper-evident evidence | NOT VERIFIED |
| GitHub App for distinct check source | NOT INSTALLED/NOT VERIFIED |
| Real Checks API E2E and negative tests | NOT VERIFIED |
| Independent security review on exact HEAD | NOT DONE |
| Ruleset transition approval and rollback | NOT AUTHORIZED |
| Merge | BLOCKED |

GitHub billing lock on PR #188 was evidenced by annotation on each of eight failed jobs: "The job was not started because your account is locked due to a billing issue." No code failure is established by these jobs.

No new statuses, credentials, hooks, servers, ports, protections, billing configuration or production dependencies may change under this review-only PR.

Reviewer task: examine trusted issuer and signature model, evidence provenance, CodeQL parity and ruleset migration with zero security gap. Draft remains HOLD until all required gates pass.
