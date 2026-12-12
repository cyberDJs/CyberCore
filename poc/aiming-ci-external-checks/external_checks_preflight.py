"""Read-only preflight for *candidate* external CI evidence. Never publishes GitHub statuses.

Evidence content is untrusted until independently authenticated and tied to a trusted runner.
A successful preflight is NOT authorization to create a GitHub Check Run.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

REQUIRED_CONTEXTS = frozenset(
    {
        "tests (python 3.11)",
        "tests (python 3.12)",
        "tests (python 3.13)",
        "tests (python 3.14)",
        "quality",
        "package",
        "codeql",
    }
)
SHA = re.compile(r"[a-f0-9]{40}\Z")
EVIDENCE_KEYS = frozenset(
    {
        "schema",
        "repository",
        "head_sha",
        "context",
        "result",
        "started_at",
        "completed_at",
        "runner_id",
        "artifact_sha256",
        "tool",
        "profile",
    }
)
ALLOWED_TOOLS = {
    "tests (python 3.11)": ("python", "3.11"),
    "tests (python 3.12)": ("python", "3.12"),
    "tests (python 3.13)": ("python", "3.13"),
    "tests (python 3.14)": ("python", "3.14"),
    "quality": ("ruff+pyright", "all"),
    "package": ("python-build+wheel-smoke", "all"),
    "codeql": ("codeql-cli-security-extended", "python"),
}


@dataclass(frozen=True)
class Preflight:
    decision: str
    errors: tuple[str, ...]
    covered: tuple[str, ...]


def _utc(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.endswith("Z"):
        return None
    try:
        dt = datetime.fromisoformat(value)
        return dt if dt.tzinfo == UTC else None
    except ValueError:
        return None


def inspect(evidence: Any, *, repo: str, expected_head: str) -> Preflight:
    """Check only shape, consistency, and declared tool mappings.

    Does NOT establish artifact authenticity or independently prove a test ran.
    The return value deliberately cannot be consumed as a check conclusion.
    """
    errors: list[str] = []
    covered: list[str] = []
    if not SHA.fullmatch(expected_head):
        return Preflight("HOLD", ("expected_head_invalid",), ())
    if not isinstance(evidence, list):
        return Preflight("HOLD", ("evidence_not_array",), ())
    seen: set[str] = set()
    for i, record in enumerate(evidence):
        label = f"entry_{i}"
        if not isinstance(record, dict):
            errors.append(f"{label}_not_object")
            continue
        if set(record) != EVIDENCE_KEYS:
            errors.append(f"{label}_unexpected_or_missing_fields")
            continue
        context = record["context"]
        if not isinstance(context, str) or context not in REQUIRED_CONTEXTS:
            errors.append(f"{label}_invalid_context")
            continue
        if context in seen:
            errors.append(f"{label}_duplicate_context")
        seen.add(context)
        if record["schema"] != "aiming-ci-evidence-v1":
            errors.append(f"{label}_invalid_schema")
        if record["repository"] != repo or record["head_sha"] != expected_head:
            errors.append(f"{label}_source_mismatch")
        if record["result"] != "PASS":
            errors.append(f"{label}_not_pass")
        if not isinstance(record["runner_id"], str) or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]{2,62}", record["runner_id"]
        ):
            errors.append(f"{label}_runner_identifier_invalid")
        digest = record["artifact_sha256"]
        if not isinstance(digest, str) or not SHA256.fullmatch(digest):
            errors.append(f"{label}_digest_invalid")
        started, completed = _utc(record["started_at"]), _utc(record["completed_at"])
        if started is None or completed is None or started > completed:
            errors.append(f"{label}_timestamp_invalid")
        mapping = ALLOWED_TOOLS[context]
        if (record["tool"], record["profile"]) != mapping:
            errors.append(f"{label}_tool_profile_mismatch")
        # Invalid claims must not count toward coverage (even valid claims need attestation).
        if not any(item.startswith(f"{label}_") for item in errors):
            covered.append(context)
    missing = REQUIRED_CONTEXTS - seen
    if missing:
        errors.append("missing_required_contexts")
    # Never emit PASS/success: GitHub App must verify evidence provenance, trusted run,
    # exact SHA, authorization, CodeQL scanner/queries and isolated result.
    return Preflight(
        "HOLD" if errors else "REQUIRES_INDEPENDENT_ATTESTATION",
        tuple(errors),
        tuple(sorted(set(covered))),
    )


SHA256 = re.compile(r"[a-f0-9]{64}\Z")


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Read-only evidence consistency preflight"
    )
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    with open(args.evidence, encoding="utf-8") as fh:
        data = json.load(fh)
    result = inspect(data, repo=args.repo, expected_head=args.head)
    print(
        json.dumps(
            {
                "decision": result.decision,
                "errors": result.errors,
                "covered": result.covered,
            },
            sort_keys=True,
        )
    )
    return 0 if result.decision == "REQUIRES_INDEPENDENT_ATTESTATION" else 2


if __name__ == "__main__":
    raise SystemExit(main())
