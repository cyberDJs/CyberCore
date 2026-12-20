"""One fixed read per connection on a dedicated Personal Unix socket."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import stat
import time

from cybercore.mcp.deepself_reader import DeepSelfReader, PERSONAL
from cybercore.mcp.room_broker import _peer_uid

REQUEST = b"tasks_list\n"
DENIED = b'{"error":"denied"}\n'


def _record(directory: Path, outcome: str) -> None:
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(directory / "audit.log", flags, 0o600)
    with os.fdopen(fd, "wb", buffering=0) as stream:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise PermissionError("unsafe private audit file")
        entry = f"{time.time_ns()} {outcome}\n".encode()
        if stream.write(entry) != len(entry):
            raise OSError("incomplete audit entry")


@contextmanager
def private_listener(directory: Path, *, enabled: bool = False) -> Iterator[socket.socket]:
    """Use a pre-provisioned, exclusively owned directory under trusted parents."""
    info = directory.lstat()
    if (
        enabled is not True
        or not directory.is_absolute()
        or directory.resolve() != directory
        or not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.geteuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise PermissionError("private listener unavailable")
    path = directory / "personal.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(path))
        inode = path.lstat().st_ino
        try:
            path.chmod(0o600)
            listener.listen(4)
            yield listener
        finally:
            if path.is_socket() and path.lstat().st_ino == inode:
                path.unlink()


def serve_one(
    listener: socket.socket,
    reader: DeepSelfReader,
    *,
    authenticate: Callable[[socket.socket], str],
) -> None:
    """Authenticate via trusted frontend integration, never via request fields."""
    directory = Path(listener.getsockname()).parent
    client, _ = listener.accept()
    with client:
        client.settimeout(3)
        reply = DENIED
        try:
            if _peer_uid(client) != os.geteuid() or authenticate(client) != PERSONAL:
                raise PermissionError
            # Require EOF within a fixed byte budget and an absolute deadline.
            deadline = time.monotonic() + 3
            frame = bytearray()
            while len(frame) <= len(REQUEST):
                client.settimeout(max(0, deadline - time.monotonic()))
                chunk = client.recv(len(REQUEST) + 1 - len(frame))
                if not chunk:
                    break
                frame.extend(chunk)
            if frame != REQUEST:
                raise ValueError
            _record(directory, "read_requested")
            result = reader.list_tasks(trusted_identity=PERSONAL)
            payload = json.dumps(result, allow_nan=False).encode() + b"\n"
            if len(payload) > 262144:
                raise ValueError
            _record(directory, "read_allowed")
            reply = payload
        except Exception:
            try:
                _record(directory, "denied")
            except OSError:
                pass
        try:
            client.settimeout(3)
            client.sendall(reply)
        except OSError:
            pass
