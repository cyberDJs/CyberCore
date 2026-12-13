"""Outbound status snapshots and IPC progress during a blocked pump."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock

from room import Agent, TTL


class StatusTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "A"
        self.now = 100
        self.a = Agent(self.path, "A", "B", None, clock=lambda: self.now)
        self.b = Agent(":memory:", "B", "A", lambda *_: "secret reply", clock=lambda: self.now)
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.wire = Mock()

    def check(self, key, status, agent=None):
        agent = agent or self.a
        before = agent.db.total_changes
        self.assertEqual(agent.status(key), {"request_id": key, "status": status})
        self.assertEqual(agent.db.total_changes, before)
        self.assertFalse(agent.db.in_transaction)

    def test_roundtrip_redacted_and_peer_requests_invisible(self):
        key = self.a.ask("secret request")
        self.check(key, "queued")
        self.a.flush(self.wire)
        self.check(key, "waiting")
        self.b.receive("A", self.wire.send.call_args.args[0])
        self.check(key, "unknown", self.b)
        self.b.flush(self.wire)
        reply = self.wire.send.call_args.args[0]
        self.a.receive("B", reply)
        self.check(reply["message_id"], "unknown")
        self.check(key, "answered")
        self.now += TTL
        self.check(key, "answered")

    def test_unknown_and_malformed(self):
        self.check("f" * 32, "unknown")
        for value in (None, False, "", "x" * 32, "a" * 33, ["a"]):
            with self.assertRaises(ValueError):
                self.a.status(value)

    def test_expiry_without_pump(self):
        sent = self.a.ask("sent")
        self.a.flush(self.wire)
        pending = self.a.ask("queued")
        self.now += TTL
        self.check(sent, "expired")
        self.check(pending, "expired")

    def test_held(self):
        class Reject:
            def encode(self, envelope):
                raise ValueError("oversized")
        key = self.a.ask("held")
        self.a.flush(Reject())
        self.check(key, "held")

    def test_lost_ack_retains_uncertainty(self):
        key = self.a.ask("ambiguous")
        self.wire.send.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.a.flush(self.wire)
        self.check(key, "uncertain")
        self.now += TTL
        self.wire.lookup.side_effect = TimeoutError
        self.a.flush(self.wire)
        self.check(key, "uncertain")
        self.wire.send.assert_called_once()

    def test_ipc_during_transport_and_model_calls(self):
        for operation in ("send", "lookup", "model"):
            with self.subTest(operation=operation):
                entered, release = Event(), Event()
                def blocked(*args):
                    self.assertFalse(pump.db.in_transaction)
                    entered.set()
                    if not release.wait(8):
                        raise TimeoutError("IPC blocked by pump")
                    return "reply" if operation == "model" else None

                def run():
                    nonlocal pump
                    pump = Agent(self.path, "A", "B", blocked, clock=lambda: self.now)
                    try:
                        pump.flush(wire)
                    finally:
                        pump.close()

                wire, pump = Mock(), None
                if operation == "model":
                    self.b.ask("inbound")
                    self.b.flush(self.wire)
                    self.a.receive("B", self.wire.send.call_args.args[0])
                else:
                    key = self.a.ask(operation)
                    if operation == "lookup":
                        wire.send.side_effect = TimeoutError
                        with self.assertRaises(TimeoutError):
                            self.a.flush(wire)
                        wire.send.side_effect = None
                    getattr(wire, operation).side_effect = blocked
                with ThreadPoolExecutor(max_workers=1) as pool:
                    task = pool.submit(run)
                    try:
                        self.assertTrue(entered.wait(4))
                        self.check(self.a.ask("independent IPC write"), "queued")
                        if operation == "send":
                            self.check(key, "uncertain")
                    finally:
                        release.set()
                    task.result()
                self.a.flush(self.wire)
