"""Operator-only Docker profile executor (experimental, no GitHub status issuer).

This runs allowlisted tests within a deliberately restricted ephemeral Docker
container from a clean exact-SHA Git checkout. It is not a trusted attestation,
CI release gate, credential authority, or external deployment entrypoint.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

SHA = re.compile(r"[a-f0-9]{40}\Z")
IMAGE_ID = re.compile(r"sha256:[a-f0-9]{64}\Z")
PROFILES = {
    "poc-unittest": (
        "python",
        "-m",
        "unittest",
        "discover",
        "-s",
        "poc/aiming-ci-external-checks",
        "-p",
        "test_*.py",
    )
}


class RunnerBlocked(RuntimeError):
    """Execution is refused because a trusted operator gate failed."""


@dataclass(frozen=True)
class LocalResult:
    profile: str
    source_sha: str
    image_id: str
    exit_code: int
    output_sha256: str
    decision: str


def _call(args: list[str], *, timeout: int) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(args, check=False, capture_output=True, timeout=timeout, shell=False)


def run_profile(
    *,
    checkout: Path,
    approved_workspace: Path,
    expected_sha: str,
    image_id: str,
    profile: str,
    timeout_seconds: int = 120,
) -> LocalResult:
    """Trusted operator entrypoint: fail closed on missing source/image bounds.

    The caller must independently verify provenance of the Git remote,
    the image build and the host Docker daemon before using this prototype.
    """
    if not isinstance(expected_sha, str) or SHA.fullmatch(expected_sha) is None:
        raise RunnerBlocked("invalid expected sha")
    if not isinstance(image_id, str) or IMAGE_ID.fullmatch(image_id) is None:
        raise RunnerBlocked("image must be an immutable local sha256 ID")
    if profile not in PROFILES:
        raise RunnerBlocked("profile not allowlisted")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 600:
        raise RunnerBlocked("invalid timeout")
    if not isinstance(checkout, Path) or not isinstance(approved_workspace, Path):
        raise RunnerBlocked("invalid local paths")
    checkout = checkout.resolve(strict=True)
    workspace = approved_workspace.resolve(strict=True)
    if checkout == workspace or not checkout.is_relative_to(workspace):
        raise RunnerBlocked("checkout outside approved workspace")
    if not checkout.is_dir() or not (checkout / ".git").exists():
        raise RunnerBlocked("not a git checkout")
    try:
        actual = _call(["git", "-C", str(checkout), "rev-parse", "HEAD"], timeout=8)
        clean = _call(["git", "-C", str(checkout), "status", "--porcelain"], timeout=8)
        if (
            actual.returncode != 0
            or actual.stdout.strip() != expected_sha.encode()
            or clean.returncode != 0
            or clean.stdout.strip()
        ):
            raise RunnerBlocked("source sha mismatch or dirty checkout")
        inspected = _call(
            ["docker", "image", "inspect", image_id, "--format", "{{.Id}}"],
            timeout=10,
        )
        if inspected.returncode != 0 or inspected.stdout.strip() != image_id.encode():
            raise RunnerBlocked("image digest mismatch or missing")
        command = [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--pids-limit",
            "96",
            "--memory",
            "256m",
            "--memory-swap",
            "256m",
            "--cpus",
            "0.75",
            "--user",
            "65534:65534",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m,mode=1777",
            "--env",
            "HOME=/tmp",
            "--env",
            "PYTHONPYCACHEPREFIX=/tmp/pycache",
            "--mount",
            f"type=bind,src={checkout},dst=/repo,readonly",
            "--workdir",
            "/repo",
            "--entrypoint",
            "python",
            image_id,
            *PROFILES[profile][1:],
        ]
        outcome = _call(command, timeout=timeout_seconds)
        after = _call(["git", "-C", str(checkout), "status", "--porcelain"], timeout=8)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RunnerBlocked("operator runner unavailable or timed out") from exc
    if after.returncode != 0 or after.stdout.strip():
        raise RunnerBlocked("source modified after sandbox run")
    return LocalResult(
        profile=profile,
        source_sha=expected_sha,
        image_id=image_id,
        exit_code=outcome.returncode,
        output_sha256=hashlib.sha256(outcome.stdout + b"\n" + outcome.stderr).hexdigest(),
        decision="LOCAL_SUCCESS_NOT_ATTESTED"
        if outcome.returncode == 0
        else "LOCAL_FAILURE_NOT_ATTESTED",
    )
