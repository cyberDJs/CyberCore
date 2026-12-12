"""Offline R4 regression checks. Linux subprocess uses no external services."""

from contextlib import closing
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock

from room import Agent
from worker import Client


class R4(unittest.TestCase):
    def test_conflict_is_durable_and_unrelated_work_drains(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "journal"
            transport = Mock()
            transport.send.side_effect = TimeoutError
            with closing(Agent(path, "A", "B", None)) as a:
                first = a.ask("first")
                with self.assertRaises(TimeoutError):
                    a.flush(transport)
                event = transport.send.call_args.args[0]
                second = a.ask("second")
            transport.lookup.return_value = dict(event, text="conflict")
            transport.send.side_effect = None
            for _ in range(2):
                with closing(Agent(path, "A", "B", None)) as a:
                    a.flush(transport)
                    self.assertEqual(a.status(first)["status"], "held")
                    self.assertEqual(a.held(), [first])
                    self.assertEqual(a.status(second)["status"], "waiting")
            transport.lookup.assert_called_once_with("A", first)
            self.assertEqual(
                [c.args[0]["message_id"] for c in transport.send.call_args_list], [first, second]
            )

    def test_sigterm_blocked_provider_and_restart(self):
        try:
            socket.socket(socket.AF_UNIX).close()
        except PermissionError:
            self.skipTest("AF_UNIX forbidden")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            wire = Mock()
            with closing(Agent(":memory:", "B", "A", None)) as peer:
                mid = peer.ask("synthetic")
                peer.flush(wire)
            with closing(Agent(root / "state.db", "A", "B", None)) as a:
                a.receive("B", wire.send.call_args.args[0])
            for phase in ("blocked", "restart"):
                ready = root / phase
                with subprocess.Popen(
                    [sys.executable, "-B", __file__, d, phase], env={"PYTHONUNBUFFERED": "1"}
                ) as p:
                    try:
                        deadline = time.monotonic() + 6
                        while not ready.exists():
                            self.assertIsNone(p.poll())
                            self.assertLess(time.monotonic(), deadline)
                            time.sleep(0.02)
                        client = Client(root / "room.sock")
                        if phase == "blocked":
                            pending = client.ask("survive shutdown")
                        else:
                            while client.status(pending)["status"] != "waiting":
                                self.assertLess(time.monotonic(), deadline)
                                time.sleep(0.02)
                        start = time.monotonic()
                        p.terminate()
                        code = p.wait(timeout=8)
                        elapsed = time.monotonic() - start
                        print("R4", phase, "SIGTERM", round(elapsed, 2), "exit", code)
                        self.assertEqual(code, 75 if phase == "blocked" else 0)
                    finally:
                        if p.poll() is None:
                            p.kill()
                            p.wait()
                with closing(Agent(root / "state.db", "A", "B", None)) as a:
                    self.assertEqual(a.held(), [mid])
                    self.assertEqual(a.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                with closing(sqlite3.connect(root / "calls.db")) as db:
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(
                        db.execute("SELECT id,result FROM calls").fetchall(), [(mid, None)]
                    )
                self.assertEqual((root / "attempts").read_text(), "x")


def child(root, phase):
    import threading
    import zulip_adapter
    import model

    def blocked(text, mid):
        with (root / "attempts").open("a") as out:
            out.write("x")
        (root / "blocked").touch()
        threading.Event().wait()

    class TestWire:
        def __init__(self, *args):
            pass

        def sync(self, agent):
            return True

        def send(self, envelope):
            if phase == "restart":
                (root / "restart").touch()

    # Replace the transport and stall the model HTTP client before any network I/O.
    import worker
    from unittest.mock import patch

    os.environ.update(
        ROOM_LIVE="1",
        ROOM_MODEL_ENABLED="1",
        ROOM_ID="A",
        ROOM_PEER="B",
        ROOM_USER_ID="1",
        ROOM_PEER_ID="2",
        ROOM_STREAM_ID="3",
        ROOM_ORIGIN="https://test.invalid",
        ROOM_TOPIC="offline",
        ROOM_EMAIL="test",
        ROOM_API_KEY="test",
        ROOM_MAX_CALLS="3",
    )
    os.umask(0o077)
    with (
        patch.object(zulip_adapter, "ZulipTransport", TestWire),
        patch.object(
            model.http.client, "HTTPSConnection", side_effect=lambda *a, **kw: blocked(None, None)
        ),
    ):
        os.environ.update(
            ROOM_MODEL_URL="https://test.invalid/chat/completions",
            ROOM_MODEL_NAME="fake",
            ROOM_MODEL_KEY="fake",
        )
        worker.run(root)


if __name__ == "__main__":
    child(Path(sys.argv[1]), sys.argv[2])
