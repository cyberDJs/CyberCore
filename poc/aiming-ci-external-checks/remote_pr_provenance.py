"""Read-only authenticated-by-TLS GitHub PR HEAD preflight candidate.

Intentionally separate from the approved #192 host controller. Fetches the
canonical GitHub REST API, not git origin configuration or a webhook assertion.
This does not authenticate a webhook, sign evidence, or authorize CI PASS.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

API_ROOT = "https://api.github.com"
REPO = "cyberDJs/CyberCore"
REPO_ID = 1293457471
SHA = re.compile(r"[0-9a-f]{40}\Z")
MAX_RESPONSE = 65536


class ProvenanceHold(RuntimeError):
    """External source identity cannot be verified; do not execute."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str,
                         headers: Any, newurl: str) -> None:
        raise ProvenanceHold("redirect_forbidden")


@dataclass(frozen=True)
class VerifiedSource:
    repository_id: int
    pr_number: int
    head_sha: str
    base_ref: str
    verdict: str = "HOLD"


def validate_response(*, payload: Any, pr_number: int, expected_sha: str,
                      expected_base: str = "feat/aiming-ci-external-checks-v1") -> VerifiedSource:
    """Fail closed on mismatched GitHub PR source. No payload may grant PASS."""
    if type(pr_number) is not int or not 1 <= pr_number <= 100000000:
        raise ProvenanceHold("invalid_pr_number")
    if type(expected_sha) is not str or SHA.fullmatch(expected_sha) is None:
        raise ProvenanceHold("invalid_sha")
    if not isinstance(payload, dict):
        raise ProvenanceHold("invalid_response")
    if payload.get("number") != pr_number or type(payload.get("number")) is not int:
        raise ProvenanceHold("wrong_pr")
    if payload.get("state") != "open" or payload.get("merged") is True:
        raise ProvenanceHold("pr_not_open")
    head, base = payload.get("head"), payload.get("base")
    if not isinstance(head, dict) or not isinstance(base, dict):
        raise ProvenanceHold("missing_head_or_base")
    head_repo, base_repo = head.get("repo"), base.get("repo")
    if not isinstance(head_repo, dict) or not isinstance(base_repo, dict):
        raise ProvenanceHold("missing_repo_identity")
    if any(type(r.get("id")) is not int or r["id"] != REPO_ID
           or r.get("full_name") != REPO for r in (head_repo, base_repo)):
        raise ProvenanceHold("wrong_repository_identity")
    if head.get("sha") != expected_sha or base.get("ref") != expected_base:
        raise ProvenanceHold("sha_or_base_changed")
    if payload.get("base", {}).get("repo", {}).get("id") != REPO_ID:
        raise ProvenanceHold("wrong_base_repository")
    return VerifiedSource(REPO_ID, pr_number, expected_sha, expected_base)


def fetch_and_verify(*, pr_number: int, expected_sha: str,
                     expected_base: str = "feat/aiming-ci-external-checks-v1") -> VerifiedSource:
    """TLS-verified, no redirects, bounded remote GET, no credentials required.

    Public repository only. This does not bind to a signed event delivery,
    and TOCTOU remains unless a trusted scheduler rechecks immediately at run.
    """
    if type(pr_number) is not int or not 1 <= pr_number <= 100000000:
        raise ProvenanceHold("invalid_pr_number")
    if type(expected_sha) is not str or SHA.fullmatch(expected_sha) is None:
        raise ProvenanceHold("invalid_sha")
    url = f"{API_ROOT}/repos/{REPO}/pulls/{pr_number}"
    request = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json",
                      "User-Agent": "cyberdjs-aiming-preflight-candidate",
                      "X-GitHub-Api-Version": "2022-11-28"},
        method="GET",
    )
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=8) as response:
            if response.status != 200 or response.geturl() != url:
                raise ProvenanceHold("unexpected_remote_response")
            raw = response.read(MAX_RESPONSE + 1)
    except (OSError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise ProvenanceHold("github_preflight_unavailable") from exc
    if len(raw) > MAX_RESPONSE:
        raise ProvenanceHold("oversized_response")
    try:
        payload = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise ProvenanceHold("invalid_json") from exc
    return validate_response(payload=payload, pr_number=pr_number,
                             expected_sha=expected_sha, expected_base=expected_base)
