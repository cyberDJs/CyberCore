from __future__ import annotations

import json
import math
import os
from pathlib import Path
import shutil
import socket
import subprocess
import threading
from typing import Any, Callable, Mapping


INVENTORY_SCHEMA_VERSION = 2
DOCKER_TIMEOUT_SECONDS = 5
MAX_DOCKER_COMMAND_OUTPUT_BYTES = 256 * 1024
_DOCKER_READ_CHUNK_BYTES = 8192
MAX_CONTAINERS = 100
MAX_STORAGE_ROWS = 16

RunCallable = Callable[..., subprocess.CompletedProcess[str]]
WhichCallable = Callable[[str], str | None]


class _OutputLimitExceeded(RuntimeError):
    pass


def _run_bounded_command(
    argv: list[str],
    **kwargs: object,
) -> subprocess.CompletedProcess[str]:
    timeout = kwargs.get("timeout", DOCKER_TIMEOUT_SECONDS)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ValueError("bounded command timeout must be positive")

    process = subprocess.Popen(
        argv,
        shell=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if process.stdout is None or process.stderr is None:
        process.kill()
        process.wait()
        raise RuntimeError("bounded command pipes are unavailable")

    stdout_buffer = bytearray()
    stderr_buffer = bytearray()
    exceeded = threading.Event()

    def drain(stream: Any, target: bytearray) -> None:
        try:
            while True:
                chunk = stream.read(_DOCKER_READ_CHUNK_BYTES)
                if not chunk:
                    return
                remaining = MAX_DOCKER_COMMAND_OUTPUT_BYTES + 1 - len(target)
                if remaining > 0:
                    target.extend(chunk[:remaining])
                if len(target) > MAX_DOCKER_COMMAND_OUTPUT_BYTES:
                    exceeded.set()
                    try:
                        process.kill()
                    except OSError:
                        pass
        except OSError:
            return

    readers = (
        threading.Thread(target=drain, args=(process.stdout, stdout_buffer), daemon=True),
        threading.Thread(target=drain, args=(process.stderr, stderr_buffer), daemon=True),
    )
    for reader in readers:
        reader.start()

    try:
        process.wait(timeout=float(timeout))
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        for reader in readers:
            reader.join()
        raise

    for reader in readers:
        reader.join()

    if exceeded.is_set():
        raise _OutputLimitExceeded(
            f"command output exceeded {MAX_DOCKER_COMMAND_OUTPUT_BYTES} bytes"
        )

    return subprocess.CompletedProcess(
        argv,
        process.returncode,
        stdout=stdout_buffer.decode("utf-8", errors="replace"),
        stderr=stderr_buffer.decode("utf-8", errors="replace"),
    )


def _read_meminfo(path: Path = Path("/proc/meminfo")) -> dict[str, int]:
    wanted = {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}
    values: dict[str, int] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ValueError("memory inventory is unavailable") from exc

    for line in lines:
        key, separator, remainder = line.partition(":")
        if key not in wanted:
            continue
        if not separator or key in values:
            raise ValueError(f"memory inventory field {key} is malformed")
        parts = remainder.strip().split()
        if len(parts) != 2 or parts[1] != "kB":
            raise ValueError(f"memory inventory field {key} is malformed")
        try:
            kib = int(parts[0])
        except ValueError as exc:
            raise ValueError(f"memory inventory field {key} is malformed") from exc
        if kib < 0:
            raise ValueError(f"memory inventory field {key} is malformed")
        values[key] = kib * 1024

    missing = wanted.difference(values)
    if missing:
        raise ValueError("memory inventory is missing required fields")

    return {
        "total_bytes": values["MemTotal"],
        "available_bytes": values["MemAvailable"],
        "swap_total_bytes": values["SwapTotal"],
        "swap_free_bytes": values["SwapFree"],
    }


def _safe_json_lines(
    value: str,
    *,
    limit: int,
) -> tuple[list[Mapping[str, Any]], bool]:
    raw_lines = [line for line in value.splitlines() if line.strip()]
    rows: list[Mapping[str, Any]] = []
    complete = len(raw_lines) <= limit
    for line in raw_lines[:limit]:
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            complete = False
            continue
        if not isinstance(parsed, dict):
            complete = False
            continue
        rows.append(parsed)
    return rows, complete


def _required_text_fields(
    row: Mapping[str, Any],
    fields: tuple[tuple[str, str, int], ...],
    *,
    allow_empty_destinations: frozenset[str] = frozenset(),
) -> dict[str, str] | None:
    normalized: dict[str, str] = {}
    for source, destination, max_length in fields:
        value = row.get(source)
        if (
            not isinstance(value, str)
            or len(value) > max_length
            or (not value.strip() and destination not in allow_empty_destinations)
        ):
            return None
        normalized[destination] = value
    return normalized


def _docker_inventory(
    run: RunCallable = _run_bounded_command,
    which: WhichCallable = shutil.which,
) -> dict[str, object]:
    docker = which("docker")
    if docker is None:
        return {
            "cli_present": False,
            "access_status": "not_installed",
            "server_version": None,
            "containers": [],
            "storage": [],
        }

    common = {
        "shell": False,
        "check": False,
        "capture_output": True,
        "text": True,
        "timeout": DOCKER_TIMEOUT_SECONDS,
    }
    try:
        version = run([docker, "version", "--format", "{{.Server.Version}}"], **common)
    except (OSError, subprocess.TimeoutExpired, _OutputLimitExceeded):
        return {
            "cli_present": True,
            "access_status": "denied_or_unreachable",
            "server_version": None,
            "containers": [],
            "storage": [],
        }

    if version.returncode != 0:
        return {
            "cli_present": True,
            "access_status": "denied_or_unreachable",
            "server_version": None,
            "containers": [],
            "storage": [],
        }

    server_version = version.stdout.strip()[:128] or None
    containers: list[dict[str, str]] = []
    storage: list[dict[str, str]] = []
    access_status = "ok" if server_version is not None else "partial_failure"

    try:
        listed = run(
            [docker, "ps", "--size", "--format", "{{json .}}"],
            **common,
        )
        if listed.returncode == 0:
            rows, parsed_ok = _safe_json_lines(listed.stdout, limit=MAX_CONTAINERS)
            for row in rows:
                normalized = _required_text_fields(
                    row,
                    (
                        ("Names", "name", 256),
                        ("Image", "image", 512),
                        ("Status", "status", 256),
                        ("Ports", "ports", 1024),
                        ("Size", "size", 128),
                    ),
                    allow_empty_destinations=frozenset({"ports"}),
                )
                if normalized is None:
                    access_status = "partial_failure"
                    continue
                containers.append(normalized)
            if not parsed_ok:
                access_status = "partial_failure"
        else:
            access_status = "partial_failure"
    except (OSError, subprocess.TimeoutExpired, _OutputLimitExceeded):
        access_status = "partial_failure"
        containers = []

    try:
        usage = run([docker, "system", "df", "--format", "{{json .}}"], **common)
        if usage.returncode == 0:
            rows, parsed_ok = _safe_json_lines(usage.stdout, limit=MAX_STORAGE_ROWS)
            for row in rows:
                normalized = _required_text_fields(
                    row,
                    (
                        ("Type", "type", 128),
                        ("TotalCount", "total_count", 64),
                        ("Active", "active", 64),
                        ("Size", "size", 128),
                        ("Reclaimable", "reclaimable", 128),
                    ),
                )
                if normalized is None:
                    access_status = "partial_failure"
                    continue
                storage.append(normalized)
            if not parsed_ok or not storage:
                access_status = "partial_failure"
        else:
            access_status = "partial_failure"
    except (OSError, subprocess.TimeoutExpired, _OutputLimitExceeded):
        access_status = "partial_failure"
        storage = []

    return {
        "cli_present": True,
        "access_status": access_status,
        "server_version": server_version,
        "containers": containers,
        "storage": storage,
    }


# Proposed names are probes, never an assertion that the units exist.
SERVICE_UNITS = (
    "mcp-worker.service",
    "docker.service",
    "zulip.service",
    "cybercore.service",
    "cybercore-agent-a.service",
    "cybercore-agent-b.service",
)


def _service_inventory(run: RunCallable) -> dict[str, object]:
    unavailable: dict[str, object] = {"access_status": "unavailable", "running": []}
    argv = [
        "/usr/bin/systemctl",
        "--system",
        "--no-pager",
        "--no-ask-password",
        "--no-legend",
        "--plain",
        "--full",
        "--type=service",
        "--state=running",
        "list-units",
        *SERVICE_UNITS,
    ]
    try:
        result = run(argv, shell=False, timeout=2, check=False, capture_output=True, text=True)
    except (OSError, subprocess.TimeoutExpired, _OutputLimitExceeded):
        return unavailable
    if result.returncode or result.stderr:
        return unavailable

    running: set[str] = set()
    for line in result.stdout.splitlines():
        fields = line.split(maxsplit=4)
        if (
            len(fields) < 4
            or fields[0] not in SERVICE_UNITS
            or fields[0] in running
            or fields[1:4] != ["loaded", "active", "running"]
        ):
            return unavailable
        running.add(fields[0])
    return {"access_status": "ok", "running": sorted(running)}


def _validate_services(value: object) -> dict[str, object]:
    section = _require_exact_dict(value, keys={"access_status", "running"}, label="services")
    status = section["access_status"]
    units = section["running"]
    if (
        status not in ("ok", "unavailable")
        or not isinstance(units, list)
        or len(units) > len(SERVICE_UNITS)
        or any(not isinstance(unit, str) or unit not in SERVICE_UNITS for unit in units)
        or units != sorted(set(units))
        or (status == "unavailable" and units)
    ):
        raise ValueError("invalid services evidence")
    return {"access_status": status, "running": list(units)}


def collect_inventory(
    run: RunCallable = _run_bounded_command,
    which: WhichCallable = shutil.which,
) -> dict[str, object]:
    try:
        load_1m, load_5m, load_15m = os.getloadavg()
    except OSError as exc:
        raise ValueError("load average inventory is unavailable") from exc

    cpu_logical = os.cpu_count()
    if cpu_logical is None or cpu_logical <= 0:
        raise ValueError("logical CPU inventory is unavailable")

    disk = shutil.disk_usage("/")
    payload: dict[str, object] = {
        "schema_version": INVENTORY_SCHEMA_VERSION,
        "host": {
            "hostname": socket.gethostname()[:255],
            "cpu_logical": cpu_logical,
            "load_1m": float(load_1m),
            "load_5m": float(load_5m),
            "load_15m": float(load_15m),
        },
        "memory": _read_meminfo(),
        "root_filesystem": {
            "total_bytes": int(disk.total),
            "used_bytes": int(disk.used),
            "free_bytes": int(disk.free),
        },
        "docker": _docker_inventory(run, which),
        "services": _service_inventory(run),
    }
    return validate_inventory_payload(payload)


def _require_exact_dict(
    value: object,
    *,
    keys: set[str],
    label: str,
) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError(f"{label} does not match the exact inventory schema")
    return value


def _require_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a non-negative integer")
    return value


def _require_positive_int(value: object, label: str) -> int:
    normalized = _require_int(value, label)
    if normalized == 0:
        raise ValueError(f"{label} must be a positive integer")
    return normalized


def _require_number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    try:
        normalized = float(value)
    except OverflowError as exc:
        raise ValueError(f"{label} is outside the supported numeric range") from exc
    if not math.isfinite(normalized):
        raise ValueError(f"{label} must be finite")
    if normalized < 0:
        raise ValueError(f"{label} must be non-negative")
    return normalized


def _require_text(value: object, label: str, max_length: int) -> str:
    if not isinstance(value, str) or len(value) > max_length:
        raise ValueError(f"{label} must be bounded text")
    return value


def _require_non_empty_text(value: object, label: str, max_length: int) -> str:
    normalized = _require_text(value, label, max_length)
    if not normalized.strip():
        raise ValueError(f"{label} must not be empty")
    return normalized


def validate_inventory_payload(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("inventory does not match the exact inventory schema")
    schema_version = _require_int(value.get("schema_version"), "schema_version")
    keys = {"schema_version", "host", "memory", "root_filesystem", "docker"}
    if schema_version == INVENTORY_SCHEMA_VERSION:
        keys.add("services")
    elif schema_version != 1:
        raise ValueError("unsupported inventory schema version")
    root = _require_exact_dict(value, keys=keys, label="inventory")
    extra: dict[str, object] = {}
    if schema_version == INVENTORY_SCHEMA_VERSION:
        extra["services"] = _validate_services(root["services"])

    host = _require_exact_dict(
        root["host"],
        keys={"hostname", "cpu_logical", "load_1m", "load_5m", "load_15m"},
        label="host",
    )
    memory = _require_exact_dict(
        root["memory"],
        keys={"total_bytes", "available_bytes", "swap_total_bytes", "swap_free_bytes"},
        label="memory",
    )
    filesystem = _require_exact_dict(
        root["root_filesystem"],
        keys={"total_bytes", "used_bytes", "free_bytes"},
        label="root_filesystem",
    )
    docker = _require_exact_dict(
        root["docker"],
        keys={"cli_present", "access_status", "server_version", "containers", "storage"},
        label="docker",
    )

    normalized_host = {
        "hostname": _require_text(host["hostname"], "hostname", 255),
        "cpu_logical": _require_positive_int(host["cpu_logical"], "cpu_logical"),
        "load_1m": _require_number(host["load_1m"], "load_1m"),
        "load_5m": _require_number(host["load_5m"], "load_5m"),
        "load_15m": _require_number(host["load_15m"], "load_15m"),
    }
    normalized_memory = {
        key: _require_int(memory[key], key)
        for key in ("total_bytes", "available_bytes", "swap_total_bytes", "swap_free_bytes")
    }
    normalized_filesystem = {
        key: _require_int(filesystem[key], key)
        for key in ("total_bytes", "used_bytes", "free_bytes")
    }

    filesystem_total = normalized_filesystem["total_bytes"]
    filesystem_used = normalized_filesystem["used_bytes"]
    filesystem_free = normalized_filesystem["free_bytes"]
    if filesystem_total == 0:
        raise ValueError("filesystem total_bytes must be positive")
    if filesystem_used > filesystem_total:
        raise ValueError("filesystem used_bytes cannot exceed total_bytes")
    if filesystem_free > filesystem_total:
        raise ValueError("filesystem free_bytes cannot exceed total_bytes")
    if filesystem_used + filesystem_free > filesystem_total:
        raise ValueError("filesystem used_bytes + free_bytes cannot exceed total_bytes")

    if normalized_memory["total_bytes"] == 0:
        raise ValueError("memory total_bytes must be positive")
    if normalized_memory["available_bytes"] > normalized_memory["total_bytes"]:
        raise ValueError("available_bytes cannot exceed total_bytes")
    if normalized_memory["swap_free_bytes"] > normalized_memory["swap_total_bytes"]:
        raise ValueError("swap_free_bytes cannot exceed swap_total_bytes")

    if not isinstance(docker["cli_present"], bool):
        raise ValueError("docker cli_present must be boolean")
    access_status = _require_text(docker["access_status"], "docker access_status", 64)
    if access_status not in {"ok", "partial_failure", "not_installed", "denied_or_unreachable"}:
        raise ValueError("docker access_status is not allowed")
    version = docker["server_version"]
    if version is not None:
        version = _require_non_empty_text(version, "docker server_version", 128)

    raw_containers = docker["containers"]
    if not isinstance(raw_containers, list) or len(raw_containers) > MAX_CONTAINERS:
        raise ValueError("docker containers must be a bounded list")
    containers: list[dict[str, str]] = []
    for index, item in enumerate(raw_containers):
        row = _require_exact_dict(
            item,
            keys={"name", "image", "status", "ports", "size"},
            label=f"docker container {index}",
        )
        containers.append(
            {
                "name": _require_non_empty_text(row["name"], "container name", 256),
                "image": _require_non_empty_text(row["image"], "container image", 512),
                "status": _require_non_empty_text(row["status"], "container status", 256),
                "ports": _require_text(row["ports"], "container ports", 1024),
                "size": _require_non_empty_text(row["size"], "container size", 128),
            }
        )

    raw_storage = docker["storage"]
    if not isinstance(raw_storage, list) or len(raw_storage) > MAX_STORAGE_ROWS:
        raise ValueError("docker storage must be a bounded list")
    storage: list[dict[str, str]] = []
    for index, item in enumerate(raw_storage):
        row = _require_exact_dict(
            item,
            keys={"type", "total_count", "active", "size", "reclaimable"},
            label=f"docker storage {index}",
        )
        storage.append(
            {
                "type": _require_non_empty_text(row["type"], "storage type", 128),
                "total_count": _require_non_empty_text(
                    row["total_count"], "storage total_count", 64
                ),
                "active": _require_non_empty_text(row["active"], "storage active", 64),
                "size": _require_non_empty_text(row["size"], "storage size", 128),
                "reclaimable": _require_non_empty_text(
                    row["reclaimable"], "storage reclaimable", 128
                ),
            }
        )

    cli_present = docker["cli_present"]
    if access_status == "not_installed":
        if cli_present or version is not None or containers or storage:
            raise ValueError("docker not_installed state is inconsistent")
    elif access_status == "denied_or_unreachable":
        if not cli_present or version is not None or containers or storage:
            raise ValueError("docker denied_or_unreachable state is inconsistent")
    elif access_status == "ok":
        if not cli_present or version is None or not storage:
            raise ValueError("docker ok state is inconsistent")
    elif access_status == "partial_failure":
        if not cli_present:
            raise ValueError("docker partial_failure state is inconsistent")

    return {
        **extra,
        "schema_version": schema_version,
        "host": normalized_host,
        "memory": normalized_memory,
        "root_filesystem": normalized_filesystem,
        "docker": {
            "cli_present": docker["cli_present"],
            "access_status": access_status,
            "server_version": version,
            "containers": containers,
            "storage": storage,
        },
    }


def main() -> int:
    print(json.dumps(collect_inventory(), sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
