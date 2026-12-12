"""Simulated-only supplemental checks for CyberCore PR 186."""

from subprocess import CompletedProcess
from unittest.mock import Mock

import pytest

from cybercore.execution.server import inventory as inv


def test_all_six_descriptions_stripped_sorted():
    rows = "".join(f"{u} loaded active running private\n" for u in inv.SERVICE_UNITS)
    probe = Mock(return_value=CompletedProcess([], 0, stdout=rows, stderr=""))
    assert inv._service_inventory(probe) == {
        "access_status": "ok",
        "running": sorted(inv.SERVICE_UNITS),
    }
    probe.assert_called_once()


def test_zero_visible_units():
    probe = Mock(return_value=CompletedProcess([], 0, stdout="", stderr=""))
    assert inv._service_inventory(probe) == {"access_status": "ok", "running": []}


@pytest.mark.parametrize(
    "error", [FileNotFoundError(), PermissionError(), inv._OutputLimitExceeded()]
)
def test_missing_denied_oversized(error):
    probe = Mock(side_effect=error)
    assert inv._service_inventory(probe) == {"access_status": "unavailable", "running": []}
    probe.assert_called_once()


@pytest.mark.parametrize(
    "suffix,stderr",
    [
        ("", "warning"),
        ("unexpected.service loaded active running opaque\n", ""),
        ("docker.service loaded active exited\n", ""),
        ("malformed", ""),
    ],
)
def test_failure_never_promotes_partial_rows(suffix, stderr):
    raw = "mcp-worker.service loaded active running Private\n" + suffix
    probe = Mock(return_value=CompletedProcess([], 0, stdout=raw, stderr=stderr))
    assert inv._service_inventory(probe) == {"access_status": "unavailable", "running": []}
