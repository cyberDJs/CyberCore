# CyberDJs: GitHub Actions billing-independent CI transition

Decision date: 2026-12-12. State: **PROPOSED FREE-FIRST MIGRATION / HOLD**.

## Financial intent and infrastructure

**Do not pay GitHub Actions, purchase runner minutes, enable paid GitHub tiers, or create a card authorization.** Continue using the existing source hosting and PR reviews. Compute and evidence are provided by equipment already authorized:

- `tasks.cyberdjs.org` existing VPS: light ingress broker, durable authenticated state and audit index only. Approx. 1.7 GiB RAM and 5 GiB free disk as last observed. **Never** build or execute untrusted PR code directly on this shared production VPS.
- `MacBookPro.home` with existing Intel CPU/32 GiB RAM and Docker VM: isolated heavy test matrix, Pyright, packaging, CodeQL scanner. Only when host is online and the operator has authorized the execution; enforce no network, read-only source, resource bounds, non-root and no host credentials/SSH agent/Docker socket in runner containers.
- Expected incremental cloud subscription fee: **0 CZK** if existing devices, electricity, disk and network suffice. Electricity, uptime and existing VPS/ISP fees are real operating costs, not claimed free.

GitHub Actions remain **billing locked**; last checked job annotation stated: `The job was not started because your account is locked due to a billing issue.` No retry should be interpreted as a code failure. Do not rely on purchasing access or changing a card.

## Live protected main ruleset, READ ONLY

`main-branch-protection`, active, ID `22291749`, requires exactly:
- `tests (python 3.11)`
- `tests (python 3.12)`
- `tests (python 3.13)`
- `tests (python 3.14)`
- `quality`
- `package`
- `codeql`

No changes have been made to this ruleset. None of the standalone local PASS results satisfy these GitHub required checks.

## Proposed distinct external contexts (NOT published)

- `aiming/tests-py311`
- `aiming/tests-py312`
- `aiming/tests-py313`
- `aiming/tests-py314`
- `aiming/quality`
- `aiming/package`
- `aiming/codeql`

These names deliberately do not shadow the seven existing GitHub Actions contexts. The offline contract `free_ci_cutover_contract.py` rejects missing checks, unrecognized repo/branch, disabled ruleset, stale/malformed SHA and any decision that attempts to automatically authorize cutover. Its sample check payload can produce only `action_required` and is **never sent to GitHub**.

## External checks capability versus currently verified permissions

GitHub's official Checks API supports creating check runs for commits through an authorized integration with `Checks: write`. The app identity must be separate from the untrusted runner, with least-privilege GitHub App installation; some documented token types support the endpoint. There is currently **no verified, working app installation token or external check publisher** for this project: the operator's read-only `GET /repos/cyberDJs/CyberCore/installation` returned HTTP 401, which is **not proof** that no app exists.

GitHub billing account lock is known to affect GitHub Actions; it has **not** been proven whether this account can create new Check Runs via a newly authorized App while locked. Test that separately in a disposable repository without putting any existing protected repo at risk.

## Ordered zero-gap transition plan (future approved operations only)

1. Complete independent Eimy **written security review** of the two CodeQL alerts at PR #190, including proof and false-positive rationale; do not silently waive them.
2. Complete authenticated worker-to-container controller and signed independently observed evidence with trusted key custody, replay prevention, exact HEAD re-fetch, source/build/toolchain policy and fail-closed negative tests. The existing verified PoC is not signed provenance.
3. Select a disposable repo authorized for test and validate GitHub App authentication, permissions, installation ID/repo scoping, Check Runs API availability despite billing lock, negative and failed check publication, delete/expire lifecycle and replays. Use **new** `aiming/*` contexts; never claim they passed when they have not.
4. Only once **all seven** external profiles have independently attested real results for exact PR HEAD, inspect old/new context provenance, run dual-gate observation. Verify external check app is the expected source in settings.
5. Present a separately approved branch-rule change transaction that replaces the seven legacy billing-blocked required checks with seven equivalent external checks. Verify the protection continuously, no temporary removal of required checks, no bypass and documented rollback. Stop on any impossible zero-gap transition, provider limitation or unverified control.
6. Merge/deploy need new separate scope authorization and independently verified E2E outcomes, not simply previous broad implementation consent.

## Explicit NO-GOs
- No payment, bank card, new paid subscription or GitHub Actions spend.
- No publishing a `success` check with fake or synthetic evidence; no spoofing existing `tests (...) / quality / package / codeql` contexts.
- No executing untrusted PR scripts on VPS/macOS hosts outside genuinely isolated Linux containers.
- No GitHub App private keys inside a PR checkout, shared worker workspace, container or audit logs.
- No automatic merge, production deployment, or editing `main` ruleset without explicit final scope approval.

This file is a plan and test contract, **not** authorization for an external mutation or claim that GitHub billing lock is bypassed.
