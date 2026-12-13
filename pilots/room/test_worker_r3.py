"""CC187-05. Exercise framing during a blocked provider without a real socket."""
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from room import Agent
from test_ipc import Loop
from worker import Client, pump_once, pump_loop


class WorkerConcurrency(unittest.TestCase):
    def test_strict_gate(self):
        agent, transport = Mock(), Mock()
        transport.sync.side_effect = [False, 1, None, TimeoutError(), True]
        for _ in range(3):
            self.assertIs(pump_once(agent, transport), False)
        with self.assertRaises(TimeoutError):
            pump_once(agent, transport)
        agent.flush.assert_not_called()
        self.assertIs(pump_once(agent, transport), True)
        agent.flush.assert_called_once_with(transport)

    def test_stop_during_sync(self):
        agent, transport = Mock(), Mock()
        stop = threading.Event()
        transport.sync.side_effect = lambda _: stop.set() or True
        self.assertFalse(pump_once(agent, transport, stop))
        self.assertFalse(pump_once(agent, transport, stop))
        transport.sync.assert_called_once()
        agent.flush.assert_not_called()

    def test_ipc_during_inference(self):
        entered, release, stop = (threading.Event() for _ in range(3))
        timed_out = threading.Event()
        wire = Mock()
        wire.sync.return_value = True

        def infer(text, mid):
            entered.set()
            if not release.wait(5):
                timed_out.set()
            return "OK"

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with closing(Agent(root / "state.db", "A", "B", None)) as local:
                with closing(Agent(":memory:", "B", "A", None)) as peer:
                    peer.ask("review")
                    capture = Mock()
                    peer.flush(capture)
                    self.assertEqual(local.receive("B", capture.send.call_args.args[0]), "queued")
                pump = threading.Thread(target=pump_loop, args=(root, "A", "B", wire, 1, stop),
                                        kwargs={"infer": infer})
                pump.start()
                try:
                    self.assertTrue(entered.wait(3))
                    client = Client("test.sock")
                    with patch("worker.socket.socket", side_effect=lambda *_: Loop(local)):
                        request_id = client.ask("queued during inference")
                        self.assertIsNone(client.answer(request_id))
                        self.assertEqual(client.status(request_id),
                                         {"request_id": request_id, "status": "queued"})
                    self.assertFalse(timed_out.is_set())
                    self.assertTrue(pump.is_alive())
                    wire.send.assert_not_called()
                finally:
                    stop.set()
                    release.set()
                    pump.join(3)
                self.assertFalse(pump.is_alive())
                wire.sync.assert_called_once()
                wire.send.assert_not_called()
