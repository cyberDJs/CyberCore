"""Offline bidirectional exchange, including restart after a lost acknowledgement."""
from pathlib import Path
import tempfile
import unittest

from room import Agent


class SyntheticRoom(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.root = Path(state.name)
        self.wire = []
        self.calls = []
        self.drop_ack = False
        self.a = self.worker("A", "B")
        self.b = self.worker("B", "A")

    def worker(self, actor, peer):
        def review(text, key):
            self.calls.append((actor, key))
            return actor + " reviewed " + text
        agent = Agent(self.root / actor, actor, peer, review)
        self.addCleanup(agent.close)
        return agent

    def send(self, envelope):
        self.wire.append(envelope)
        if self.drop_ack:
            self.drop_ack = False
            raise TimeoutError("ack lost")

    def lookup(self, sender, message_id):
        return next((e for e in self.wire if e["sender"] == sender and
                     e["message_id"] == message_id), None)

    def test_roundtrip_both_directions(self):
        for sender, receiver in [(self.a, self.b), (self.b, self.a)]:
            q = sender.ask("test")
            sender.flush(self)
            request = self.wire[-1]
            self.assertEqual(receiver.receive(sender.identity, request), "queued")
            self.assertEqual(receiver.receive(sender.identity, request), "duplicate")
            receiver.flush(self)
            reply = self.wire[-1]
            self.assertEqual(sender.receive(receiver.identity, reply), "completed")
            self.assertEqual(sender.receive(receiver.identity, reply), "duplicate")
            self.assertEqual(sender.answer(q), receiver.identity + " reviewed test")
            sender.flush(self)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(len(self.wire), 4)

    def test_lost_ack_restart(self):
        q = self.a.ask("check")
        self.a.flush(self)
        self.b.receive("A", self.wire[0])
        self.drop_ack = True
        with self.assertRaises(TimeoutError):
            self.b.flush(self)
        self.b.close()
        self.worker("B", "A").flush(self)
        self.assertEqual(len(self.wire), 2)
        self.assertEqual(self.calls, [("B", q)])
        self.assertEqual(self.a.receive("B", self.wire[1]), "completed")

    def test_hold_conflicting_request(self):
        self.a.ask("check")
        self.a.flush(self)
        event = self.wire[0]
        self.assertEqual(self.b.receive("A", event), "queued")
        self.assertEqual(self.b.receive("A", dict(event, text="altered")), "conflict")
        self.b.close()
        self.worker("B", "A").flush(self)
        self.assertEqual(self.calls, [])

    def test_failed_inference_held_after_restart(self):
        def fail(text, request_id):
            raise TimeoutError("unknown provider state")
        self.b.model = fail
        q = self.a.ask("check")
        self.a.flush(self)
        self.b.receive("A", self.wire[0])
        with self.assertRaises(TimeoutError):
            self.b.flush(self)
        self.b.close()
        restarted = self.worker("B", "A")
        restarted.flush(self)
        self.assertEqual(restarted.held(), [q])
        self.assertEqual(self.calls, [])

    def test_db_binding(self):
        with self.assertRaises(ValueError):
            Agent(self.root / "B", "A", "B", None)


if __name__ == "__main__":
    unittest.main()
