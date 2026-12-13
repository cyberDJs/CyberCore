"""Operator-side observation controller. Candidate only: never issues PASS or GitHub checks.

Install this reviewed module OUTSIDE untrusted PR worktrees, on a dedicated
unprivileged Docker host. It intentionally does not sign, publish, or attest.
Docker daemon access is privileged: the host must be dedicated and disposable.
"""
from __future__ import annotations

import hashlib
import os
import re
import selectors
import signal
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

SHA = re.compile(r"[0-9a-f]{40}\Z")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
MAX_LOG = 1048576
PROFILE = ("python", "-m", "unittest", "discover", "-s",
           "poc/aiming-ci-external-checks", "-p", "test_*.py")


class ControllerHold(RuntimeError):
    """Controller cannot establish a trustworthy local observation."""


@dataclass(frozen=True)
class HostObservation:
    verdict: str
    source_sha: str
    image_id: str
    profile: str
    exit_code: int
    log_sha256: str
    log_bytes: int
    removed: bool
    reason: str


def _exec(args: list[str], *, timeout: int) -> subprocess.CompletedProcess[bytes]:
    # No shell, no user-provided flags, no inherited Git/Docker token variables.
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/nonexistent",
           "LANG": "C", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "DOCKER_CONFIG": "/nonexistent"}
    return subprocess.run(args, shell=False, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=timeout, env=env, check=False)



def _exec_bounded(args: list[str], *, timeout: int, max_bytes: int = MAX_LOG) -> subprocess.CompletedProcess[bytes]:
    """Drain BOTH pipes concurrently; never hold more than max_bytes in RAM.

    On timeout or overflow, terminate the CLI process group and refuse evidence.
    The Docker container itself is separately removed by observe_once's finally.
    """
    if type(timeout) is not int or timeout < 1:
        raise ControllerHold("invalid_capture_timeout")
    if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_LOG:
        raise ControllerHold("invalid_capture_limit")
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/nonexistent",
           "LANG": "C", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": "/dev/null", "DOCKER_CONFIG": "/nonexistent"}
    try:
        proc = subprocess.Popen(
            args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, shell=False, env=env, start_new_session=True,
        )
    except OSError as exc:
        raise ControllerHold("capture_process_unavailable") from exc
    stdout = bytearray()
    stderr = bytearray()
    failure = None
    deadline = time.monotonic() + timeout
    try:
        with selectors.DefaultSelector() as selector:
            for stream, label in ((proc.stdout, "stdout"), (proc.stderr, "stderr")):
                if stream is None:
                    raise ControllerHold("capture_pipe_missing")
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, label)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    failure = "capture_timeout"
                    break
                events = selector.select(min(remaining, 0.25))
                for key, _ in events:
                    try:
                        chunk = os.read(key.fileobj.fileno(), 65536)
                    except BlockingIOError:
                        continue
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    target = stdout if key.data == "stdout" else stderr
                    available = max_bytes - len(stdout) - len(stderr)
                    if len(chunk) > available:
                        # Keep only a bounded prefix for diagnosis; never claim complete logs.
                        target.extend(chunk[:max(available, 0)])
                        failure = "capture_limit_exceeded"
                        break
                    target.extend(chunk)
                if failure:
                    break
        if not failure:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                failure = "capture_timeout"
            else:
                try:
                    proc.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    failure = "capture_timeout"
        if failure:
            raise ControllerHold(failure)
        return subprocess.CompletedProcess(args, proc.returncode, bytes(stdout), bytes(stderr))
    finally:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired as exc:
            raise ControllerHold("capture_process_cleanup_unverified") from exc
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()


def _require_output(args: list[str], wanted: bytes) -> None:
    try:
        result = _exec(args, timeout=12)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ControllerHold("preflight_unavailable") from exc
    if result.returncode or result.stdout.strip() != wanted:
        raise ControllerHold("preflight_mismatch")


def _git_verify(checkout: Path, sha: str, remote: str) -> None:
    prefix = ["git", "-C", str(checkout)]
    _require_output(prefix + ["rev-parse", "HEAD"], sha.encode())
    try:
        detached = _exec(prefix + ["symbolic-ref", "-q", "HEAD"], timeout=12)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ControllerHold("git_detached_check_unavailable") from exc
    if detached.returncode != 1 or detached.stdout.strip():
        raise ControllerHold("checkout_not_detached")
    _require_output(prefix + ["status", "--porcelain", "--untracked-files=all"], b"")
    _require_output(prefix + ["remote", "get-url", "origin"], remote.encode())


