#!/usr/bin/env python3
"""One-way, allowlisted GitHub -> Vikunja issue import. Dry-run by default.

No changes to GitHub. No deletion, closure, reassignment, or edits to pre-existing tasks.
Only creates missing tasks in an explicitly designated Vikunja project.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

ALLOWED_REPOS = ("cyberDJs/CyberCore", "cyberDJs/CyberSKILLS")
MARKER_RE = re.compile(r"<!-- github-issue:([^#>]+)#([0-9]+) -->")
MAX_PAGES = 20


def fetch_json(url, token=None):
    if not url.startswith("https://"):
        raise ValueError("HTTPS required")
    headers = {"Accept": "application/json", "User-Agent": "cyberdjs-vikunja-sync/0.1"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.load(response)


def github_open_issues(repo, token=None):
    if repo not in ALLOWED_REPOS:
        raise ValueError("Repository not allowlisted")
    owner, name = repo.split("/")
    all_issues = []
    for page in range(1, MAX_PAGES + 1):
        url = f"https://api.github.com/repos/{owner}/{name}/issues?state=open&per_page=100&page={page}"
        page_items = fetch_json(url, token)
        if not isinstance(page_items, list):
            raise ValueError("Unexpected GitHub response")
        all_issues.extend(x for x in page_items if "pull_request" not in x)
        if len(page_items) < 100:
            return all_issues
    raise RuntimeError("Pagination cap hit; refusing incomplete synchronization")


def issue_marker(repo, number):
    return f"<!-- github-issue:{repo}#{int(number)} -->"


def task_payload(repo, issue):
    number = int(issue["number"])
    title = str(issue["title"]).strip()[:250]
    url = f"https://github.com/{repo}/issues/{number}"
    # Do not import comments, private issue bodies, user identities, or arbitrary Markdown.
    return {"title": f"[{repo.split('/')[-1]} #{number}] {title}",
            "description": f"Source of truth: {url}\n\n{issue_marker(repo, number)}"}


def list_project_tasks(base_url, project_id, token):
    found = []
    for page in range(1, MAX_PAGES + 1):
        endpoint = f"{base_url}/api/v2/projects/{project_id}/tasks?page={page}&per_page=50"
        response = fetch_json(endpoint, token)
        if not isinstance(response, dict) or not isinstance(response.get("items"), list):
            raise ValueError("Unexpected Vikunja v2 pagination response")
        found.extend(response["items"])
        if page >= response.get("total_pages", 0):
            return found
    raise RuntimeError("Vikunja pagination cap hit")


def matching_marker(description):
    match = MARKER_RE.search(description or "")
    return (match.group(1), int(match.group(2))) if match else None


def build_plan(issues_by_repo, existing_tasks):
    seen = {key for task in existing_tasks
            if (key := matching_marker(task.get("description", ""))) is not None}
    pending = []
    for repo, issues in issues_by_repo.items():
        for issue in issues:
            key = (repo, int(issue["number"]))
            if key not in seen:
                pending.append(task_payload(repo, issue))
                seen.add(key)
    return pending


def create_vikunja_task(base_url, project_id, token, payload):
    endpoint = f"{base_url}/api/v2/projects/{project_id}/tasks"
    request = urllib.request.Request(
        endpoint, data=json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        method="POST")
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", type=int, help="Dedicated shared Vikunja project ID")
    parser.add_argument("--base-url", default="https://tasks.cyberdjs.org")
    parser.add_argument("--apply", action="store_true", help="Create missing tasks only")
    parser.add_argument("--max-create", type=int, default=1, help="Max new tasks in an apply run (default 1 for canary)")
    args = parser.parse_args(argv)
    if args.base_url != "https://tasks.cyberdjs.org":
        parser.error("Unexpected Vikunja host")
    github_token = os.getenv("GITHUB_TOKEN")
    vikunja_token = os.getenv("VIKUNJA_TOKEN")
    if args.apply and (not args.project_id or not vikunja_token or not github_token):
        parser.error("--apply requires --project-id, VIKUNJA_TOKEN, and GITHUB_TOKEN")
    if args.project_id is not None and args.project_id != 4:
        parser.error("Only explicitly verified team project ID 4 is allowed")
    if args.max_create < 1 or args.max_create > 20:
        parser.error("--max-create must be 1..20")
    issues_by_repo = {repo: github_open_issues(repo, github_token)
                      for repo in ALLOWED_REPOS}
    existing = (list_project_tasks(args.base_url, args.project_id, vikunja_token)
                if args.project_id and vikunja_token else [])
    if args.apply and existing is None:
        raise RuntimeError("Cannot verify destination")
    plan = build_plan(issues_by_repo, existing)
    print(json.dumps({"mode": "apply" if args.apply else "dry-run",
                      "issues": {k: len(v) for k, v in issues_by_repo.items()},
                      "missing_tasks": len(plan),
                      "tasks": plan if not args.apply else []}, ensure_ascii=False))
    if args.apply:
        # Fail closed on any API error; never retry uncertain writes automatically.
        for task in plan[:args.max_create]:
            create_vikunja_task(args.base_url, args.project_id, vikunja_token, task)


if __name__ == "__main__":
    try:
        main()
    except (urllib.error.URLError, ValueError, RuntimeError) as exc:
        print(f"sync error: {exc}", file=sys.stderr)
        sys.exit(1)
