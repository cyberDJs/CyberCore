"""Independent R3 checks. No sockets, real identities, credentials or provider calls."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest import TestCase
from unittest.mock import Mock

import test_zulip
from room import Agent
from worker import pump_loop, pump_once


class ShutdownReview(TestCase):
    def test_stop_during_ready_sync_retains_both_directions_for_restart(self):
        stop, entered, release = Event(), Event(), Event()
        wire, infer = Mock(), Mock(return_value="OK")
        errors = []
        root = Path(self.enterContext(TemporaryDirectory()))
        ipc = self.enterContext(closing(Agent(root / "state.db", "A", "B", None)))
        peer = self.enterContext(closing(Agent(":memory:", "B", "A", None)))
        incoming = Mock()
        peer.ask("inbound")
        peer.flush(incoming)
        self.assertEqual(ipc.receive("B", incoming.send.call_args.args[0]), "queued")

        def wait_sync(agent):
            entered.set()
            return release.wait(5)

        def run():
            try:
                pump_loop(root, "A", "B", wire, 2, stop, infer=infer, interval=60)
            except Exception as exc:
                errors.append(exc)

        wire.sync.side_effect = wait_sync
        thread = Thread(target=run, daemon=True)
        thread.start()
        try:
            self.assertTrue(entered.wait(3))
            mid = ipc.ask("outbound")
            self.assertEqual(ipc.status(mid)["status"], "queued")
        finally:
            stop.set()
            release.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        wire.sync.assert_called_once()
        wire.send.assert_not_called()
        infer.assert_not_called()
        self.assertEqual(ipc.status(mid)["status"], "queued")
        wire.sync.side_effect = None
        with closing(Agent(root / "state.db", "A", "B", infer)) as restart:
            for ambiguous in (1, "ready", {"ready": True}, None, False):
                wire.sync.return_value = ambiguous
                self.assertFalse(pump_once(restart, wire))
            infer.assert_not_called()
            wire.send.assert_not_called()
            wire.sync.return_value = True
            self.assertTrue(pump_once(restart, wire))
            self.assertTrue(pump_once(restart, wire))
        infer.assert_called_once()
        self.assertCountEqual([c.args[0]["kind"] for c in wire.send.call_args_list],
                              ["request", "reply"])
        self.assertEqual(ipc.status(mid)["status"], "waiting")


class ReadinessReview(TestCase):
    setUp = test_zulip.TestZulip.setUp
    api = test_zulip.TestZulip.api

    def test_private_membership_change_after_handshake_blocks_queued_send(self):
        for _ in range(5):
            pump_once(self.a, self.x)
            pump_once(self.b, self.y)
        self.assertTrue(pump_once(self.a, self.x))
        mid = self.a.ask("sensitive")
        baseline = len(self.rows)
        original = self.x._http

        def changed(method, path, fields):
            if path.endswith("/members"):
                return dict(result="success", subscribers=[10, 20, 30])
            return original(method, path, fields)

        self.x._http = changed
        with self.assertRaises(PermissionError):
            pump_once(self.a, self.x)
        self.assertEqual(len(self.rows), baseline)
        self.assertEqual(self.a.status(mid)["status"], "queued")
        self.x._http = original
        for _ in range(4):
            pump_once(self.a, self.x)
            pump_once(self.b, self.y)
        self.assertEqual(self.a.answer(mid), "B:sensitive")
        self.assertEqual(len(self.rows), baseline + 2)
