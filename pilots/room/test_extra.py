"""Local recovery and spending-limit regression tests."""

from unittest import TestCase
from unittest.mock import Mock
from room import Agent, TTL
from worker import Guard
from tempfile import TemporaryDirectory
from pathlib import Path


class PilotReview(TestCase):
    def setUp(self):
        self.now = 1800000000
        self.model = Mock(return_value="done")
        self.wire = Mock()
        self.a = Agent(":memory:", "A", "B", self.model, clock=lambda: self.now)
        self.b = Agent(":memory:", "B", "A", self.model, clock=lambda: self.now)
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)

    def test_expiry_at_inbound_boundary(self):
        self.a.ask("a")
        self.a.flush(self.wire)
        event = self.wire.send.call_args.args[0]
        self.now += TTL
        self.assertEqual(self.b.receive("A", event), "rejected")
        self.b.flush(self.wire)
        self.model.assert_not_called()

    def test_expiry_while_queued(self):
        self.a.ask("a")
        self.a.flush(self.wire)
        self.assertEqual(self.b.receive("A", self.wire.send.call_args.args[0]), "queued")
        self.now += TTL + 1
        self.b.flush(self.wire)
        self.model.assert_not_called()
        self.wire.send.assert_called_once()

    def test_guard_persists_unknown_provider_charge_and_ceiling(self):
        with TemporaryDirectory() as d:
            db = Path(d) / "calls.db"
            infer = Mock(side_effect=TimeoutError)
            g = Guard(db, 1, infer)
            try:
                with self.assertRaises(TimeoutError):
                    g("a", "1")
            finally:
                g.db.close()
            g = Guard(db, 1, infer)
            try:
                for mid in ["1", "2"]:
                    with self.assertRaises(RuntimeError):
                        g("a", mid)
                infer.assert_called_once()
            finally:
                g.db.close()

    def test_regressed_cursor_ignored_and_bool_rejected(self):
        self.a.advance(52)
        self.a.advance(3)
        with self.assertRaises(ValueError):
            self.a.advance(True)
        self.assertEqual(self.a.cursor, 52)

    def test_oversized_utf8_output_not_rebilled(self):
        self.model.return_value = "🎧" * 1025
        mid = self.a.ask("a")
        self.a.flush(self.wire)
        self.b.receive("A", self.wire.send.call_args.args[0])
        with self.assertRaises(ValueError):
            self.b.flush(self.wire)
        self.b.flush(self.wire)
        self.assertIn(mid, self.b.held())
        self.model.assert_called_once()
        self.wire.send.assert_called_once()

    def test_expired_unknown_cannot_be_resent(self):
        mid = self.a.ask("first")
        self.wire.send.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.a.flush(self.wire)
        self.wire.lookup.side_effect = ConnectionError
        self.wire.send.side_effect = None
        self.a.ask("next")
        with self.assertRaises(ConnectionError):
            self.a.flush(self.wire)
        self.now += TTL
        self.a.flush(self.wire)
        self.assertIn(mid, self.a.held())
        self.assertEqual([x.args[0]["text"] for x in self.wire.send.call_args_list], ["first", "next"])

    def test_expired_receipt_is_reconciled(self):
        mid = self.a.ask("first")
        self.wire.send.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.a.flush(self.wire)
        self.wire.lookup.return_value = self.wire.send.call_args.args[0]
        self.now += TTL
        self.a.flush(self.wire)
        self.assertEqual(self.a.db.execute("SELECT state FROM journal WHERE mid=?", (mid,)).fetchone()[0], "sent")
        self.wire.send.assert_called_once()

    def test_restart_after_cache_commit(self):
        from unittest.mock import patch
        with TemporaryDirectory() as d:
            mid = self.a.ask("request")
            self.a.flush(self.wire)
            for phase in range(2):
                guard = Guard(d+"/calls", 1, self.model)
                agent = Agent(d+"/state","B","A",guard,clock=lambda:self.now)
                try:
                    if not phase:
                        agent.receive("A", self.wire.send.call_args.args[0])
                        with patch.object(agent, "_outgoing", side_effect=RuntimeError), self.assertRaises(RuntimeError):
                            agent.flush(self.wire)
                    else:
                        agent.flush(self.wire)
                        self.a.receive("B", self.wire.send.call_args.args[0])
                        self.assertEqual(self.a.answer(mid), "done")
                        self.model.assert_called_once()
                finally:
                    agent.close()
                    guard.db.close()
