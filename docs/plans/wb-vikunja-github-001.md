# WB-VIKUNJA-GITHUB-001 — staged rollout

Scope: dedicated shared CyberDJs project only. This branch is **not deployed**.

## Verified baseline (2026-12-12)
- Production: https://tasks.cyberdjs.org; Vikunja v2.5.0; HTTPS/API healthy.
- Current users: one (horsedriver); projects: 1 Inbox, 2 DeepSELF A/B Test; 5 tasks.
- Eimy has no verified Vikunja account or sharing grants.
- Existing projects **must remain private**. Do not select project ID 1 or 2.
- CyberCore GitHub issues currently exist; CyberSKILLS open issue count currently zero.

## Intended implementation
- `tools/vikunja_github_issue_sync.py`: read-only GitHub issue fetch (allowlisted repos), ignores PRs, paginates, creates only missing tasks.
- Unique identity marker `<!-- github-issue:owner/repo#number -->`; re-running skips previously imported tasks.
- No issue/task deletion, no modification of existing tasks, no GitHub writes, no automatic scheduling.
- Apply requires `GITHUB_TOKEN`, `VIKUNJA_TOKEN`, and an **explicit dedicated team project ID greater than 2**.
- Default is dry-run. No API credentials should appear in CLI arguments, logs, PRs or tracked files.

## 2026-12-12 verification update

- Authenticated GitHub CLI on operator Mac used for **read-only dry-run**: CyberCore 5 open issues; CyberSKILLS 0; five planned imports.
- The seven isolated unit tests and Python compilation passed on the updated PR head. This is not a full integration or production PASS.
- Dedicated shared project ID 4 exists and is team-shared with Eimy. No writes or scheduling done.
- Vikunja v2.5.0 falls within published GHSA-9rg3-v78m-26q8 (token-scoped task expand access); patched in v2.6.0. Treat as a security gate: **do not activate integration tokens or sync in production** until an upgrade to a verified patched version or independently approved least-privilege bot-user mitigation is completed.
- The script is now hard-bound to project ID 4 and defaults to at most one create on apply, with no automatic retries.
- Live destination API list, write permissions, idempotency against actual Vikunja, and Eimy project visibility have not been independently proven end-to-end.
- No service tokens have been requested in chat, created, or distributed; no full data import has occurred.

## Pre-deploy gates
1. Independent code review and offline tests including pagination, idempotency, permission denials, rate limiting, partial failure, and duplicate protection.
2. Create dedicated `CyberDJs GitHub Issues` project, never expose Inbox or DeepSELF.
3. Create a least-privilege Vikunja API token with permission only to read/create tasks in that shared project; use a read-scoped GitHub credential.
4. Save tokens in approved root-only secret storage and configure systemd execution sandbox, no shell history or evidence with secrets.
5. Dry-run against live APIs and inspect issue selection and destination project, then controlled canary of one issue.
6. Independent validation of Eimy account ownership, invite to **team project only**, with her consent and least-privilege membership.
7. Only then enable recurrence; verify duplicate-free two consecutive runs, errors/alerts, and rollback (disable worker, retain data).

Stop on an unknown API error or unexpected project ID; no automatic retries of ambiguous create results. No merge or deploy before these gates are evidenced.
