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

## Verified production upgrade (2026-12-12 UTC)

- Production tasks.cyberdjs.org upgraded Vikunja v2.5.0 to v2.8.0 with pinned image SHA256 35d937baf3b5d5803bed6b9e11d007448b7b536df9e4346dc35551e1072636c3.
- Verified fresh consistent PostgreSQL backup, SHA256 checks, off-host copy, isolated restore, and database/table row counts before production change.
- Restored test DB migrated to v2.8.0 and ran the app successfully. The original v2.5.0 app also successfully restarted against the migrated test DB in an isolated rollback smoke test.
- Before production deployment, app was stopped and another DB/config/files backup taken. Old compose and image retained.
- Production v2.8.0 API returned HTTP 200 on HTTPS. Migration succeeded; 2 users, 4 projects, 5 tasks, 2 team memberships, 1 team-project grant preserved. Other containers running.
- Production API token count = 0; project 4 task count = 0; unauthenticated API request denied (401). No sync task, API secret, or periodic job deployed.
- QA containers/networks/volumes removed after tests. Off-host encrypted archive remains. FileVault disabled on Mac and temporary plaintext backup copies remain: follow up under scoped approval.
- Integration remains HOLD until dedicated service identity, minimally scoped API token and project 4 membership are explicitly approved, tested and safely stored.

## 2026-12-12 late verification: bot-account gate

- Read-only inspection of live Vikunja v2.8.0 OpenAPI confirms native bot accounts via POST /api/v2/user/bots; bot usernames must start with `bot-`; API tokens support bot ownership via `owner_id`.
- Current users are still `horsedriver` and `Eimy` only; no API tokens; shared project 4 has zero imported tasks. The previous administrative CLI attempt to create `cyberdjs-sync` returned exit status 1; the captured output did not include a safe diagnostic. Do not retry blindly or claim it succeeded.
- Updated importer to use `GET /api/v2/projects/4/tasks` with `PaginatedTask.items` and `total_pages` and `POST /api/v2/projects/4/tasks`. The old v1-list/PUT contract was incorrect for v2.8.0.
- Offline regression tests PASS 9/9. Authenticated GitHub-only dry-run PASS: CyberCore 5, CyberSKILLS 0. No destination API calls occurred because VIKUNJA_TOKEN is absent.
- Recommended identity is `bot-cyberdjs-sync`, not a password-sharing human user. Create using an authenticated Vikunja owner and grant only team project 4 membership. Confirm rights on projects 1/2/3 are denied before any write.
- Security gate remains HOLD: no unauthenticated service identity creation, direct database inserts, exposing credentials in chat, or retrying failed side-effecting calls. No API token, canary, recurring scheduling, merge or deployment yet.

## Pre-deploy gates
1. Independent code review and offline tests including pagination, idempotency, permission denials, rate limiting, partial failure, and duplicate protection.
2. Create dedicated `CyberDJs GitHub Issues` project, never expose Inbox or DeepSELF.
3. Create a least-privilege Vikunja API token with permission only to read/create tasks in that shared project; use a read-scoped GitHub credential.
4. Save tokens in approved root-only secret storage and configure systemd execution sandbox, no shell history or evidence with secrets.
5. Dry-run against live APIs and inspect issue selection and destination project, then controlled canary of one issue.
6. Independent validation of Eimy account ownership, invite to **team project only**, with her consent and least-privilege membership.
7. Only then enable recurrence; verify duplicate-free two consecutive runs, errors/alerts, and rollback (disable worker, retain data).

Stop on an unknown API error or unexpected project ID; no automatic retries of ambiguous create results. No merge or deploy before these gates are evidenced.
