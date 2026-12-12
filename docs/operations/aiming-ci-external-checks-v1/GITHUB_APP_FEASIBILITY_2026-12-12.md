# AIMING CI: GitHub App Checks API feasibility, billing-independent path

Snapshot verified: 2026-12-12; **READ-ONLY / NO REAL CHECKS WRITES / HOLD**.

## Live findings

- GitHub account `horsedriver` can authenticate via `gh`, and has repository administrative access to the public `cyberDJs/CyberCore`.
- The organization `cyberDJs` lists GitHub App installations `chatgpt-codex-connector` (installation ID 144407760) and `opencode-agent` (installation ID 148636398). This is only an observation of installed apps, **not an authorization or evidence** that either should write CI checks.
- Current `gh` identity is an OAuth user token with `gist`, `read:org`, `repo` and `workflow` scopes, **not an authenticated AIMING GitHub App installation token**. Do not copy or print tokens.
- `GET /repos/cyberDJs/CyberCore/installation` with that user token returned HTTP 401; `GET /user/installations` returned HTTP 403 (requires an authorized GitHub App user token). Neither response proves that external Check Runs are blocked by billing.
- `GET /orgs/cyberDJs/installations` worked with read-only organization metadata. Existing commit check runs readable via REST have app slug `github-actions`, not an independently proven AIMING publisher.
- The active `main-branch-protection` ruleset still requires seven original contexts; not changed.

## Official Checks API contract

GitHub documents `POST /repos/{owner}/{repo}/check-runs` for app-authorized checks with repository permission `Checks: write`. An authorized GitHub App installation principal is the intended future producer. Existing personal OAuth tokens do not qualify. An IAM-safe disposable repo test is **not yet performed**; this project's billing lock might or might not affect the endpoint.

Source: https://docs.github.com/en/rest/checks/runs
Permissions: https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps
Billing lock: https://docs.github.com/en/billing/how-tos/troubleshooting/locked-account

## Implemented offline safety gate

`poc/aiming-ci-external-checks/app_publisher_preflight.py` refuses app identity, installation ID/repo scoping, missing `Checks: write`, unverified installation token, missing disposable-repo write proof, missing independently signed evidence, missing policy approval, incorrect SHA or incomplete seven distinct `aiming/*` contexts.

**Every decision stays `HOLD` even if all supplied assertions are true**; caller claims are not trusted evidence or permission to write. No API POST endpoint or token management is implemented.

## Next separately scoped operational stage

1. Create or identify a **disposable non-protected test repository** with approval and minimal footprint, after checking repository policy and any account billing restrictions.
2. Configure a dedicated `cyberdjs-aiming-ci` GitHub App with exact repository scoping, `Checks: write`, `Metadata: read`, restricted event subscription, isolated token/key storage and explicit independent review. Avoid repurposing existing broad-access AI connectors.
3. Prove an `action_required` / negative Check Run on a synthetic commit in the disposable repository; read it back from a separate token/principal and verify app source and exact SHA. Never issue fake `success`, especially in protected CyberCore.
4. Verify billing lock behavior of **this** GitHub App endpoint with observed response. If rejected, retain local-only CI plus manual review; do not lower required checks.
5. Implement a real trusted signer/executor boundary, signed independent evidence and replay/timeout protections before any protected branch migration.
6. Obtain a separate explicit release gate approval before altering `main` ruleset or publishing in CyberCore.

No billing payments, new subscriptions, merges, deployments, credentials or GitHub Check Runs were performed.