def observe_once(*, checkout: Path, workspace: Path, expected_sha: str,
                 expected_image: str, expected_origin: str,
                 timeout_seconds: int = 120) -> HostObservation:
    """Observe one disposable profile. A zero exit still returns HOLD, not PASS."""
    if not isinstance(expected_sha, str) or not SHA.fullmatch(expected_sha):
        raise ControllerHold("invalid_sha")
    if not isinstance(expected_image, str) or not IMAGE.fullmatch(expected_image):
        raise ControllerHold("invalid_image")
    if expected_origin != "https://github.com/cyberDJs/CyberCore.git":
        raise ControllerHold("origin_not_allowlisted")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 600:
        raise ControllerHold("invalid_timeout")
    if not isinstance(checkout, Path) or not isinstance(workspace, Path):
        raise ControllerHold("invalid_paths")
    try:
        workspace = workspace.resolve(strict=True)
        checkout = checkout.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ControllerHold("path_unavailable") from exc
    if checkout == workspace or not checkout.is_relative_to(workspace):
        raise ControllerHold("checkout_outside_workspace")
    if not checkout.is_dir() or not (checkout / ".git").is_file():
        # Require detached linked worktree with a .git pointer, not a mutable clone.
        raise ControllerHold("expected_detached_worktree")
    if os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT"):
        raise ControllerHold("remote_docker_context_forbidden")
    _git_verify(checkout, expected_sha, expected_origin)
    _require_output(["docker", "image", "inspect", expected_image, "--format", "{{.Id}}"],
                    expected_image.encode())
    name = "aiming-candidate-" + uuid.uuid4().hex
    cmd = ["docker", "run", "--name", name, "--rm", "--network", "none",
           "--read-only", "--cap-drop", "ALL",
           "--security-opt", "no-new-privileges",
           "--pids-limit", "96", "--memory", "256m", "--memory-swap", "256m",
           "--cpus", "0.75", "--user", "65534:65534",
           "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m,mode=1777",
           "--env", "HOME=/tmp", "--env", "PYTHONPYCACHEPREFIX=/tmp/pycache",
           "--mount", "type=bind,src=" + str(checkout) + ",dst=/repo,readonly",
           "--workdir", "/repo", "--entrypoint", "python",
           expected_image, *PROFILE[1:]]
    exit_code = -1
    log = b""
    failure = None
    try:
        result = _exec_bounded(cmd, timeout=timeout_seconds)
        exit_code = result.returncode
        log = result.stdout + b"\n" + result.stderr
        if len(log) > MAX_LOG:
            failure = "log_size_exceeded"
    except (OSError, subprocess.TimeoutExpired, ControllerHold) as exc:
        failure = "execution_unavailable_or_timeout:" + type(exc).__name__
    finally:
        # Cleanup must be independently checked, including after a timeout.
        try:
            cleanup = _exec(["docker", "rm", "-f", name], timeout=15)
            inspection = _exec(
                ["docker", "container", "ls", "-a", "--filter",
                 "name=^/" + name + "$", "--format", "{{.ID}}"], timeout=15
            )
            # Require a responsive Docker daemon and a confirmed empty listing.
            # An inspect failure alone is not proof of removal.
            removed = (
                cleanup.returncode in (0, 1)
                and inspection.returncode == 0
                and inspection.stdout.strip() == b""
            )
        except (OSError, subprocess.TimeoutExpired):
            removed = False
    if not removed:
        raise ControllerHold("container_cleanup_unverified")
    _git_verify(checkout, expected_sha, expected_origin)
    if failure:
        raise ControllerHold(failure)
    return HostObservation(
        verdict="HOLD", source_sha=expected_sha, image_id=expected_image,
        profile="poc-unittest", exit_code=exit_code,
        log_sha256=hashlib.sha256(log).hexdigest(),
        log_bytes=len(log), removed=removed,
        reason="operator_observation_only_no_independent_attestation"
        if exit_code == 0 else "profile_nonzero_exit")
