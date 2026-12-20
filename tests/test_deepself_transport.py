import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory

import pytest

from cybercore.mcp import deepself_transport as transport
from cybercore.mcp.deepself_reader import DeepSelfReader, PERSONAL

TASK = {"id": 7, "title": "Synthetic", "project_id": 2}


@pytest.fixture
def private():
    with TemporaryDirectory() as name:
        yield Path(name).resolve()


def exchange(private, call, request=transport.REQUEST, identity=PERSONAL):
    reader = DeepSelfReader(project_ids=frozenset({2}), enabled=True, call=call)
    with transport.private_listener(private, enabled=True) as server:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(server.getsockname())
            client.sendall(request)
            client.shutdown(socket.SHUT_WR)
            transport.serve_one(server, reader, authenticate=lambda _: identity)
            return client.recv(4096)


def forbidden(*args):
    pytest.fail("unexpected upstream call")


def test_read(private):
    reply = exchange(private, lambda *_: {"items": [TASK]})
    assert json.loads(reply) == {"items": [TASK], "total": 1}
    assert not (private / "personal.sock").exists()
    log = private / "audit.log"
    assert log.stat().st_mode & 0o777 == 0o600
    assert [line.split()[1:] for line in log.read_text().splitlines()] == [
        ["read_requested"],
        ["read_allowed"],
    ]


def test_binding(private):
    with pytest.raises(PermissionError), transport.private_listener(private):
        pass
    private.chmod(0o755)
    with pytest.raises(PermissionError), transport.private_listener(private, enabled=True):
        pass
    private.chmod(0o700)
    with transport.private_listener(private, enabled=True):
        with pytest.raises(OSError), transport.private_listener(private, enabled=True):
            pass
        assert (private / "personal.sock").is_socket()


@pytest.mark.parametrize("request_bytes", [b"", b"tasks_create\n", b"tasks_list\nx", b"{}"])
def test_invalid_frame(private, request_bytes):
    assert exchange(private, forbidden, request_bytes) == transport.DENIED


def test_identity(private, monkeypatch):
    assert exchange(private, forbidden, identity="chatgpt:johnny-work") == transport.DENIED
    monkeypatch.setattr(transport, "_peer_uid", lambda _: os.geteuid() + 1)
    assert exchange(private, forbidden) == transport.DENIED


def test_audit_symlink(private):
    (private / "audit.log").symlink_to(private / "other")
    assert exchange(private, forbidden) == transport.DENIED
    assert not (private / "other").exists()


@pytest.mark.parametrize(
    "result",
    [
        None,
        {"items": [TASK, dict(TASK, project_id=9)]},
        {"items": [dict(TASK, title={"secret": 1})]},
        {"items": [TASK], "total": True},
        {"items": [TASK] * 21},
    ],
)
def test_invalid_response(private, result):
    assert exchange(private, lambda *_: result) == transport.DENIED


def test_redaction(private):
    def fail(*args):
        raise RuntimeError("sensitive")

    assert exchange(private, fail) == transport.DENIED
    assert "sensitive" not in (private / "audit.log").read_text()
